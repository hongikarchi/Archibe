import { useEffect, useId, useRef } from 'react'
import type { CSSProperties, MouseEvent, ReactNode } from 'react'
import { createPortal } from 'react-dom'
import FloatingIconButton from './FloatingIconButton.tsx'
import styles from './Modal.module.css'

/**
 * Modal — the shell of both kinds of window (DESIGN.md §8.10).
 *
 * Sheet (default): for choosing, typing or looking at something. Bottom sheet
 * on mobile (<=768px), centered box on desktop (max 480px), Jua display title,
 * 44px close button. Closes on ESC, backdrop tap or the close button.
 *
 * `centered`: the dialog look (centered at every width, max 360px, smaller
 * title, no close button or handle, role="alertdialog"). Use it only through
 * `ConfirmDialog`: its buttons are what answer it.
 *
 * `zIndex` is a prop because callers stack at different layers (VerifyGateModal
 * sits above SaveBoardModal).
 *
 *  - `closeOnBackdrop` false: a tap outside does nothing (unsaved work).
 *  - `closeOnEscape` false: a caller that stays open under another Modal, which
 *    owns Escape.
 *  - `ariaLabel`  accessible name when no `title` is rendered.
 *  - `describedBy` id of the text that describes a dialog.
 *  - `fill`       fixed-height flex column; the caller scrolls inside the body.
 *  - `panelStyle` extra style on the panel (`--modal-max-h`, `--modal-kb-inset`).
 *  - `portal`     render into `document.body`, so a page's stacking context
 *    cannot trap the window under the fixed TabBar. React events still bubble
 *    to React ancestors.
 *
 * Focuses the panel on open and gives focus back to the opener on close (#394).
 */
interface ModalProps {
  open?: boolean
  onClose: () => void
  title?: ReactNode
  children?: ReactNode
  footer?: ReactNode
  zIndex?: number
  closeLabel?: string
  width?: number
  className?: string
  centered?: boolean
  closeOnEscape?: boolean
  ariaLabel?: string
  fill?: boolean
  panelStyle?: CSSProperties
  portal?: boolean
  closeOnBackdrop?: boolean
  describedBy?: string
}

export default function Modal({
  open,
  onClose,
  title,
  children,
  footer,
  zIndex = 300,
  closeLabel = 'Close',
  width,
  className = '',
  centered = false,
  closeOnEscape = true,
  ariaLabel,
  fill = false,
  panelStyle,
  portal = false,
  closeOnBackdrop = true,
  describedBy,
}: ModalProps) {
  const titleId = useId()
  const panelRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open || !closeOnEscape) return
    function onKey(e: KeyboardEvent) {
      if (e.key === 'Escape') onClose()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [open, onClose, closeOnEscape])

  // Focus: into the panel on open; back to the opener (the element that was
  // focused before open) on close/unmount, if it is still in the document and
  // focus has not been moved somewhere meaningful in the meantime.
  useEffect(() => {
    if (!open) return undefined
    const panel = panelRef.current
    const active = document.activeElement as HTMLElement | null
    const opener = active && active !== document.body && !panel?.contains(active) ? active : null
    panel?.focus()
    return () => {
      if (!opener || !opener.isConnected) return
      const now = document.activeElement
      if (!now || now === document.body || panel?.contains(now)) opener.focus({ preventScroll: true })
    }
  }, [open])

  if (!open) return null

  function handleBackdropClick(e: MouseEvent<HTMLDivElement>) {
    if (closeOnBackdrop && e.target === e.currentTarget) onClose()
  }

  const node = (
    <div
      className={`${styles.backdrop} ${centered ? styles.centered : ''}`}
      style={{ zIndex }}
      onClick={handleBackdropClick}
    >
      <div
        ref={panelRef}
        role={centered ? 'alertdialog' : 'dialog'}
        aria-modal="true"
        aria-labelledby={title ? titleId : undefined}
        aria-label={title ? undefined : ariaLabel}
        aria-describedby={describedBy}
        tabIndex={-1}
        className={`${styles.panel} ${centered ? styles.centered : ''} ${fill ? styles.fill : ''} ${className}`}
        style={{ '--modal-max-width': `${width ?? (centered ? 360 : 480)}px`, ...panelStyle } as CSSProperties}
      >
        {!centered && (
          <>
            <div className={styles.handle} aria-hidden="true" />

            <FloatingIconButton
              onClick={onClose}
              ariaLabel={closeLabel}
              className={styles.close}
              style={{ position: 'absolute', top: 12, right: 12 }}
            >
              <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <line x1="18" y1="6" x2="6" y2="18" />
                <line x1="6" y1="6" x2="18" y2="18" />
              </svg>
            </FloatingIconButton>
          </>
        )}

        {title && <h2 id={titleId} className={styles.title}>{title}</h2>}

        <div className={styles.body}>{children}</div>

        {footer && <div className={styles.footer}>{footer}</div>}
      </div>
    </div>
  )

  return portal && typeof document !== 'undefined' ? createPortal(node, document.body) : node
}
