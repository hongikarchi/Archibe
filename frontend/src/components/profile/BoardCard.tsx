import { useNavigate } from 'react-router-dom'
import { useTranslation } from '../../i18n/index.ts'
import type { ProfileBoard } from '../../types/api.ts'
import s from './BoardCard.module.css'
import ArchScene from '../ArchScene.tsx'
import scene from '../ArchScene.module.css'

/**
 * BoardCard — the arch card of the profile boards grid (DESIGN.md §8.7):
 *   2:3 scene + white label plate with the name (2-line clamp) and one meta line
 *   "공개 · 건물 N개" / "비공개 · 건물 N개".
 *
 * Tap navigates to /board/<id>. In select mode (P6 bulk edit, owner) a tap
 * toggles selection instead and a selection circle shows top-right.
 *
 * Props: board, isOwner, selectMode, isSelected, onSelectToggle(board_id),
 *   ownerLabel (optional '@handle' -- Liked tab: shown in place of the
 *   public/private word, since every liked board is someone else's public one),
 *   onOpen (replaces the navigation), hideVisibility (count only).
 */
interface BoardCardProps {
  board: ProfileBoard
  isOwner?: boolean
  selectMode?: boolean
  isSelected?: boolean
  onSelectToggle?: (boardId: string) => void
  ownerLabel?: string
  onOpen?: (boardId: string) => void
  hideVisibility?: boolean
}

export default function BoardCard({
  board,
  isOwner = false,
  selectMode = false,
  isSelected = false,
  onSelectToggle = () => {},
  ownerLabel = '',
  onOpen,
  hideVisibility = false,
}: BoardCardProps) {
  const { t } = useTranslation()
  const navigate = useNavigate()

  const isPrivate = board.visibility === 'private'
  const count = board.building_count ?? 0
  const countText = t(count === 1 ? 'board.buildingCountOne' : 'board.buildingCountMany', { n: count })
  const meta = hideVisibility
    ? countText
    : `${ownerLabel || t(isPrivate ? 'board.private' : 'board.public')}, ${countText}`

  function handleClick() {
    if (selectMode) {
      onSelectToggle(board.board_id)
      return
    }
    if (onOpen) {
      onOpen(board.board_id)
      return
    }
    navigate('/board/' + board.board_id)
  }

  return (
    <div
      className={s.tile}
      onClick={handleClick}
      role="button"
      tabIndex={0}
      aria-pressed={selectMode && isOwner ? isSelected : undefined}
      aria-label={board.name}
      onKeyDown={e => {
        if (e.target !== e.currentTarget) return
        if (e.key === 'Enter' || e.key === ' ') {
          e.preventDefault()
          handleClick()
        }
      }}
      style={{ boxShadow: isSelected ? '0 0 0 3px var(--accent-1)' : 'none' }}
    >
      <ArchScene still arch={board.persona_arch} archShare={0.6} groundShare={0.33} floorMin={104}>
        <div className={scene.plate}>
          <h2 className={scene.plateTitle}>{board.name}</h2>
          <p className={scene.plateMeta}>{meta}</p>
        </div>
      </ArchScene>

      {/* Select mode: selection circle (owner only), top-right */}
      {selectMode && isOwner && (
        <div
          aria-label={isSelected ? t('board.selected') : t('board.notSelected')}
          style={{
            position: 'absolute', top: 12, right: 12,
            width: 28, height: 28, borderRadius: '50%',
            border: isSelected ? 'none' : '2px solid rgba(255,255,255,0.9)',
            background: isSelected ? 'var(--accent-1)' : 'rgba(0,0,0,0.4)',
            backdropFilter: 'blur(10px)', WebkitBackdropFilter: 'blur(10px)',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            transition: 'background 0.15s cubic-bezier(0.4,0,0.2,1), border 0.15s cubic-bezier(0.4,0,0.2,1)',
            pointerEvents: 'none',
          }}
        >
          {isSelected && (
            <svg width="14" height="14" viewBox="0 0 24 24" fill="none"
                 stroke="#fff" strokeWidth="2.5"
                 strokeLinecap="round" strokeLinejoin="round">
              <polyline points="20 6 9 17 4 12" />
            </svg>
          )}
        </div>
      )}
    </div>
  )
}
