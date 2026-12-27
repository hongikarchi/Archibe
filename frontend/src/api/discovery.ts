import { callApi, getToken } from './core.ts'
import { normalizeCard } from './images.ts'
import { VerifyRequiredError } from './projects.ts'
import { preloadPhoto } from '../utils/preloadPhoto.ts'

const DISCOVERY_TIMEOUT_MS = 30000      // discovery feed can be slow on cold backend (~8s+)

export async function fetchDiscoveryFeed(bufferIds: string[] = []) {
  const queryParam = bufferIds.length > 0 ? `?buffer=${bufferIds.join(',')}` : ''
  const data = await callApi('GET', `/discovery/${queryParam}`, undefined, true, DISCOVERY_TIMEOUT_MS)
  return {
    cards: (data.cards || []).map(normalizeCard),
    tier: data.tier ?? null,
    tasteState: data.taste_state || 'cold',
  }
}

// -- Look-ahead of the first chunk -------------------------------------------
// The CDN resizes a photo on its first request (~2 s), so the first chunk and
// its first photos are asked for while the user is still on another page.
const WARM_TTL_MS = 10 * 60 * 1000

type DiscoveryFeed = Awaited<ReturnType<typeof fetchDiscoveryFeed>>
let warm: { promise: Promise<DiscoveryFeed | null>, at: number, user: string } | null = null
let discoveryOpened = false

export function warmDiscoveryFeed() {
  const user = sessionStorage.getItem('archithon_user')
  if (discoveryOpened || !user || !getToken() || warm?.user === user) return
  const entry = { at: Date.now(), user, promise: null as unknown as Promise<DiscoveryFeed | null> }
  warm = entry
  entry.promise = fetchDiscoveryFeed([]).then(feed => {
    // Already taken: the page asks for its own photos, at normal priority.
    if (warm === entry) feed.cards.slice(0, 2).forEach(c => preloadPhoto(c?.image_url, c?.image_srcset))
    return feed
  }, () => {
    if (warm === entry) warm = null
    return null
  })
}

/** Hands the look-ahead out once. Null (now or when resolved) = fetch as usual. */
export function takeWarmDiscoveryFeed() {
  const entry = warm
  warm = null
  discoveryOpened = true
  if (!entry || entry.user !== sessionStorage.getItem('archithon_user')) return null
  return Date.now() - entry.at > WARM_TTL_MS ? null : entry.promise
}

export function _resetWarmDiscoveryFeed() {
  warm = null
  discoveryOpened = false
}

export async function discoveryFeedback(canonicalBldId: string, action: 'like' | 'dislike', draftId?: string | number | null) {
  const body: { canonical_bld_id: string, action: 'like' | 'dislike', timezone_offset_minutes: number, draft_id?: string | number } = {
    canonical_bld_id: canonicalBldId,
    action,
    timezone_offset_minutes: new Date().getTimezoneOffset(),
  }
  if (draftId) body.draft_id = draftId
  try {
    const data = await callApi('POST', '/discovery/feedback/', body)
    return {
      draftId: data.draft_id ?? null,
      draftLikeCount: data.draft_like_count ?? 0,
      draftDislikeCount: data.draft_dislike_count ?? 0,
      likeCapReached: data.like_cap_reached ?? false,
    }
  } catch (err) {
    if (err?.status === 403 && err?.data?.detail === 'verify_required') {
      const reason = err?.data?.reason || 'board_limit_reached'
      window.dispatchEvent(new CustomEvent('archithon:verify-required', { detail: { reason } }))
      throw new VerifyRequiredError(reason)
    }
    throw err
  }
}

export async function promoteToTaste(draftId?: string | number | null, { timeoutMs }: { timeoutMs?: number } = {}) {
  // Returns the session payload with card fields normalized (image_id set),
  // mirroring startSession in sessions.js so the first Taste swipe sends a
  // valid canonical_bld_id instead of undefined.
  const body: { draft_id?: string | number } = {}
  if (draftId) body.draft_id = draftId
  const result = await (timeoutMs
    ? callApi('POST', '/discovery/promote-to-taste/', body, true, timeoutMs)
    : callApi('POST', '/discovery/promote-to-taste/', body))
  return {
    ...result,
    next_image:       normalizeCard(result.next_image),
    prefetch_image:   normalizeCard(result.prefetch_image),
    prefetch_image_2: normalizeCard(result.prefetch_image_2),
  }
}
