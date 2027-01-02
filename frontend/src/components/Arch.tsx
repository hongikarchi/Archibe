import { useId } from 'react'
import type { CSSProperties } from 'react'
import s from './Arch.module.css'
import { ArchBag, ArchBodyPattern, ArchHeadPart, ArchSidePart } from './archParts.tsx'
import { archColorsOf } from '../utils/personaArch.ts'
import type { PersonaArch } from '../utils/personaArch.ts'
import type { SpecialArch } from '../utils/specialArch.ts'

/*
 * Arch — the one place that draws the character (DESIGN.md §8.12, colors §1.5).
 * Without `parts` it is the basic arch. With the parts of a persona arch (validated by
 * readPersonaArch) the body, head part and side object come from archParts.tsx. With
 * `special` (specialArchOf) it is a person's own arch: type colors, eyes, head and a bag.
 * Callers never pass colors.
 */
interface ArchProps {
  size: number | string // width: px, or a CSS length such as '100%'
  mood?: 'open' | 'happy' | 'flat' | 'sad' // sad also slumps
  onDark?: boolean // grey body, dark themes only
  white?: boolean // white body: on an accent card, or peeking over a sheet
  parts?: PersonaArch | null
  special?: SpecialArch | null // not together with parts
  still?: boolean
  title?: string // only when the arch is the sole content
  className?: string
  style?: CSSProperties
}

export default function Arch({ size, mood = 'open', onDark = false, white = false, parts = null, special = null, still = false, title, className, style }: ArchProps) {
  const titleId = useId()
  const clipId = `arch-${useId().replace(/:/g, '')}`
  // The body of a persona arch other than 'basic': patterned, without an outline.
  const patterned = parts && parts.body !== 'basic' ? parts : null
  // A typed special arch is drawn like it: flat color, no outline.
  const colors = patterned ? archColorsOf(patterned) : special?.head ? special.colors : null
  const headOwner = special ?? parts
  const eyes = special?.eyes ?? 'open'
  const paint = colors ? { '--arch-window': colors.win, '--arch-eyes': colors.eye } : null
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
      className={[s.arch, white && !colors ? s.white : '', onDark && !colors ? s.onDark : '', still ? s.still : '', className].filter(Boolean).join(' ')}
      style={{ ...(typeof size !== 'number' && { width: size, height: 'auto' }), ...paint, ...style } as CSSProperties}
    >
      {title && <title id={titleId}>{title}</title>}
      <g className={mood === 'sad' ? s.slump : s.walker}>
        {headOwner && <ArchHeadPart parts={headOwner} behind />}
        {colors ? (
          <>
            <clipPath id={clipId}><path d="M4.05 19.95V12a7.95 7.95 0 0 1 15.9 0v7.95h-4.65v-3h-6.6v3z" /></clipPath>
            <g clipPath={`url(#${clipId})`}>
              <rect x="3" y="3" width="18" height="18" fill={colors.base} />
              {patterned && <ArchBodyPattern body={patterned.body} color={patterned.color} />}
            </g>
          </>
        ) : (
          <path className={s.body} d="M4.5 19.5V12a7.5 7.5 0 0 1 15 0v7.5h-3.75v-3h-7.5v3z" strokeWidth=".9" strokeLinejoin="round" />
        )}
        {headOwner && <ArchHeadPart parts={headOwner} behind={false} />}
        <path className={s.window} d="M8.25 13.5h7.5V12a3.75 3.75 0 0 0-7.5 0z" strokeWidth=".7" strokeLinejoin="round" />
        {mood === 'open' && eyes === 'open' && (
          <g className={s.eyesOpen}>
            <rect x="10.05" y="10.35" width="1.15" height="1.95" rx=".575" />
            <rect x="12.8" y="10.35" width="1.15" height="1.95" rx=".575" />
          </g>
        )}
        {mood === 'open' && eyes === 'big' && (
          <g className={s.eyesOpen}>
            <rect x="9.5" y="9.8" width="1.75" height="2.6" rx=".875" />
            <rect x="12.75" y="9.8" width="1.75" height="2.6" rx=".875" />
          </g>
        )}
        {mood === 'open' && eyes === 'sure' && (
          <g className={s.eyesOpen}>
            <path className={s.eyesSure} d="M9.8 10.55h1.45V11.75a.725.725 0 0 1-1.45 0zM12.75 10.55h1.45V11.75a.725.725 0 0 1-1.45 0z" strokeWidth=".35" strokeLinejoin="round" />
          </g>
        )}
        {mood === 'open' && (eyes === 'smile' || eyes === 'calm') && (
          <path
            className={s.eyesLine}
            d={eyes === 'smile' ? 'M9.75 11.7q.9-1.45 1.8 0M12.45 11.7q.9-1.45 1.8 0' : 'M9.75 11q.9 1.3 1.8 0M12.45 11q.9 1.3 1.8 0'}
            strokeWidth=".7"
            strokeLinecap="round"
          />
        )}
        {mood === 'happy' && (
          <path className={s.eyesLine} d="M9.8 11.8q.85 -1.35 1.7 0M12.5 11.8q.85 -1.35 1.7 0" strokeWidth=".6" strokeLinecap="round" />
        )}
        {mood === 'flat' && (
          <path className={s.eyesLine} d="M9.9 11.5h1.5M12.6 11.5h1.5" strokeWidth=".6" strokeLinecap="round" />
        )}
        {mood === 'sad' && (
          <path className={`${s.eyesLine} ${s.eyesSad}`} d="M9.7 11.75 11.2 11.05M12.8 11.05 14.3 11.75" strokeWidth=".62" strokeLinecap="round" />
        )}
        {special && <ArchBag colors={special.colors} />}
      </g>
      {/* Outside the walker: the thing stays put while the arch walks. */}
      {parts?.side && <ArchSidePart side={parts.side} />}
    </svg>
  )
}
