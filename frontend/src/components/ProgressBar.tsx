import type { ReactNode } from 'react'
import s from './ProgressBar.module.css'

/** Labelled progress bar (DESIGN.md §8.13). `value` is 0-100. */
interface ProgressBarProps {
  label: ReactNode
  valueText: string
  value: number
  ariaLabel?: string
}

export default function ProgressBar({ label, valueText, value, ariaLabel }: ProgressBarProps) {
  const pct = Math.min(Math.max(value || 0, 0), 100)
  return (
    <div className={s.wrap}>
      <div className={s.row}>
        <span className={s.label}>{label}</span>
        <span className={s.value}>{valueText}</span>
      </div>
      <div
        className={s.track}
        role="progressbar"
        aria-label={ariaLabel ?? (typeof label === 'string' ? label : undefined)}
        aria-valuenow={Math.round(pct)}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuetext={valueText}
      >
        <div className={s.fill} style={{ width: `${pct}%` }} />
      </div>
    </div>
  )
}
