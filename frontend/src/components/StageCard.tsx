import { useEffect, useRef } from 'react'
import type { ReactNode } from 'react'
import Arch from './Arch.tsx'
import { useCardSize } from '../hooks/useCardSize.ts'
import { useCardLean, type CardLeanStore } from '../hooks/useCardLean.ts'
import s from './StageCard.module.css'

/*
 * StageCard — the message card that takes a photo card's place in a deck
 * (DESIGN.md §8.15). `actions` holds up to two buttons: the last one is drawn
 * white, the one before it translucent white. `children` sit between the text and the arch.
 */
interface StageCardProps {
  title: string
  body: ReactNode
  mood?: 'open' | 'happy' | 'flat' | 'sad'
  actions?: ReactNode
  leanStore?: CardLeanStore | null // side being dragged toward
  rock?: boolean // nudges now and then to invite a swipe
  above?: ReactNode // decoration that starts at the arch's crown; takes no room
  children?: ReactNode
}

const DRAG_STARTS = ['mousedown', 'touchstart', 'touchmove', 'touchend']
const stop = (e: Event) => e.stopPropagation()

export default function StageCard({ title, body, mood = 'open', actions, leanStore, rock = false, above, children }: StageCardProps) {
  const { width, height } = useCardSize()
  const lean = useCardLean(leanStore)
  const actionsRef = useRef<HTMLDivElement>(null)

  // A press on a button must not drag the card. The swipe lib listens natively
  // on an ancestor, so React's stopPropagation would run too late.
  useEffect(() => {
    const el = actionsRef.current
    if (!el) return
    DRAG_STARTS.forEach(type => el.addEventListener(type, stop, { passive: true }))
    return () => DRAG_STARTS.forEach(type => el.removeEventListener(type, stop))
  }, [])

  return (
    <div
      className={rock ? `${s.card} ${s.rock}` : s.card}
      data-stage-card=""
      data-lean={lean || undefined}
      style={{ width, height }}
    >
      <h2 className={s.title}>{title}</h2>
      <p className={s.body}>{body}</p>
      <div className={s.stage}>
        {children}
        <div className={s.room}>
          <div className={above ? `${s.stand} ${s.withAbove}` : s.stand}>
            <span className={s.ground} />
            <span className={s.shadow} />
            {above && <div className={s.above} aria-hidden="true">{above}</div>}
            <Arch size="100%" mood={mood} white className={s.arch} />
          </div>
        </div>
      </div>
      <div ref={actionsRef} className={s.actions}>{actions}</div>
    </div>
  )
}
