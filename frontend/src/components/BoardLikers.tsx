import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import Avatar from './Avatar.tsx'
import ConfirmDialog from './ConfirmDialog.tsx'
import EmptyState from './EmptyState.tsx'
import Modal from './Modal.tsx'
import Skeleton from './Skeleton.tsx'
import { getBlockSeq, applyServerBlockedByMe } from './messaging/blockedUsers.ts'
import { useTranslation } from '../i18n/index.ts'
import { getBoardLikers, getFollowStatus, followUser, unfollowUser } from '../api/social.ts'
import { VerifyRequiredError } from '../api/projects.ts'
import { useFollowEnabled } from '../hooks/useMessagingFeature.ts'
import { atHandle, userHandle } from '../utils/userIdentity.ts'
import { likedBySentence, mergeLikers, followPill } from '../utils/boardLikers.ts'
import type { BoardLiker, BoardLikersResponse } from '../types/api.ts'
import styles from './BoardLikers.module.css'

/**
 * BoardLikers — who liked a board (#429): a one-line row under the report's
 * action buttons that opens a sheet with the list and follow buttons.
 *
 * `reactionCount` / `reacted` may change optimistically; the row re-reads only
 * once `pending` is false, i.e. after the server answered the viewer's like.
 * The row renders nothing while loading. With nobody to name (the read failed,
 * or everyone is blocked) `showCount` keeps the plain count: an owner sees it
 * nowhere else, a viewer has it on the like button.
 */
interface BoardLikersProps {
  projectId: number | string
  reactionCount: number
  reacted?: boolean
  pending?: boolean
  showCount?: boolean
}

const PREVIEW_SIZE = 3
const PAGE_SIZE = 50
const NAME_SLOT = '\u0001'

export default function BoardLikers(props: BoardLikersProps) {
  // Keyed: nothing of one board survives into another.
  return <Likers key={props.projectId} {...props} />
}

function Likers({ projectId, reactionCount, reacted = false, pending = false, showCount = false }: BoardLikersProps) {
  const { t } = useTranslation()
  const [settled, setSettled] = useState(() => ({ count: pending ? 0 : reactionCount, reacted }))
  const [preview, setPreview] = useState<BoardLikersResponse | null>(null)
  const [failed, setFailed] = useState(false)
  const [open, setOpen] = useState(false)
  const close = useCallback(() => setOpen(false), [])

  if (!pending && (settled.count !== reactionCount || settled.reacted !== reacted)) {
    setSettled({ count: reactionCount, reacted })
    if (!(reactionCount > 0)) setPreview(null)
  }

  useEffect(() => {
    if (!(settled.count > 0)) return undefined
    let cancelled = false
    getBoardLikers(projectId, { pageSize: PREVIEW_SIZE })
      .then(data => { if (!cancelled) { setPreview(data); setFailed(false) } })
      .catch(() => { if (!cancelled) setFailed(true) }) // a row already shown stays
    return () => { cancelled = true }
  }, [projectId, settled])

  const people = preview?.results ?? []
  const sentence = likedBySentence(preview?.total ?? 0)
  const name = atHandle(people[0])
  let row = null
  if (settled.count > 0 && sentence && name) {
    const [before, after = ''] = t(sentence.key, { name: NAME_SLOT, n: sentence.n }).split(NAME_SLOT)
    row = (
      <button type="button" className={styles.row} onClick={() => setOpen(true)} aria-haspopup="dialog">
        <span className={styles.stack} aria-hidden="true">
          {people.slice(0, PREVIEW_SIZE).map(p => (
            <span key={p.user_id} className={styles.face}>
              <Avatar src={p.avatar_url} name={userHandle(p)} size={32} tint={p.user_id} />
            </span>
          ))}
        </span>
        <span className={styles.sentence}>
          {before && <span className={styles.words}>{before}</span>}
          <span className={styles.name}>{name}</span>
          {after && <span className={styles.words}>{after}</span>}
        </span>
        <span className={styles.chevron} aria-hidden="true">›</span>
      </button>
    )
  } else if (showCount && settled.count > 0 && (preview || failed)) {
    row = (
      <p className={styles.count}>
        {t(settled.count === 1 ? 'board.likeCountOne' : 'board.likeCountMany', { n: settled.count })}
      </p>
    )
  }

  return (
    <>
      {row}
      {open && <LikersSheet projectId={projectId} onClose={close} />}
    </>
  )
}

