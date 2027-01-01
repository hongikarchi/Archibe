import { useEffect, useId, useRef } from 'react'
import type { ReactNode } from 'react'
import Modal from './Modal.tsx'
import btn from './Button.module.css'
import w from './Window.module.css'

/**
 * ConfirmDialog — the only dialog (DESIGN.md §8.10): one question, or one short
 * result, answered with a button. Every other window is a sheet (`Modal`).
 *
 * Without `cancelLabel` there is one full-width button. With `middle` the three
 * buttons stack: main, middle, cancel. ESC and a tap outside call `onClose`,
 * which is `onCancel` unless the quiet button does something else.
 */
interface ConfirmDialogProps {
  open: boolean
  title: ReactNode
  body: ReactNode
  confirmLabel: ReactNode
  cancelLabel?: ReactNode
  onConfirm: () => void
  onCancel: () => void
  onClose?: () => void
  /** 'danger' paints the main button red (§8.4). */
  tone?: 'default' | 'danger'
  /** A request is running: every button is off and the dialog cannot be closed. */
  busy?: boolean
  /** With `busy`: ESC and a tap outside still work (the caller handles a late result). */
  closableWhileBusy?: boolean
  confirmDisabled?: boolean
  error?: ReactNode
  middle?: { label: ReactNode; onClick: () => void }
  focusConfirm?: boolean
  zIndex?: number
}

export default function ConfirmDialog({
  open, title, body, confirmLabel, cancelLabel, onConfirm, onCancel, onClose, tone = 'default',
  busy = false, closableWhileBusy = false, confirmDisabled = false, error, middle,
  focusConfirm = false, zIndex = 10001,
}: ConfirmDialogProps) {
  const bodyId = useId()
  const confirmRef = useRef<HTMLButtonElement>(null)

  // Runs after Modal has focused its panel (child effects run first).
  useEffect(() => {
    if (open && focusConfirm) confirmRef.current?.focus()
  }, [open, focusConfirm])

  const cancel = cancelLabel != null && (
    <button type="button" className={btn.secondary} onClick={onCancel} disabled={busy}>
      {cancelLabel}
    </button>
  )
  const confirm = (
    <button
      ref={confirmRef}
      type="button"
      className={tone === 'danger' ? btn.destructive : btn.cta}
      onClick={onConfirm}
      disabled={busy || confirmDisabled}
    >
      {confirmLabel}
    </button>
  )

  return (
    <Modal
      open={open}
      onClose={busy && !closableWhileBusy ? () => {} : (onClose ?? onCancel)}
      title={title}
      centered
      portal
      zIndex={zIndex}
      describedBy={bodyId}
    >
      <p id={bodyId} className={w.text}>{body}</p>
      {error && <p className={w.error} role="alert">{error}</p>}
      {middle ? (
        <div className={w.stack}>
          {confirm}
          <button type="button" className={btn.secondary} onClick={middle.onClick} disabled={busy}>
            {middle.label}
          </button>
          {cancel}
        </div>
      ) : (
        <div className={w.actions}>
          {cancel}
          {confirm}
        </div>
      )}
    </Modal>
  )
}
