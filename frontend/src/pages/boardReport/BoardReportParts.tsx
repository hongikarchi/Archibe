import { useState } from 'react'
import type { ReactNode, SVGProps } from 'react'
import { useTranslation } from '../../i18n/index.ts'
import { userHandle } from '../../utils/userIdentity.ts'
import { MetaLine, OwnerPill } from '../../components/PersonaReportPage.tsx'
import btn from '../../components/Button.module.css'
import BuildingTile from '../boardDetail/BuildingTile.tsx'
import tileStyles from '../boardDetail/BuildingTile.module.css'
import r from './boardReport.module.css'
import type { BoardBuilding } from '../../types/api.ts'
import ConfirmDialog from '../../components/ConfirmDialog.tsx'

/* Presentational pieces of the merged board report page (BoardReportPage).
 * All state lives in the page / hooks; these only render slots handed to
 * PersonaReportBody (topNotice, metaSlot, titleSlot, actionsSlot, likedSlot,
 * footerSlot). */

const ICON: SVGProps<SVGSVGElement> = { width: 18, height: 18, viewBox: '0 0 24 24', fill: 'none', stroke: 'currentColor', strokeWidth: 2, strokeLinecap: 'round', strokeLinejoin: 'round', 'aria-hidden': true }

export function IconEdit() {
  return (
    <svg {...ICON}>
      <path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7" />
      <path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z" />
    </svg>
  )
}
export function IconClose() {
  return <svg {...ICON}><line x1="18" y1="6" x2="6" y2="18" /><line x1="6" y1="6" x2="18" y2="18" /></svg>
}
export function IconShare() {
  return (
    <svg {...ICON}>
      <path d="M4 12v8a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-8" /><polyline points="16 6 12 2 8 6" /><line x1="12" y1="2" x2="12" y2="15" />
    </svg>
  )
}
function IconCheck() {
  return <svg {...ICON}><polyline points="20 6 9 17 4 12" /></svg>
}
function IconHeart({ filled }: { filled?: boolean }) {
  return (
    <svg {...ICON} width="16" height="16" fill={filled ? 'currentColor' : 'none'} strokeWidth="2.2">
      <path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z" />
    </svg>
  )
}

/** Soft notice row above the hero: stale / legacy report + manual regenerate. */
export function ReportNotice({ text, busy, failed, onRegenerate }: { text?: ReactNode; busy?: boolean; failed?: boolean; onRegenerate?: () => void }) {
  const { t } = useTranslation()
  return (
    <div className={r.notice} role="status">
      <span className={r.noticeText}>
        {text}
        {failed && <span className={r.noticeFail}>{t('persona.regenFail')}</span>}
      </span>
      <button type="button" className={r.noticeBtn} onClick={onRegenerate} disabled={busy}>
        {busy ? t('persona.reportRegenerating') : t('persona.regenNow')}
      </button>
    </div>
  )
}

/** Owner meta row: building and like counts · visibility toggle pill. */
interface OwnerMetaProps {
  isPublic: boolean
  buildingCount: number
  reactionCount?: number
  onToggleVisibility: (next: 'public' | 'private') => void
  disabled?: boolean
}
export function OwnerMeta({ isPublic, buildingCount, reactionCount, onToggleVisibility, disabled }: OwnerMetaProps) {
  const { t } = useTranslation()
  return (
    <MetaLine buildingCount={buildingCount} reactionCount={reactionCount}>
      <button
        type="button"
        className={r.visBtn}
        onClick={() => onToggleVisibility(isPublic ? 'private' : 'public')}
        disabled={disabled}
        aria-label={isPublic ? `${t('board.public')}, ${t('board.makePrivate')}` : `${t('board.private')}, ${t('board.makePublic')}`}
      >
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" aria-hidden="true"
             stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
          <rect x="3" y="11" width="18" height="11" rx="2" ry="2" />
          <path d={isPublic ? 'M7 11V7a5 5 0 0 1 9.9-1' : 'M7 11V7a5 5 0 0 1 10 0v4'} />
        </svg>
        {isPublic ? t('board.public') : t('board.private')}
      </button>
    </MetaLine>
  )
}

/** Viewer meta row: building and like counts · owner pill "@handle ›". */
interface ViewerMetaProps {
  owner?: { user_id?: number | string; handle?: string; display_name?: string; [k: string]: any } | null
  isPublic: boolean
  buildingCount: number
  reactionCount?: number
  onOpenOwner?: () => void
}
export function ViewerMeta({ owner, isPublic, buildingCount, reactionCount, onOpenOwner }: ViewerMetaProps) {
  const { t } = useTranslation()
  const handle = userHandle(owner)
  return (
    <MetaLine buildingCount={buildingCount} reactionCount={reactionCount} lead={isPublic ? undefined : t('board.private')}>
      {owner?.user_id && handle && <OwnerPill label={`@${handle}`} onClick={onOpenOwner} />}
    </MetaLine>
  )
}

