import Arch from '../../components/Arch.tsx'
import ps from '../TasteStartPage.module.css'
import { CARD_W, CARD_MAX_H } from './shared.ts'

/* The arch with a short line, its feet tucked behind the card below. */
export function ArchSays({ text, arch = true, lean = 0 }) {
  return (
    <div className={ps.says} style={{ width: `calc(${CARD_W} + 28px)` }}>
      {arch && (
        <span className={ps.saysArch} style={{ transform: `rotate(${lean / 7}deg)` }}>
          <Arch size={54} onDark />
        </span>
      )}
      <span className={ps.bubble}>{text}</span>
    </div>
  )
}

export function LoadingBlock({ label, arch = true }) {
  return (
    <div role="status" aria-label={label}>
      <ArchSays text={label} arch={arch} />
      <div className={ps.skelBlock} style={{ position: 'relative', width: CARD_W, margin: '0 auto', aspectRatio: '280 / 380', maxHeight: CARD_MAX_H, borderRadius: 'var(--radius-md)' }} />
    </div>
  )
}

export function UserBubble({ text }) {
  return (
    <div style={{ alignSelf: 'flex-end', maxWidth: '85%' }}>
      <div className={ps.userBubble}>{text}</div>
    </div>
  )
}
