import { useEffect, useRef, useState } from 'react'
import type { FinalReport } from '../types/api.ts'
import { updateProject, VerifyRequiredError } from '../api/projects.ts'
import styles from './SaveBoardModal.module.css'
import { useTranslation } from '../i18n/index.ts'
import { isAiName, localizeReport } from '../utils/reportText.ts'
import Modal from './Modal.tsx'
import btn from './Button.module.css'
import w from './Window.module.css'
import { describeSaveError } from '../utils/apiError.ts'

/**
 * SaveBoardModal — shown after report completion (or from re-entry banner).
 *
 * Props:
 *   projectId   — backend project ID (string)
 *   finalReport — report object; persona_type used to pre-fill name
 *   onSaved     — called with { name, visibility } after successful PATCH
 *   onClose     — called when user dismisses without saving
 *
 * API: PATCH /api/v1/projects/{projectId}/ { is_temp: false, name, visibility }
 * Built on the shared Modal component (DESIGN.md §8.10).
 */
interface SaveBoardModalProps {
  projectId: string
  finalReport?: FinalReport | null
  onSaved: (saved: { name: string; visibility: 'private' | 'public' }) => void
  onClose: () => void
}

export default function SaveBoardModal({ projectId, finalReport, onSaved, onClose }: SaveBoardModalProps) {
  const { t, language } = useTranslation()
  const suggestedName = localizeReport(finalReport, language)?.persona_type
  const defaultName = suggestedName || t('board.defaultName')

  const [name, setName] = useState(defaultName)
  // FRONT-PEOPLE-FEED-1 (2026-09-03): defaults to public.
  //
  // The /people discovery feed only surfaces a user whose taste report lives on
  // a PUBLIC project. With the old 'private' default the board was saved as
  // private and its card never appeared, which looked like a bug.
  //
  // The toggle is unchanged and right here in the same dialog, so this only
  // moves which option is pre-selected — it never publishes silently.
  const [visibility, setVisibility] = useState<'private' | 'public'>('public')
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const nameInputRef = useRef<HTMLInputElement>(null)

  // Autofocus the name input — after Modal's own panel-focus effect (this
  // effect belongs to the parent SaveBoardModal, so it runs after Modal's
  // child effect), otherwise Modal's panelRef.focus() steals it back.
  useEffect(() => { nameInputRef.current?.focus() }, [])

  async function handleSave() {
    const trimmed = name.trim()
    if (!trimmed || saving) return
    setSaving(true)
    setError(null)
    try {
      await updateProject(projectId, { is_temp: false, name: trimmed, visibility })
      onSaved({ name: trimmed, visibility })
    } catch (err) {
      if (err instanceof VerifyRequiredError) {
        // Global VerifyGateModal is already mounted via the
        // 'archithon:verify-required' event dispatched by updateProject.
        // Leave this sheet open (not onClose()) so the user can retry the
        // save after verifying — keeps their name/visibility choices intact.
        setSaving(false)
        return
      }
      const { reason, code } = describeSaveError(err)
      // Raw failure for debugging - status / detail / name only, never tokens.
      console.warn('[SaveBoardModal] save failed', { status: err?.status, detail: err?.data?.detail, name: err?.name })
      const base = reason === 'unknown' ? t('board.saveError') : t(`board.saveError_${reason}`)
      setError(`${base} (${code})`)
      setSaving(false)
    }
  }

  return (
    <Modal
      open
      portal
      onClose={onClose}
      title={t('board.saveTitle')}
      closeLabel={t('modalB3.close')}
      zIndex={1000}
      closeOnEscape={false}
    >
      <p className={w.text}>{t('board.saveSubtitle')}</p>

      <label className={w.label} htmlFor="save-board-name">{t('board.nameLabel')}</label>
      <input
        id="save-board-name"
        ref={nameInputRef}
        className={w.input}
        type="text"
        value={name}
        onChange={e => setName(e.target.value)}
        maxLength={200}
        placeholder={t('board.namePlaceholder')}
      />
      {!!suggestedName && name === suggestedName && isAiName(finalReport) && <p className={w.hint}>{t('ai.suggestedName')}</p>}

      <p id="save-board-visibility" className={w.label}>{t('board.visibilityLabel')}</p>
      <div className={styles.chips} role="group" aria-labelledby="save-board-visibility">
        {([
          { value: 'private', labelKey: 'board.private' },
          { value: 'public',  labelKey: 'board.public' },
        ] as const).map(opt => (
          <button
            key={opt.value}
            type="button"
            className={btn.chip}
            aria-pressed={visibility === opt.value}
            onClick={() => setVisibility(opt.value)}
          >
            {t(opt.labelKey)}
          </button>
        ))}
      </div>
      <p className={w.hint}>{t('board.publicHint')}</p>

      {error && (
        <p className={styles.error} role="alert">
          <svg viewBox="0 0 24 24" fill="none" aria-hidden="true">
            <circle cx="12" cy="12" r="10" fill="currentColor" />
            <path d="M8.5 8.5l7 7M15.5 8.5l-7 7" stroke="var(--color-card)" strokeWidth="2.2" strokeLinecap="round" />
          </svg>
          <span>{error}</span>
        </p>
      )}

      <div className={`${w.stack} ${styles.save}`}>
        <button type="button" className={btn.cta} onClick={handleSave} disabled={saving || !name.trim()}>
          {saving ? (
            <>
              <span className={w.spinner} aria-hidden="true" />
              {t('board.saving')}
            </>
          ) : t('board.save')}
        </button>
      </div>
    </Modal>
  )
}
