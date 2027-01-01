import { useState } from 'react'
import Modal from '../Modal.tsx'
import { useTranslation } from '../../i18n/index.ts'
import { reportTarget } from '../../api/messaging.ts'
import { VerifyRequiredError } from '../../api/projects.ts'
import ConfirmDialog from '../ConfirmDialog.tsx'
import btn from '../Button.module.css'
import w from '../Window.module.css'

const REASON_MAX = 500

/**
 * ReportDialog — optional-reason report form (FULL-MESSAGING-1).
 * `targetType`: 'user' | 'profile' | 'message'. System messages must never be
 * passed here (the backend rejects kind=system) — callers only offer the
 * report affordance on kind=user messages.
 * The form is a sheet, the "received" result a dialog; both above the messages
 * page (zIndex 320 > 300).
 */
interface ReportDialogProps {
  targetType: 'user' | 'profile' | 'message'
  targetId: number | string
  onClose: () => void
}

export default function ReportDialog({ targetType, targetId, onClose }: ReportDialogProps) {
  const { t } = useTranslation()
  const [reason, setReason] = useState('')
  const [submitting, setSubmitting] = useState(false)
  const [done, setDone] = useState(false)
  const [error, setError] = useState<string | null>(null)

  async function handleSubmit() {
    if (submitting) return
    setSubmitting(true)
    setError(null)
    try {
      await reportTarget({ targetType, targetId, reason: reason.trim() })
      setDone(true)
    } catch (err) {
      if (err instanceof VerifyRequiredError) {
        onClose()
        return
      }
      setError((err as any)?.status === 429 ? 'messaging.reportRate' : 'messaging.reportError')
    } finally {
      setSubmitting(false)
    }
  }

  if (done) {
    return (
      <ConfirmDialog
        open
        zIndex={320}
        title={t('messaging.reportDoneTitle')}
        body={t('messaging.reportDone')}
        confirmLabel={t('messaging.close')}
        onConfirm={onClose}
        onCancel={onClose}
      />
    )
  }

  return (
    <Modal
      open
      onClose={onClose}
      zIndex={320}
      portal
      title={t('messaging.reportTitle')}
      closeLabel={t('messaging.close')}
    >
      <label className={w.label} htmlFor="messaging-report-reason">
        {t('messaging.reportReasonLabel')}
      </label>
      <textarea
        id="messaging-report-reason"
        className={w.textarea}
        value={reason}
        maxLength={REASON_MAX}
        placeholder={t('messaging.reportReasonPlaceholder')}
        onChange={e => setReason(e.target.value)}
        readOnly={submitting}
      />
      {error && <p className={w.error} role="alert">{t(error)}</p>}
      <div className={w.actions}>
        <button type="button" className={btn.secondary} onClick={onClose}>
          {t('messaging.cancel')}
        </button>
        <button type="button" className={btn.cta} onClick={handleSubmit} disabled={submitting}>
          {submitting ? t('messaging.sending') : t('messaging.reportSubmit')}
        </button>
      </div>
    </Modal>
  )
}
