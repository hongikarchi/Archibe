import { useEffect, useRef, useState } from 'react'
import { useTranslation } from '../i18n/index.ts'
import s from './TasteSpectrum.module.css'

/* ── Constants ──────────────────────────────────────────────────────────── */
// Form is intentionally excluded — no reliable per-building score exists yet
// (embeddings carry weak geometric-form signal). See docs/algorithm.md.
const SPECTRUM_AXES = ['materiality', 'scale', 'energy', 'tradition']
const TRAVEL_MS = 900       // DESIGN.md §3.5a — dot travel from the centre to its value
const ROW_STAGGER_MS = 140  // per-row stagger

const easeOutCubic = (p: number) => 1 - Math.pow(1 - p, 3)

/** One axis value in [-1, 1], or null when there is no evidence. Accepts the
 *  legacy plain number and the current { score, ... } shape. */
function scoreOf(raw: any): number | null { // TODO(ts): number | { score, dots, n, iqr, confidence } | null
  if (typeof raw === 'number') return raw
  return typeof raw?.score === 'number' ? raw.score : null
}

/**
 * TasteSpectrum — one row per taste axis: the two pole labels over a track with a
 * dot. The label of the side the value leans to is bold.
 * Props:
 *   axisScores  object  - { materiality, scale, energy, tradition }, see scoreOf.
 *   animate     bool    - dots start at the centre and travel to their value once
 *                          `play` becomes true (DESIGN.md §3.5a rule 4). False =
 *                          final values at once (reduced motion, static use).
 *   play        bool    - start signal for the travel (default true).
 */
interface TasteSpectrumProps {
  axisScores?: Record<string, any> | null // TODO(ts): see scoreOf
  animate?: boolean
  play?: boolean
}

export default function TasteSpectrum({ axisScores, animate = false, play = true }: TasteSpectrumProps) {
  const { t } = useTranslation()
  const [elapsed, setElapsed] = useState(0)
  const startedRef = useRef(false)

  // Dot travel — one rAF loop, runs once when `play` flips true.
  useEffect(() => {
    if (!animate || !play || startedRef.current) return
    startedRef.current = true
    let raf = 0
    const t0 = performance.now()
    const step = (now: number) => {
      const e = now - t0
      if (e < TRAVEL_MS + ROW_STAGGER_MS * (SPECTRUM_AXES.length - 1)) {
        setElapsed(e)
        raf = requestAnimationFrame(step)
      } else setElapsed(Infinity)
    }
    raf = requestAnimationFrame(step)
    return () => cancelAnimationFrame(raf)
  }, [animate, play])

  let order = 0 // only axes with evidence move, so only they take a stagger step
  return (
    <div className={s.spectrum}>
      {SPECTRUM_AXES.map(key => {
        const score = scoreOf(axisScores?.[key])
        const left = t(`persona.spectrum.${key}.left`)
        const right = t(`persona.spectrum.${key}.right`)
        const none = score === null
        const pct = none ? 50 : ((score + 1) / 2) * 100
        let shown = pct
        if (!none && animate) {
          const p = Math.min(1, Math.max(0, (elapsed - order * ROW_STAGGER_MS) / TRAVEL_MS))
          shown = 50 + (pct - 50) * easeOutCubic(p)
          order += 1
        }
        const lean = !score ? '' : `${score < 0 ? left : right} `
        const value = none ? t('persona.noEvidence') : `${lean}${Math.round(Math.max(pct, 100 - pct))}%`
        return (
          <div key={key} role="img" aria-label={`${t(`persona.axis.${key}`)}: ${left} – ${right}, ${value}`}>
            <div className={s.poles}>
              <span className={!none && score < 0 ? s.lean : ''}>{left}</span>
              <span className={!none && score > 0 ? s.lean : ''}>{right}</span>
            </div>
            <div className={none ? `${s.track} ${s.empty}` : s.track}>
              {!none && <span className={s.dot} style={{ left: `${shown}%` }} />}
            </div>
            {none && <p className={s.note}>{value}</p>}
          </div>
        )
      })}
    </div>
  )
}
