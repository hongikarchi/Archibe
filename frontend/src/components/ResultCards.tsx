import { useCallback, useEffect, useRef, useState } from 'react'
import type { CSSProperties, PointerEvent, ReactNode } from 'react'
import type { FinalReport, AxisScoresMap } from '../types/api.ts'
import { useReportRegenState } from '../hooks/useReportJobs.ts'
import { useCardSize } from '../hooks/useCardSize.ts'
import { useTranslation } from '../i18n/index.ts'
import { isAiName, localizeReport } from '../utils/reportText.ts'
import { isLegacyAxisScores } from '../utils/axisScores.ts'
import TasteSpectrum from './TasteSpectrum.tsx'
import PageLogoHeader from './PageLogoHeader.tsx'
import PageTopControls from './PageTopControls.tsx'
import PageBackButton from './PageBackButton.tsx'
import type { SettlePhase } from '../utils/settleWait.ts'
import ArchScene from './ArchScene.tsx'
import { describePersonaArch, readPersonaArch, sceneOf } from '../utils/personaArch.ts'
import { ArchNote, SkeletonLines } from './PersonaReportPage.tsx'
import rp from './PersonaReportPage.module.css'
import s from './ResultCards.module.css'
import btn from './Button.module.css'
import palette from './ArchScene.module.css'
import AiLabel from './AiLabel.tsx'
import PatternParagraph from './PatternParagraph.tsx'

/**
 * ResultCards — the 3-card swipeable result view of /result/:sessionId
 * (FULL-REPORT-UI-1 WP3, #445; look: DESIGN.md §8.16 "Result cards").
 *
 * Exports
 *   default  ResultCards      - the 3 cards (scene + taste / pattern / closing)
 *   named    ResultsStage     - page chrome (logo, top controls, centred card slot)
 *   named    ResultStateCard  - loading / failure / zero-likes card in the SAME box
 *
 * Card box = the Swipe card area: width/height from useCardSize() (the store
 * SwipeDeck/SwipePage use). The carousel cards are 32px narrower so the next
 * one peeks in; the state card takes the full width.
 */

const REDUCED_MOTION_QUERY = '(prefers-reduced-motion: reduce)'
const ACTIVE_THRESHOLD = 0.6      // card counts as "active" once 60 % visible
const SIDE_PAD = 16               // carousel left padding (= scroll-padding-left in the CSS)
const DRAG_START_PX = 6
const CARD_COUNT = 3
const TAG_STAGGER_S = 0.06        // §3.5a
const TAG_STAGGER_MAX_S = 0.66

function prefersReducedMotion() {
  return typeof window !== 'undefined' && !!window.matchMedia && window.matchMedia(REDUCED_MOTION_QUERY).matches
}

/* ── Page chrome ────────────────────────────────────────────────────────── */
export function ResultsStage({ onBack, children }: { onBack?: () => void; children?: ReactNode }) {
  const { width, height } = useCardSize()
  return (
    <div className={s.page}>
      <PageTopControls onTint leading={<PageBackButton inline onClick={onBack} />} />
      <PageLogoHeader padding="0 0 6px" marginBottom={8} />
      <div className={s.stage} style={{ '--cw': `${width}px`, '--ch': `max(${height}px, min(612px, 100dvh - 232px))` } as CSSProperties}>
        {children}
      </div>
    </div>
  )
}

/* ── State card ─────────────────────────────────────────────────────────── */
/**
 * kind 'loading'  - "리포트를 만드는 중이에요" skeleton; `settlePhase` swaps the top
 *                   block while the last swipes are still saving
 *      'fail'     - no report (title/body + one button: retry or start exploring)
 *      'empty'    - zero likes (persona fallback + hint + start exploring)
 * Neutral tone, no red (DESIGN.md §8.9).
 */
export function ResultStateCard({ kind, onAction, actionLabel, title, body, hint, settlePhase = 'idle', onKeepWaiting, onSaveNow }: {
  kind: 'loading' | 'fail' | 'empty'
  onAction?: () => void
  actionLabel?: string
  title?: string
  body?: string
  hint?: string
  settlePhase?: SettlePhase
  onKeepWaiting?: () => void
  onSaveNow?: () => void
}) {
  const { t } = useTranslation()
  if (kind === 'loading') {
    const done = settlePhase === 'done' || settlePhase === 'done_unsaved'
    const slow = settlePhase === 'slow' || settlePhase === 'choices'
    const titleKey = done
      ? (settlePhase === 'done_unsaved' ? 'results.settleDoneUnsaved' : 'results.settleDone')
      : (settlePhase === 'idle' ? 'persona.loadingMake' : 'results.settleComputing')
    return (
      <div className={`${s.stateBox}${done ? ` ${s.done}` : ''}`} role="status" aria-live="polite">
        <div className={s.stateInner}>
          <ArchNote
            title={t(titleKey)}
            body={settlePhase === 'idle' ? t('persona.makingBody') : undefined}
            hint={slow ? t('results.settleSlow') : undefined}
          />
          {settlePhase === 'choices' && (
            <div className={s.choices}>
              <p className={s.choiceNote}>{t('results.settleChoiceNote')}</p>
              <div className={s.choiceActs}>
                <button type="button" className={`${btn.secondary} ${s.choiceBtn}`} onClick={onKeepWaiting}>{t('results.settleKeepWaiting')}</button>
                <button type="button" className={`${btn.strong} ${s.choiceBtn}`} onClick={onSaveNow}>{t('results.settleSaveNow')}</button>
              </div>
            </div>
          )}
          <SkeletonLines />
        </div>
      </div>
    )
  }
  return (
    <div className={s.stateBox}>
      <div className={s.stateInner}>
        <ArchNote mood={kind === 'fail' ? 'flat' : 'open'} title={title} body={body} hint={hint} />
        <button type="button" className={`${btn.strong} ${rp.noteAction}`} onClick={onAction}>{actionLabel}</button>
      </div>
    </div>
  )
}

