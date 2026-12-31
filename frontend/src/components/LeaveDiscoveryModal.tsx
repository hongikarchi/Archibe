import Modal from './Modal.tsx'
import { useTranslation } from '../i18n/index.ts'
import btn from './Button.module.css'
import s from './LeaveDiscoveryModal.module.css'

/**
 * LeaveDiscoveryModal — Discovery leave-warning (title / body / two pills).
 * Presentational: DiscoveryPage owns the open state and the stay / leave logic.
 *
 *  - `converged`  likeCount >= TASTE_NUDGE_THRESHOLD (picks title + body copy)
 *  - `promoting`  leave is auto-promoting to Taste: both pills disabled and the
 *                 leave pill shows a spinner + "Saving…"
 *  - `onStay`     "Keep exploring" and Modal close (Esc / backdrop / X)
 *  - `onLeave`    "Leave anyway"
 *  - `errorMessage` set when the auto-promote failed: shows that line and swaps
 *                 the pills for "leave" / "retry" (`onRetry`) buttons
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
  const title = converged ? t('discovery.leaveModal.titleConverged') : t('discovery.leaveModal.titleDraft')
  const body = converged ? t('discovery.leaveModal.bodyConverged') : t('discovery.leaveModal.bodyDraft')
  const saving = (
    <>
      <span aria-hidden="true" className={s.spinner} style={{ animation: 'spin 0.8s linear infinite' }} />
      {t('discovery.leaveModal.saving')}
    </>
  )

  return (
    <Modal
      open
      onClose={onStay}
      zIndex={1000}
      closeLabel={t('modalB3.close')}
      width={480}
      ariaLabel={title}
    >
      <h2 className={s.title}>{title}</h2>
      <p className={s.text}>{body}</p>

      {errorMessage && <p className={s.errorLine} role="alert">{errorMessage}</p>}

      <div className={s.row}>
        <button type="button" className={`${btn.secondary} ${s.pill}`} onClick={onLeave} disabled={promoting}>
          {promoting && !errorMessage ? saving : t('discovery.leaveModal.leave')}
        </button>
        {errorMessage ? (
          <button type="button" className={`${btn.cta} ${s.pill}`} onClick={onRetry} disabled={promoting}>
            {promoting ? saving : t('discovery.retry')}
          </button>
        ) : (
          <button type="button" className={`${btn.cta} ${s.pill}`} onClick={onStay} disabled={promoting}>
            {t('discovery.leaveModal.stay')}
          </button>
        )}
      </div>
    </Modal>
  )
}
