import type { ReactNode } from 'react'
import Modal from './Modal.tsx'
import Arch from './Arch.tsx'
import s from './ReportSheet.module.css'

/*
 * ReportSheet — the one shell of the wrong-word and wrong-card report sheets
 * (DESIGN.md §8.16): Modal (bottom sheet / dialog) with a white arch peeking
 * over its top edge.
 */
interface ReportSheetProps {
  title: ReactNode
  sub?: ReactNode
  closeLabel: string
  onClose: () => void
  children: ReactNode
}

export default function ReportSheet({ title, sub, closeLabel, onClose, children }: ReportSheetProps) {
  return (
    <Modal open onClose={onClose} title={title} closeLabel={closeLabel} zIndex={400} portal className={s.sheet}>
      {/* Placed against the panel, so the scrolling body does not clip it. */}
      <Arch size={80} white onDark className={s.peek} />
      {sub && <p className={s.sub}>{sub}</p>}
      {children}
    </Modal>
  )
}