/* ── Cards ──────────────────────────────────────────────────────────────── */
/**
 * Props
 *   project   the project (finalReport, axisScores, personaArch)
 *   backendId project UUID (report regeneration state)
 *   ctaLabel  closing-card CTA text
 *   onCta     () => void
 */
export interface ResultCardsProject {
  finalReport?: FinalReport | null
  axisScores?: AxisScoresMap | null
  personaArch?: unknown
  [k: string]: unknown
}

export interface ResultCardsProps {
  project?: ResultCardsProject | null
  backendId?: string
  ctaLabel?: ReactNode
  onCta?: () => void
}

export default function ResultCards({ project, backendId, ctaLabel, onCta }: ResultCardsProps) {
  const { t, language } = useTranslation()
  const carRef = useRef<HTMLDivElement>(null)
  const dragRef = useRef<{ x0: number | null; sl0: number; moved: boolean }>({ x0: null, sl0: 0, moved: false })
  const [reduced] = useState(prefersReducedMotion)
  const [seen, setSeen] = useState<Set<number>>(() => new Set())
  const [active, setActive] = useState(0)

  const report = localizeReport(project?.finalReport || {}, language)
  const axisScores = project?.axisScores || null
  const legacy = isLegacyAxisScores(axisScores)
  const personaArch = project?.personaArch
  const archSentence = describePersonaArch(personaArch, language)
  // The closing card's sky runs behind its text, above the scene itself.
  const archParts = readPersonaArch(personaArch)
  const sky = archParts && sceneOf(archParts).sky

  // The new report failed and `project` still holds the older one.
  const reportRegen = useReportRegenState(backendId)

  // Per-card reveal + dots: a card becomes "seen" the first time it is ≥60 % visible.
  useEffect(() => {
    const car = carRef.current
    if (!car) return
    const cards: Element[] = [...car.querySelectorAll('article')]
    const all = () => new Set(cards.map((_, i) => i))
    if (typeof IntersectionObserver === 'undefined') {
      setSeen(all())   // no observer: reveal everything, active dot stays on 1
      return
    }
    // Reduced motion: reveal everything up front but keep observing for the active dot.
    if (reduced) setSeen(all())
    const io = new IntersectionObserver(entries => {
      entries.forEach(entry => {
        if (!entry.isIntersecting) return
        const i = cards.indexOf(entry.target)
        if (i < 0) return
        setActive(i)
        if (!reduced) setSeen(prev => (prev.has(i) ? prev : new Set(prev).add(i)))
      })
    }, { root: car, threshold: ACTIVE_THRESHOLD })
    cards.forEach(c => io.observe(c))
    return () => io.disconnect()
  }, [reduced])

  const goTo = useCallback((i: number) => {
    const car = carRef.current
    const card = car?.querySelectorAll('article')[i]
    if (!card) return
    car!.scrollTo({ left: (card as HTMLElement).offsetLeft - SIDE_PAD, behavior: reduced ? 'auto' : 'smooth' })
  }, [reduced])

  // Mouse drag (touch scrolls natively). Buttons / links keep their own clicks.
  function onPointerDown(e: PointerEvent<HTMLDivElement>) {
    if (e.pointerType !== 'mouse' || (e.target as Element).closest('button, a')) return
    dragRef.current = { x0: e.clientX, sl0: carRef.current!.scrollLeft, moved: false }
  }
  function onPointerMove(e: PointerEvent<HTMLDivElement>) {
    const d = dragRef.current
    const car = carRef.current
    if (d.x0 === null || !car) return
    const dx = e.clientX - d.x0!
    if (!d.moved && Math.abs(dx) > DRAG_START_PX) {
      d.moved = true
      car.style.scrollSnapType = 'none'
      car.style.cursor = 'grabbing'
      car.setPointerCapture(e.pointerId)
    }
    if (d.moved) car.scrollLeft = d.sl0 - dx
  }
  function endDrag() {
    const d = dragRef.current
    const car = carRef.current
    if (d.x0 === null || !car) return
    dragRef.current = { x0: null, sl0: 0, moved: false }
    if (!d.moved) return
    car.style.cursor = ''
    const cards = car.querySelectorAll('article')
    const step = cards[1].offsetLeft - cards[0].offsetLeft
    const i = Math.max(0, Math.min(CARD_COUNT - 1, Math.round(car.scrollLeft / step)))
    car.style.scrollSnapType = ''
    goTo(i)
  }

  const delay = (d: number) => ({ '--d': `${d}s` }) as CSSProperties
  const cardCls = (i: number, kind: string) => `${s.card} ${kind} ${seen.has(i) ? s.seen : ''}`

  const tags = [
    ...(report.dominant_programs || []),
    ...(report.dominant_styles || []),
    ...(report.dominant_materials || []),
  ]

  return (
    <>
      {reportRegen.failed && (
        <div className={s.oldLine} role="status">
          <span className={s.oldText}>{t('results.oldReportNotice')}</span>
        </div>
      )}
      <div className={s.viewport}>
        <div
          ref={carRef}
          className={s.car}
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={endDrag}
          onPointerCancel={endDrag}
        >
          {/* 1 — scene, persona, taste */}
          <article className={cardCls(0, s.cardFirst)}>
            <div className={s.topScene}>
              <ArchScene archShare={0.49} groundShare={0.23} arch={personaArch} />
            </div>
            <div className={s.firstBody}>
              <div className={s.rv} style={delay(0.1)}>
                <h1 className={s.name}>{report.persona_type}</h1>{isAiName(report) && <> <AiLabel short /></>}
              </div>
              {archSentence && <p className={`${s.rv} ${s.archLine}`} style={delay(0.2)}>{archSentence}</p>}
              {legacy && <p className={`${s.rv} ${s.legacy}`}>{t('persona.legacySpectrum')}</p>}
              <div className={s.rv} style={delay(0.3)}>
                <TasteSpectrum axisScores={axisScores || {}} animate={!reduced} play={seen.has(0)} />
              </div>
            </div>
          </article>

          {/* 2 — pattern */}
          <article className={cardCls(1, s.cardAccent)}>
            <div className={s.accentBody}>
              <h2 className={`${s.rv} ${s.title}`}>{t('persona.patternTitle')}</h2>
              <p className={`${s.rv} ${s.aiLine}`} style={delay(0.05)}><AiLabel /></p>
              <PatternParagraph className={`${s.rv} ${s.pattern}`} style={delay(0.1)} text={report.pattern_paragraph} />
              <div className={s.tags}>
                {tags.map((tag, i) => (
                  <span
                    key={`${i}-${tag}`}
                    className={`${s.rv} ${s.pop} ${rp.whiteChip}`}
                    style={delay(Math.min(0.15 + i * TAG_STAGGER_S, TAG_STAGGER_MAX_S))}
                  >
                    {tag}
                  </span>
                ))}
              </div>
              {report.description && (
                <p className={`${s.rv} ${s.desc}`} style={delay(0.45)}>{report.description}</p>
              )}
            </div>
            <div className={s.accentGround}>
              <ArchScene
                archShare={0.4}
                groundShare={0.33}
                arch={personaArch}
                style={{
                  '--scene-sky': 'transparent',
                  '--scene-ground': 'color-mix(in srgb, var(--accent-1-fill) 80%, #000)',
                  '--scene-shadow': 'color-mix(in srgb, var(--accent-1-fill) 64%, #000)',
                } as CSSProperties}
              />
            </div>
          </article>

          {/* 3 — closing */}
          <article
            className={`${cardCls(2, s.cardEnd)} ${palette.palette}`}
            style={sky ? { '--scene-sky': sky } as CSSProperties : undefined}
          >
            <div className={s.endText}>
              <h2 className={`${s.rv} ${s.title}`}>{t('results.doneTitle')}</h2>
              <p className={`${s.rv} ${s.doneName}`} style={delay(0.1)}>{report.persona_type}{isAiName(report) && <> <AiLabel short /></>}</p>
              <p className={`${s.rv} ${s.doneBody}`} style={delay(0.2)}>{t('results.doneBody')}</p>
            </div>
            <div className={s.endScene}>
              <ArchScene archShare={0.6} floorMin={96} arch={personaArch} mood="happy">
                <div className={`${s.rv} ${s.endAction}`} style={delay(0.3)}>
                  <button type="button" className={`${btn.strong} ${s.sceneBtn}`} onClick={onCta}>
                    {ctaLabel}
                  </button>
                </div>
              </ArchScene>
            </div>
          </article>
        </div>
      </div>

      <div className={s.dots} role="group" aria-label={t('results.cardsAria')}>
        {[0, 1, 2].map(i => (
          <button
            key={i}
            type="button"
            className={`${s.dot} ${i === active ? s.dotActive : ''}`}
            aria-label={t('results.cardDotAria', { n: i + 1 })}
            aria-current={i === active ? 'true' : undefined}
            onClick={() => goTo(i)}
          />
        ))}
      </div>
    </>
  )
}