interface ListState {
  people: BoardLiker[]
  page: number
  hasMore: boolean
  reason: string | null
  /** Rows are keyed on it: a reload from page 1 drops their follow state. */
  generation: number
}

/** Mounted only while open, so every opening reads the list afresh. */
function LikersSheet({ projectId, onClose }: { projectId: number | string; onClose: () => void }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const followEnabled = useFollowEnabled()
  const [list, setList] = useState<ListState | null>(null)
  const [loading, setLoading] = useState(true)
  const [failedPage, setFailedPage] = useState<number | null>(null)
  const requestRef = useRef(0)

  const load = useCallback(async (page: number) => {
    const request = ++requestRef.current
    setLoading(true)
    setFailedPage(null)
    try {
      const data = await getBoardLikers(projectId, { page, pageSize: PAGE_SIZE })
      if (request !== requestRef.current) return
      setList(prev => ({
        people: mergeLikers(page > 1 && prev ? prev.people : [], data.results),
        page,
        hasMore: !!data.has_more,
        reason: data.reason ?? null,
        generation: page > 1 && prev ? prev.generation : request,
      }))
    } catch {
      if (request === requestRef.current) setFailedPage(page)
    } finally {
      if (request === requestRef.current) setLoading(false)
    }
  }, [projectId])

  useEffect(() => {
    load(1)
    // A guest who verifies from this sheet gets the follow answers anew.
    const onVerified = () => { load(1) }
    window.addEventListener('archithon:verified', onVerified)
    return () => {
      requestRef.current += 1
      window.removeEventListener('archithon:verified', onVerified)
    }
  }, [load])

  // Escape closes the sheet only when nothing is open above it (the unfollow
  // question, the verify gate): that window owns the key.
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.key === 'Escape' && document.querySelectorAll('[aria-modal="true"]').length === 1) onClose()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [onClose])

  function openProfile(person: BoardLiker) {
    onClose()
    navigate(person.is_me ? '/user/me' : `/user/${person.user_id}`)
  }

  return (
    <Modal
      open
      portal
      onClose={onClose}
      title={t('likers.title')}
      closeLabel={t('messaging.close')}
      closeOnEscape={false}
    >
      <div className={styles.scroller}>
        {list && list.people.length > 0 && (
          <ul className={styles.list}>
            {list.people.map(person => (
              <LikerRow
                key={`${list.generation}-${person.user_id}`}
                person={person}
                reason={list.reason}
                followEnabled={followEnabled}
                onOpen={openProfile}
              />
            ))}
          </ul>
        )}
        {loading && !list && (
          <div role="status" aria-label={t('likers.loading')}>
            {[0, 1, 2].map(i => (
              <div key={i} className={styles.skeletonRow}>
                <Skeleton width={44} height={44} radius="50%" />
                <Skeleton width="45%" height={16} radius="var(--radius-xs)" />
              </div>
            ))}
          </div>
        )}
        {list && !loading && list.people.length === 0 && !list.hasMore && (
          <p className={styles.empty}>{t('likers.empty')}</p>
        )}
        {failedPage !== null && (
          <div role="alert">
            <EmptyState neutral title={t('likers.loadError')} actionLabel={t('socialBoard.retry')} onAction={() => load(failedPage)} />
          </div>
        )}
        {list?.hasMore && failedPage === null && (
          <button type="button" className={styles.more} onClick={() => load(list.page + 1)} disabled={loading}>
            {t('notifications.loadMore')}
          </button>
        )}
      </div>
    </Modal>
  )
}