/** Owner tools row: continue exploring · edit toggle · share. */
interface OwnerToolsProps {
  onResume?: () => void
  resumeDisabled?: boolean
  isEditMode?: boolean
  editDisabled?: boolean
  onToggleEdit?: () => void
  onShare?: () => void
}
export function OwnerTools({ onResume, resumeDisabled, isEditMode, editDisabled, onToggleEdit, onShare }: OwnerToolsProps) {
  const { t } = useTranslation()
  return (
    <div className={r.toolRow}>
      {onResume && (
        <button type="button" className={`${btn.strong} ${r.main}`} onClick={onResume} disabled={resumeDisabled}>
          {t('board.continueExploring')}
        </button>
      )}
      <button
        type="button"
        className={`${r.round} ${isEditMode ? r.roundActive : ''}`}
        onClick={onToggleEdit}
        disabled={editDisabled}
        aria-label={isEditMode ? t('board.cancel') : t('board.editBoard')}
        aria-pressed={isEditMode}
      >
        {isEditMode ? <IconClose /> : <IconEdit />}
      </button>
      <button type="button" className={r.round} onClick={onShare} aria-label={t('board.share')}>
        <IconShare />
      </button>
    </div>
  )
}

/** Viewer tools row: reaction button + share. */
interface ViewerToolsProps {
  isReacted?: boolean
  reactionCount?: number
  pending?: boolean
  error?: ReactNode
  onToggleReaction?: () => void
  onShare?: () => void
}
export function ViewerTools({ isReacted, reactionCount, pending, error, onToggleReaction, onShare }: ViewerToolsProps) {
  const { t } = useTranslation()
  return (
    <>
      <div className={r.toolRow}>
        <button
          type="button"
          className={`${btn.strong} ${r.main}`}
          onClick={onToggleReaction}
          disabled={pending}
          aria-pressed={isReacted}
        >
          <IconHeart filled={isReacted} />
          <span>{t('socialBoard.likeTaste', { n: reactionCount })}</span>
        </button>
        <button type="button" className={r.round} onClick={onShare} aria-label={t('board.share')}>
          <IconShare />
        </button>
      </div>
      {error && <div className={r.toolError} role="alert">{error}</div>}
    </>
  )
}

/** Edit-mode title: board-name input; Enter / check saves, Escape cancels. */
interface TitleEditProps {
  value: string
  onChange: (value: string) => void
  onCommit: () => void
  onCancel: () => void
  canSave?: boolean
  busy?: boolean
}
export function TitleEdit({ value, onChange, onCommit, onCancel, canSave, busy }: TitleEditProps) {
  const { t } = useTranslation()
  return (
    <div className={r.titleEdit}>
      <input
        className={r.titleInput}
        value={value}
        onChange={e => onChange(e.target.value)}
        onKeyDown={e => {
          if (e.key === 'Enter') { e.preventDefault(); if (canSave) onCommit() }
          else if (e.key === 'Escape') onCancel()
        }}
        maxLength={60}
        disabled={!!busy}
        aria-label={t('board.nameLabel')}
        placeholder={t('board.namePlaceholder')}
      />
      <button type="button" className={r.titleBtn} onClick={onCommit} disabled={!canSave || !!busy} aria-label={t('board.save')}>
        <IconCheck />
      </button>
    </div>
  )
}

/** Edit-mode liked buildings: selectable grid (the delete bar is EditActionBar). */
interface EditGridProps {
  buildings: BoardBuilding[]
  selectedIds: Set<string>
  onToggleSelect?: (id: string) => void
}
export function EditGrid({ buildings, selectedIds, onToggleSelect }: EditGridProps) {
  const { t } = useTranslation()
  return (
    <section className={r.editSection}>
      <h2 className={r.editHead}>{t('detailB3.buildingsYouLiked')}</h2>
      <div className={tileStyles.grid}>
        {buildings.map(building => {
          const bid = building.image_id || building.canonical_bld_id || building.building_id || building.id
          return (
            <BuildingTile
              key={bid}
              building={building}
              isEditMode
              isSelected={selectedIds.has(bid)}
              onToggleSelect={onToggleSelect}
            />
          )
        })}
      </div>
      <div className={r.editPad} />
    </section>
  )
}

/** Quiet "delete board" link; asks in a dialog first. */
export function DeleteFooter({ onDelete }: { onDelete: () => void | Promise<void> }) {
  const { t } = useTranslation()
  const [asking, setAsking] = useState(false)
  const [deleting, setDeleting] = useState(false)

  // onDelete leaves the page on success and toasts on failure.
  async function confirmDelete() {
    setDeleting(true)
    try {
      await onDelete()
    } finally {
      setDeleting(false)
      setAsking(false)
    }
  }

  return (
    <div className={r.foot}>
      <button type="button" className={r.footLink} onClick={() => setAsking(true)}>{t('board.deleteBoard')}</button>
      <ConfirmDialog
        open={asking}
        tone="danger"
        title={t('board.deleteBoardAsk')}
        body={t('board.deleteBoardBody')}
        cancelLabel={t('board.cancel')}
        confirmLabel={t('board.deleteOk')}
        busy={deleting}
        onCancel={() => setAsking(false)}
        onConfirm={confirmDelete}
      />
    </div>
  )
}
