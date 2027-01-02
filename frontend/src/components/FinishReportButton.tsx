import { useEffect, useRef, useState } from 'react'
import type { MouseEvent } from 'react'
import { useTranslation } from '../i18n/index.ts'
import Arch from './Arch.tsx'
import s from './FinishReportButton.module.css'

const OPENING_MS = 800 // most of the opening motion in the CSS module

/*
 * FinishReportButton — the "view report" pill just above the TabBar
 * (FULL-REPORT-UI-1 WP4; width and margins follow `--tabbar-max-width`,
 * DESIGN §11 E9). It shrinks by itself to a small arch at the right; a click on
 * the arch opens it again, a click on the open pill calls `onClick`.
 * Gating (disabled / loading) is decided by the caller.
 */
interface FinishReportButtonProps {
  onClick?: () => void
  disabled?: boolean
  loading?: boolean
  label?: string | null
  loadingLabel?: string | null
  reopen?: boolean // opens once more when it turns true
  pinned?: boolean // never collapses
}

export default function FinishReportButton({ onClick, disabled, loading, label, loadingLabel, reopen = false, pinned = false }: FinishReportButtonProps) {
  const { t } = useTranslation()
  const [collapsed, setCollapsed] = useState(false)
  const [reopened, setReopened] = useState(false)
  const [focused, setFocused] = useState(false) // keyboard focus only
  const [prevReopen, setPrevReopen] = useState(reopen)
  const pressedOpenAt = useRef(-Infinity)
  const held = loading || pinned || focused

  function open() {
    setCollapsed(false)
    setReopened(true)
  }

  function press(e: MouseEvent) {
    if (collapsed) {
      pressedOpenAt.current = e.timeStamp
      open()
    } else if (e.timeStamp - pressedOpenAt.current > OPENING_MS) {
      // A double tap on the arch must not run the action while the pill opens.
      onClick?.()
    }
  }

  // State adjusted during render, so a collapsed frame is never painted.
  if (reopen !== prevReopen) {
    setPrevReopen(reopen)
    if (reopen && collapsed) open()
  }
  if (held && collapsed) open()

  useEffect(() => {
    if (held || collapsed) return
    const id = setTimeout(() => setCollapsed(true), reopened ? 2000 + OPENING_MS : 2000)
    return () => clearTimeout(id)
  }, [held, collapsed, reopened, prevReopen])

  return (
    <div className={s.wrap} data-finish-pill="">
      <button
        type="button"
        className={s.btn}
        data-collapsed={collapsed || undefined}
        aria-expanded={collapsed ? false : undefined}
        onClick={press}
        // A press focuses the button too; only keyboard focus may open it.
        onFocus={e => { if (e.currentTarget.matches(':focus-visible')) setFocused(true) }}
        onBlur={() => setFocused(false)}
        disabled={disabled}
      >
        <Arch size={46} onDark still className={s.arch} />
        <span className={s.pill}>
          <span className={s.label}>
            {loading && (
              // animation inline: `spin` is a global keyframe (index.css); CSS modules would hash it.
              <span className={s.spinner} style={{ animation: 'spin 0.8s linear infinite' }} />
            )}
            {loading ? loadingLabel ?? t('swipe.finishPreparing') : label ?? t('swipe.finishCta')}
          </span>
        </span>
      </button>
    </div>
  )
}
