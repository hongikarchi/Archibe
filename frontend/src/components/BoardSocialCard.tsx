/**
 * BoardSocialCard.jsx
 * One public board in the /people feed (mock: social-board-like.html).
 *
 * Collapsed — a non-interactive <article>; a stretched sibling <button> opens the
 *   card and the heart is a separate sibling button above it (no nested controls).
 *   The arch card (DESIGN.md §8.7): 2:3 scene, white label plate (board name,
 *   owner handle), heart top-right (hidden on the viewer's own board). The heart
 *   toggles the like and never expands the card.
 * Expanded — the SAME element grows to span the full grid row as a rounded
 *   panel holding ONLY the read-only viewer persona report (PersonaReportBody)
 *   in an internal scroller, with a round X pinned top-right. Data comes from
 *   the page (`report` = usePublicBoardReport state).
 *
 * The page owns expand state, FLIP animation and like state; this component is
 * controlled (`board` carries is_reacted / reaction_count so the collapsed and
 * expanded hearts can never disagree).
 *
 * Props:
 *   board       {object}   feed item (see api/people.js)
 *   expanded    {boolean}
 *   onToggle    {(boardId) => void}   open / close
 *   onLike      {(board) => void}     like / unlike
 *   likePending {boolean}             the like request has not been answered yet
 *   registerRef {(boardId, el|null) => void}  page-level element registry (FLIP)
 *   report      {{status, data, retry}|undefined}  public report state (expanded only)
 */