interface LikerRowProps {
  person: BoardLiker
  reason: string | null
  followEnabled: boolean
  onOpen: (person: BoardLiker) => void
}

/** One person. Follow / unfollow behave as in messaging/FollowCta. */
function LikerRow({ person, reason, followEnabled, onOpen }: LikerRowProps) {
  const { t } = useTranslation()
  const [follow, setFollow] = useState(() => ({
    is_following: person.is_following,
    is_followed_by: person.is_followed_by,
    can_follow: person.can_follow,
  }))
  const [pending, setPending] = useState(false)
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const userId = person.user_id
  const label = atHandle(person) || t('messaging.unknownUser')
  const pill = followEnabled ? followPill({ ...follow, is_me: person.is_me }, reason) : null

  /** The server's answer replaces the guess (e.g. an opted-out target). */
  async function refreshStatus() {
    const seq = getBlockSeq(userId)
    try {
      const status = await getFollowStatus(userId)
      applyServerBlockedByMe(userId, status?.blocked_by_me, seq)
      setFollow({
        is_following: !status.blocked_by_me && status.is_following,
        is_followed_by: !!status.is_followed_by,
        can_follow: !status.blocked_by_me && status.can_follow,
      })
    } catch {
      // Keep what is shown; the next tap asks the server again.
    }
  }

  async function handleFollow() {
    if (pending) return
    // A guest without the server's permission: open the gate, no API call.
    if (!follow.can_follow) {
      window.dispatchEvent(new CustomEvent('archithon:verify-required', { detail: { reason: 'messaging' } }))
      return
    }
    const prev = follow
    setPending(true)
    setError(null)
    setFollow({ ...prev, is_following: true }) // optimistic
    try {
      const res = await followUser(userId)
      setFollow(cur => (typeof res?.is_following === 'boolean'
        ? { is_following: res.is_following, is_followed_by: !!res.is_followed_by, can_follow: !!res.can_follow }
        : { ...cur, is_following: true }))
    } catch (err) {
      setFollow(prev)
      // VerifyRequiredError: the global modal already explains — stay silent.
      if (!(err instanceof VerifyRequiredError)) {
        setError('follow.followError')
        await refreshStatus()
      }
    } finally {
      setPending(false)
    }
  }

  async function handleUnfollowConfirm() {
    if (pending) return
    const prev = follow
    setConfirmOpen(false)
    setPending(true)
    setError(null)
    setFollow({ ...prev, is_following: false, can_follow: true }) // optimistic
    try {
      await unfollowUser(userId)
      await refreshStatus()
    } catch (err) {
      setFollow(prev)
      if (!(err instanceof VerifyRequiredError)) setError('follow.unfollowError')
    } finally {
      setPending(false)
    }
  }

  return (
    <li>
      <div className={styles.item}>
        <button type="button" className={styles.person} onClick={() => onOpen(person)}>
          <Avatar src={person.avatar_url} name={userHandle(person)} size={44} tint={userId} />
          <span className={styles.handle}>{label}</span>
        </button>
        {pill && (
          <button
            type="button"
            className={`${styles.pill} ${pill === 'following' ? styles.following : ''}`}
            onClick={pill === 'following' ? () => { setError(null); setConfirmOpen(true) } : handleFollow}
            disabled={pending}
          >
            {t(`follow.${pill}`)}
          </button>
        )}
      </div>
      {error && <p className={styles.error} role="alert">{t(error)}</p>}
      {confirmOpen && follow.is_following && (
        <ConfirmDialog
          open
          tone="danger"
          zIndex={320}
          title={t('follow.unfollowConfirmTitle', { name: label })}
          body={t('follow.unfollowConfirmBody')}
          cancelLabel={t('messaging.close')}
          confirmLabel={t('follow.unfollowConfirm')}
          confirmDisabled={pending}
          onCancel={() => setConfirmOpen(false)}
          onConfirm={handleUnfollowConfirm}
        />
      )}
    </li>
  )
}
