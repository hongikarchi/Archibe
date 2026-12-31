import { useEffect, useRef, useState } from 'react'
import type { KeyboardEvent, MouseEvent, PointerEvent, ReactNode } from 'react'
import { useTranslation } from '../i18n/index.ts'
import { dragAxis, flipDirection, type DragAxis } from '../utils/flipGesture.ts'
import s from './FlipPhoto.module.css'

/*
 * The profile photo circle that turns to the personality pentagon
 * (DESIGN.md §8.14): sideways swipe or mouse drag, the two dots, arrow keys.
 * A drag never counts as a tap, so it cannot open the file picker or the sheet;
 * a vertical drag is left to the page scroll (touch-action: pan-y).
 */
interface FlipPhotoProps {
  /** Photo side. */
  front: ReactNode
  /** Pentagon side (the drawing only; the tap target is added here). */
  back: ReactNode
  /** Text under the dots on the pentagon side. */
  backHint: string
  onOpen: () => void
}

export default function FlipPhoto({ front, back, backHint, onOpen }: FlipPhotoProps) {
  const { t } = useTranslation()
  const [turns, setTurns] = useState(0)
  const flipped = turns % 2 !== 0
  const stageRef = useRef<HTMLDivElement>(null)
  const drag = useRef<{ id: number; x: number; y: number; axis: DragAxis } | null>(null)
  // Set by a drag, read by the click it may still produce.
  const dragged = useRef(false)

  // Claims a sideways touch. Otherwise the browser takes a quick flick for a fling
  // and swallows the next tap. Native: React's touchmove listener is passive.
  useEffect(() => {
    const el = stageRef.current
    if (!el) return
    const claim = (e: TouchEvent) => {
      if (drag.current?.axis === 'horizontal' && e.cancelable) e.preventDefault()
    }
    el.addEventListener('touchmove', claim, { passive: false })
    return () => el.removeEventListener('touchmove', claim)
  }, [])

  const show = (pentagon: boolean, direction: 1 | -1 = pentagon ? 1 : -1) => {
    if (pentagon !== flipped) setTurns(n => n + direction)
  }

  function onPointerDown(e: PointerEvent<HTMLDivElement>) {
    dragged.current = false
    if (!e.isPrimary || e.button !== 0) return
    drag.current = { id: e.pointerId, x: e.clientX, y: e.clientY, axis: null }
  }

  function onPointerMove(e: PointerEvent<HTMLDivElement>) {
    const d = drag.current
    if (!d || d.id !== e.pointerId || d.axis) return
    if (e.buttons === 0) { drag.current = null; return }
    d.axis = dragAxis(e.clientX - d.x, e.clientY - d.y)
    if (!d.axis) return
    dragged.current = true
    // Capture only now: capturing on press would steal the tap from the input.
    if (d.axis === 'horizontal') e.currentTarget.setPointerCapture(e.pointerId)
  }

  function onPointerUp(e: PointerEvent<HTMLDivElement>) {
    const d = drag.current
    drag.current = null
    if (!d || d.id !== e.pointerId) return
    const direction = flipDirection(d.axis, e.clientX - d.x)
    if (direction) setTurns(n => n + direction)
  }

  function onClickCapture(e: MouseEvent) {
    // detail 0 = keyboard activation, never the tail of a drag.
    if (!dragged.current || e.detail === 0) return
    dragged.current = false
    e.preventDefault()
    e.stopPropagation()
  }

  function onKeyDown(e: KeyboardEvent<HTMLDivElement>) {
    if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') {
      e.preventDefault()
      // Move focus to the circle: the side holding it is about to be hidden.
      stageRef.current?.focus()
      show(e.key === 'ArrowRight')
      return
    }
    if (e.target !== e.currentTarget || (e.key !== 'Enter' && e.key !== ' ')) return
    e.preventDefault()
    if (flipped) onOpen()
    else stageRef.current?.querySelector<HTMLInputElement>('input[type="file"]')?.click()
  }

  return (
    <div className={s.wrap}>
      <div
        ref={stageRef}
        className={s.stage}
        role="group"
        aria-label={t('profilePersonality.circleLabel')}
        tabIndex={0}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={() => { drag.current = null }}
        onClickCapture={onClickCapture}
        onKeyDown={onKeyDown}
        onDragStart={e => e.preventDefault()}
      >
        <div className={s.turner} style={{ transform: `rotateY(${turns * 180}deg)` }}>
          <div className={`${s.face} ${flipped ? s.away : ''}`}>{front}</div>
          <div className={`${s.face} ${s.back} ${flipped ? '' : s.away}`}>
            <button type="button" className={s.open} onClick={onOpen} aria-label={t('profilePersonality.openDetail')}>
              {back}
            </button>
          </div>
        </div>
      </div>
      <div className={s.dots}>
        {[false, true].map(pentagon => (
          <button
            key={String(pentagon)}
            type="button"
            className={s.dot}
            aria-label={t(pentagon ? 'profilePersonality.showShape' : 'profilePersonality.showPhoto')}
            aria-pressed={flipped === pentagon}
            onClick={() => show(pentagon)}
          >
            <span />
          </button>
        ))}
      </div>
      <p className={s.hint} aria-live="polite">
        {flipped ? backHint : t('profilePersonality.photoHint')}
      </p>
    </div>
  )
}