import { useEffect, useRef, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import { PersonaReportBody, ReportSkeleton } from './PersonaReportPage.tsx'
import EmptyState from './EmptyState.tsx'
import BoardLikers from './BoardLikers.tsx'
import { useTranslation } from '../i18n/index.ts'
import { atHandle } from '../utils/userIdentity.ts'
import styles from './BoardSocialCard.module.css'
import ArchScene from './ArchScene.tsx'
import scene from './ArchScene.module.css'

function HeartIcon({ size }: { size: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M20.8 4.6a5.5 5.5 0 0 0-7.8 0L12 5.7l-1-1.1a5.5 5.5 0 0 0-7.8 7.8l1 1.1L12 21.2l7.8-7.7 1-1.1a5.5 5.5 0 0 0 0-7.8z" />
    </svg>
  )
}

interface BoardSocialCardProps {
  board: Record<string, any> // TODO(ts): feed item shape (api/people.ts)
  expanded: boolean
  onToggle: (boardId: number | string) => void
  onLike?: (board: Record<string, any>) => void // TODO(ts)
  likePending?: boolean
  registerRef?: (boardId: number | string, el: HTMLElement | null) => void
  report?: { status: string; data?: any; retry?: () => void } // TODO(ts): usePublicBoardReport state
}

export default function BoardSocialCard({ board, expanded, onToggle, onLike, likePending = false, registerRef, report }: BoardSocialCardProps) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const id = board.board_id
  const rootRef = useRef<HTMLElement | null>(null)
  const closeRef = useRef<HTMLButtonElement>(null)
  const openRef = useRef<HTMLButtonElement>(null)
  const wasExpandedRef = useRef(false)

  // Focus: into the card on open, back to the tile on close.
  useEffect(() => {
    if (expanded) {
      closeRef.current?.focus({ preventScroll: true })
    } else if (wasExpandedRef.current) {
      const active = document.activeElement
      if (!active || active === document.body || rootRef.current?.contains(active)) {
        openRef.current?.focus({ preventScroll: true })
      }
    }
    wasExpandedRef.current = expanded
  }, [expanded])

  const setRoot = useCallback((el: HTMLElement | null) => {
    rootRef.current = el
    registerRef?.(id, el)
  }, [id, registerRef])

  const title = board.board_name || ''
  const isMe = !!board.is_me
  const liked = !!board.is_reacted

  function handleHeart(e: React.MouseEvent) {
    e.stopPropagation()
    if (isMe) return
    onLike?.(board)
  }

  const heartLabel = isMe ? t('socialBoard.likeOwn') : t(liked ? 'socialBoard.unlike' : 'socialBoard.like')
  const ownerLabel = atHandle(board)
  const reportData = report?.data
  const ownerId = reportData?.ownerId ?? board.user_id
  const likers = (
    <BoardLikers projectId={id} reactionCount={board.reaction_count ?? 0} reacted={liked} pending={likePending} showCount={isMe} />
  )

  return (
    <article
      ref={setRoot}
      data-board-id={id}
      className={`${scene.palette} ${styles.tile} ${expanded ? styles.exp : ''}`}
      role={expanded ? 'group' : undefined}
      tabIndex={expanded ? -1 : undefined}
      aria-label={expanded ? title : undefined}
    >
      {!expanded && (
        <div className={styles.frame}>
          <ArchScene still arch={board.persona_arch} archShare={0.6} groundShare={0.33} floorMin={104}>
            <div className={scene.plate}>
              <h2 className={scene.plateTitle}>{title}</h2>
              {ownerLabel && <p className={scene.plateMeta}>{ownerLabel}</p>}
            </div>
          </ArchScene>

          <button
            ref={openRef}
            type="button"
            className={styles.open}
            onClick={() => onToggle(id)}
            aria-label={t('socialBoard.openCard', { title })}
            aria-expanded="false"
          />

          {!isMe && (
            <button
              type="button"
              className={`${styles.frontHeart} ${liked ? styles.on : ''}`}
              onClick={handleHeart}
              aria-label={heartLabel}
              aria-pressed={liked}
            >
              <HeartIcon size={13} />
            </button>
          )}
        </div>
      )}

      {expanded && (
        <>
          <button
            ref={closeRef}
            type="button"
            className={styles.close}
            onClick={e => { e.stopPropagation(); onToggle(id) }}
            aria-label={t('socialBoard.closeCard')}
            aria-expanded="true"
          >
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" aria-hidden="true">
              <line x1="18" y1="6" x2="6" y2="18" />
              <line x1="6" y1="6" x2="18" y2="18" />
            </svg>
          </button>

          {/* data-report-content: the page fades this in late during the grow FLIP. */}
          <div className={styles.detail} data-report-content>
            {(!report || report.status === 'idle' || report.status === 'loading') && (
              <ReportSkeleton label={t('persona.loadingFetch')} />
            )}
            {report?.status === 'gone' && (
              <EmptyState
                neutral
                title={t('persona.unavailableTitle')}
                body={t('persona.unavailableBody')}
                actionLabel={t('socialBoard.closeCard')}
                onAction={() => onToggle(id)}
              />
            )}
            {report?.status === 'error' && (
              <div className={styles.note}>
                <p>{t('socialBoard.reportError')}</p>
                <button type="button" className={styles.retry} onClick={report.retry}>{t('socialBoard.retry')}</button>
              </div>
            )}
            {report?.status === 'ready' && reportData && (
              <PersonaReportBody
                canSaveImage={isMe}
                finalReport={reportData.finalReport}
                axisScores={reportData.axisScores}
                personaArch={reportData.personaArch}
                meta={{
                  buildingCount: reportData.likedBuildings.length,
                  reactionCount: board.reaction_count ?? 0,
                  ownerLabel: ownerLabel || undefined,
                  onOwner: ownerId != null ? () => navigate(`/user/${ownerId}`) : undefined,
                }}
                likedBuildings={reportData.likedBuildings}
                recommendations={reportData.recommendations}
                architects={reportData.architects}
                onOpenBuilding={(card: any) => { // TODO(ts)
                  const bid = card?.image_id || card?.canonical_bld_id || card?.building_id
                  if (bid) navigate(`/buildings/${bid}`)
                }}
                onOpenArchitect={(aid: string | number) => navigate(`/architects/${aid}`)}
                // Own board: no like button, only the row (none without likes).
                actionsSlot={isMe ? (board.reaction_count ? likers : null) : (
                  <>
                    <button
                      type="button"
                      className={`${styles.likePill} ${liked ? styles.on : ''}`}
                      onClick={handleHeart}
                      aria-pressed={liked}
                    >
                      <HeartIcon size={18} />
                      {t('socialBoard.likeTaste', { n: board.reaction_count ?? 0 })}
                    </button>
                    {likers}
                  </>
                )}
              />
            )}
          </div>
        </>
      )}
    </article>
  )
}
