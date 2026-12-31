import { useId } from 'react'
import type { CSSProperties } from 'react'
import s from './Arch.module.css'

/*
 * Arch — the one place that draws the character (DESIGN.md §8.12, colors §1.5).
 * Everyone gets the same picture for now; it will be swapped later, so callers
 * never pass colors or materials.
 */
interface ArchProps {
  size: number | string // width: px, or a CSS length such as '100%'
  mood?: 'open' | 'happy' | 'flat'
  onDark?: boolean // grey body, dark themes only
  still?: boolean
  title?: string // only when the arch is the sole content
  className?: string
  style?: CSSProperties
}

export default function Arch({ size, mood = 'open', onDark = false, still = false, title, className, style }: ArchProps) {
  const titleId = useId()
  return (
    <svg
      viewBox="4 3.9 16 16.2"
      width={typeof size === 'number' ? size : undefined}
      height={typeof size === 'number' ? size * 16.2 / 16 : undefined}
      overflow="visible"
      focusable="false"
      role={title ? 'img' : undefined}
      aria-labelledby={title ? titleId : undefined}
      aria-hidden={title ? undefined : true}
      className={[s.arch, onDark ? s.onDark : '', still ? s.still : '', className].filter(Boolean).join(' ')}
      style={typeof size === 'number' ? style : { width: size, height: 'auto', ...style }}
    >
      {title && <title id={titleId}>{title}</title>}
      <g className={s.walker}>
        <path className={s.body} d="M4.5 19.5V12a7.5 7.5 0 0 1 15 0v7.5h-3.75v-3h-7.5v3z" strokeWidth=".9" strokeLinejoin="round" />
        <path className={s.window} d="M8.25 13.5h7.5V12a3.75 3.75 0 0 0-7.5 0z" strokeWidth=".7" strokeLinejoin="round" />
        {mood === 'open' && (
          <g className={s.eyesOpen}>
            <rect x="10.05" y="10.35" width="1.15" height="1.95" rx=".575" />
            <rect x="12.8" y="10.35" width="1.15" height="1.95" rx=".575" />
          </g>
        )}
        {mood === 'happy' && (
          <path className={s.eyesLine} d="M9.8 11.8q.85 -1.35 1.7 0M12.5 11.8q.85 -1.35 1.7 0" strokeWidth=".6" strokeLinecap="round" />
        )}
        {mood === 'flat' && (
          <path className={s.eyesLine} d="M9.9 11.5h1.5M12.6 11.5h1.5" strokeWidth=".6" strokeLinecap="round" />
        )}
      </g>
    </svg>
  )
}
