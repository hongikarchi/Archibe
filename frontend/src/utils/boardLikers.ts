/** Pure logic of the "who liked this board" row and sheet (#429). */

/** The row's sentence for `total` people; null when there is nobody to name. */
export function likedBySentence(total: number): { key: 'likers.one' | 'likers.oneOther' | 'likers.many'; n: number } | null {
  if (!(total >= 1)) return null
  const n = total - 1
  if (n === 0) return { key: 'likers.one', n }
  return { key: n === 1 ? 'likers.oneOther' : 'likers.many', n }
}

/** Append a page, dropping people already listed (a new like shifts the pages). */
export function mergeLikers<T extends { user_id: unknown }>(prev: T[], incoming?: T[] | null): T[] {
  const seen = new Set(prev.map(p => p.user_id))
  const out = prev.slice()
  for (const p of incoming || []) {
    if (!p || seen.has(p.user_id)) continue
    seen.add(p.user_id)
    out.push(p)
  }
  return out
}

/** Which follow pill a row shows; null = none. Same rules as FollowCta. */
export function followPill(
  row: { is_me?: boolean; is_following?: boolean; is_followed_by?: boolean; can_follow?: boolean },
  reason?: string | null,
): 'follow' | 'followBack' | 'following' | null {
  if (row.is_me) return null
  if (row.is_following) return 'following'
  if (row.can_follow) return row.is_followed_by ? 'followBack' : 'follow'
  return reason === 'verify_required' ? 'follow' : null
}
