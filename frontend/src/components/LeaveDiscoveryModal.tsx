import ConfirmDialog from './ConfirmDialog.tsx'
import { useTranslation } from '../i18n/index.ts'
import w from './Window.module.css'

/**
 * LeaveDiscoveryModal — Discovery leave warning, as a dialog.
 * Presentational: DiscoveryPage owns the open state and the stay / leave logic.
 *
 *  - `converged`  likeCount >= TASTE_NUDGE_THRESHOLD (picks title + body copy)
 *  - `promoting`  leave is auto-promoting to Taste: both buttons disabled and
 *                 the one that started it shows a spinner + "Saving…"
 *  - `onStay`     "Keep exploring", Esc and a tap outside, also while promoting
 *  - `onLeave`    "Leave anyway"
 *  - `errorMessage` set when the auto-promote failed: shows that line and swaps
 *                 the buttons for "leave" / "retry" (`onRetry`)
 */
interface LeaveDiscoveryModalProps {
  converged: boolean
  promoting?: boolean
  errorMessage?: string | null
  onStay: () => void
  onLeave: () => void
  onRetry: () => void
}

export default function LeaveDiscoveryModal({ converged, promoting, errorMessage, onStay, onLeave, onRetry }: LeaveDiscoveryModalProps) {
  const { t } = useTranslation()
  const saving = (
    <>
      <span aria-hidden="true" className={w.spinner} />
      {t('discovery.leaveModal.saving')}
    </>
  )
  const leave = t('discovery.leaveModal.leave')
  const main = errorMessage ? t('discovery.retry') : t('discovery.leaveModal.stay')

  return (
    <ConfirmDialog
      open
      zIndex={1000}
      title={t(converged ? 'discovery.leaveModal.titleConverged' : 'discovery.leaveModal.titleDraft')}
      body={t(converged ? 'discovery.leaveModal.bodyConverged' : 'discovery.leaveModal.bodyDraft')}
      error={errorMessage}
      busy={promoting}
      closableWhileBusy
      cancelLabel={promoting && !errorMessage ? saving : leave}
      onCancel={onLeave}
      confirmLabel={promoting && errorMessage ? saving : main}
      onConfirm={errorMessage ? onRetry : onStay}
      onClose={onStay}
    />
  )
}
