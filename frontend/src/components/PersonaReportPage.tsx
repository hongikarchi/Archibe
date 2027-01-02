import { useCallback, useEffect, useRef, useState } from 'react'
import type { CSSProperties, ReactNode, RefObject } from 'react'
import type { ReportArchitect, ReportBuildingCard, ReportMeta, FinalReport, AxisScoresMap } from '../types/api.ts'
import { useTranslation } from '../i18n/index.ts'
import { isAiName, localizeReport } from '../utils/reportText.ts'
import { isLegacyAxisScores } from '../utils/axisScores.ts'
import TasteSpectrum from './TasteSpectrum.tsx'
import Arch from './Arch.tsx'
import Toast from './Toast.tsx'
import PageLogoHeader from './PageLogoHeader.tsx'
import PageTopControls from './PageTopControls.tsx'
import PageBackButton from './PageBackButton.tsx'
import s from './PersonaReportPage.module.css'
import btn from './Button.module.css'
import palette from './ArchScene.module.css'
import AiLabel from './AiLabel.tsx'
import PatternParagraph from './PatternParagraph.tsx'
import ArchScene from './ArchScene.tsx'
import { describePersonaArch } from '../utils/personaArch.ts'
import { saveArchImage } from '../utils/saveArchImage.ts'

/**
 * PersonaReportPage — the ONE shared persona report page (FULL-REPORT-UI-1, #445).
 *
 * Used by /board/:boardId (BoardReportPage, owner + read-only viewer), which is also
 * the post-save landing. Look, copy and behaviour follow the approved mock
 * (DESIGN.md §8.16, approved arch mockups).
 *
 * Exports
 *   default  PersonaReportPage  — page shell (logo header, top controls, scroll
 *            column) + the state screens (loading skeleton, generation failure,
 *            no report, board unavailable) + the report body when state='ready'.
 *   named    PersonaReportBody  — the report sections only (no page chrome).
 */

/* ── Constants ──────────────────────────────────────────────────────────── */
const REVEAL_THRESHOLD = 0.15          // DESIGN.md §3.5a rule 1
const TAG_STAGGER_S = 0.06             // E8
const TOAST_MS = 2000
const TAG_STAGGER_MAX_S = 0.66         // §3.5a rule 3: total stagger ≤ 700 ms
const REDUCED_MOTION_QUERY = '(prefers-reduced-motion: reduce)'

function prefersReducedMotion() {
  return typeof window !== 'undefined' && !!window.matchMedia && window.matchMedia(REDUCED_MOTION_QUERY).matches
}

function cardId(card?: ReportBuildingCard | null) {
  return card?.image_id || card?.canonical_bld_id || card?.building_id || ''
}

/* ── Reveal on scroll (DESIGN.md §3.5a) ─────────────────────────────────── */
/**
 * One IntersectionObserver per page. Every `[data-rv]` element inside the
 * container is revealed once (class `in`) when ≥15 % of it is visible, then
 * unobserved. Reduced motion / no IntersectionObserver → revealed immediately.
 * `onReveal(node)` fires for each revealed node (used to start the spectrum).
 * Re-scans after every render so late-mounting blocks (recommendations that
 * arrive after the fetch) are picked up.
 */
function useReveal(containerRef: RefObject<HTMLElement | null>, onReveal?: (node: Element) => void) {
  const ioRef = useRef<IntersectionObserver | null>(null)
  const onRevealRef = useRef(onReveal)
  useEffect(() => { onRevealRef.current = onReveal })

  // Tear the observer down on unmount (and for StrictMode's mount→cleanup→mount).
  useEffect(() => () => {
    ioRef.current?.disconnect()
    ioRef.current = null
  }, [])

  useEffect(() => {
    const root = containerRef.current
    if (!root) return
    const nodes = [...root.querySelectorAll<HTMLElement>('[data-rv]')].filter(n => !n.classList.contains(s.in))
    if (nodes.length === 0) return
    const reveal = (node: Element) => {
      node.classList.add(s.in)
      onRevealRef.current?.(node)
    }
    if (prefersReducedMotion() || typeof IntersectionObserver === 'undefined') {
      nodes.forEach(reveal)
      return
    }
    if (!ioRef.current) {
      ioRef.current = new IntersectionObserver(entries => {
        entries.forEach(entry => {
          if (!entry.isIntersecting) return
          reveal(entry.target)
          ioRef.current?.unobserve(entry.target)
        })
      }, { threshold: REVEAL_THRESHOLD })
    }
    nodes.forEach(n => ioRef.current!.observe(n))   // observing twice is a no-op
  })
}

/* ── Small pieces ───────────────────────────────────────────────────────── */
/** "건물 17개, 좋아요 0개" with an optional control on the right. A like count
 *  above 0 is left out: the BoardLikers row under the buttons says it. */
export function MetaLine({ buildingCount, reactionCount, lead, children }: { buildingCount: number; reactionCount?: number; lead?: string; children?: ReactNode }) {
  const { t } = useTranslation()
  const parts = lead ? [lead] : []
  parts.push(t(buildingCount === 1 ? 'board.buildingCountOne' : 'board.buildingCountMany', { n: buildingCount }))
  if (reactionCount === 0) parts.push(t('board.likeCountMany', { n: 0 }))
  return (
    <div className={s.meta}>
      <p className={s.metaText}>{parts.join(', ')}</p>
      {children}
    </div>
  )
}

/** "@handle ›" pill in the meta line. */
export function OwnerPill({ label, onClick }: { label: string; onClick?: () => void }) {
  return (
    <button type="button" className={s.metaPill} onClick={onClick}>
      {label} <span aria-hidden="true">›</span>
    </button>
  )
}

function MetaRow({ meta }: { meta?: ReportMeta | null }) {
  return (
    <MetaLine buildingCount={meta?.buildingCount ?? 0} reactionCount={meta?.reactionCount}>
      {meta?.ownerLabel && meta?.onOwner && <OwnerPill label={meta.ownerLabel} onClick={meta.onOwner} />}
    </MetaLine>
  )
}

/** The scene at the top of the report. `canSave` adds the button that saves it as an
 *  image (the viewer's own report only). */
function ReportScene({ personaArch, fileName, canSave }: { personaArch: unknown; fileName?: string; canSave: boolean }) {
  const { t } = useTranslation()
  const boxRef = useRef<HTMLDivElement>(null)
  const [saving, setSaving] = useState(false)
  const [failed, setFailed] = useState(false)
  const timerRef = useRef<ReturnType<typeof setTimeout>>(undefined)
  useEffect(() => () => clearTimeout(timerRef.current), [])

  async function save() {
    const svg = boxRef.current?.querySelector('svg')
    if (!svg) return
    setSaving(true)
    setFailed(false)
    try {
      await saveArchImage(svg, personaArch, fileName)
    } catch (err) {
      console.error('[reportPath:PersonaReportPage.saveImage]', err)
      setFailed(true)
      clearTimeout(timerRef.current)
      timerRef.current = setTimeout(() => setFailed(false), TOAST_MS)
    } finally {
      setSaving(false)
    }
  }

  return (
    <div ref={boxRef} className={`${palette.palette} ${s.scene}`}>
      <ArchScene arch={personaArch} archShare={0.44} groundShare={0.21} />
      {canSave && <button type="button" className={s.saveImage} onClick={save} disabled={saving}>{t('persona.saveImage')}</button>}
      <Toast message={failed ? t('persona.saveImageFailed') : null} />
    </div>
  )
}

function BuildingCard({ card, rank, onOpen }: { card: ReportBuildingCard; rank?: number; onOpen?: (card: ReportBuildingCard, rank?: number) => void }) {
  const { t } = useTranslation()
  const title = card.image_title || card.name_en || ''
  const open = () => onOpen?.(card, rank)
  return (
    <article
      className={s.tile}
      role="button"
      tabIndex={0}
      onClick={open}
      onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); open() } }}
    >
      <div className={s.photo}>
        {card.image_url && <img className={s.cardImg} src={card.image_url} alt="" loading="lazy" />}
        {typeof rank === 'number' && <span className={s.rank}>{t('results.rank', { n: rank })}</span>}
      </div>
      <h3 className={s.tileName}>{title}</h3>
    </article>
  )
}

/** Recommended-architect row: photo circle · name + first work · chevron. */
function ArchitectRow({ architect, onOpen, style }: { architect?: ReportArchitect; onOpen?: (architectId?: number | string) => void; style?: CSSProperties }) {
  const { t } = useTranslation()
  const first = architect?.buildings?.[0]
  const img = first?.image_url
  const work = first ? (first.name_en || first.name || '') : ''
  const name = architect?.name || ''
  return (
    <button
      type="button"
      data-rv
      className={`${s.rv} ${s.archRow}`}
      style={style}
      onClick={() => onOpen?.(architect?.architect_id)}
      aria-label={`${name} ${t('board.profile')}`}
    >
      <span className={s.archAvatar} aria-hidden="true">
        {img && <img className={s.cardImg} src={img} alt="" loading="lazy" />}
      </span>
      <span className={s.archText}>
        <span className={s.archName}>{name}</span>
        {work && <span className={s.archSub}>{work}</span>}
      </span>
      <span className={s.archGo} aria-hidden="true">›</span>
    </button>
  )
}

/* ── Shared sections (also used by BoardDetailPage for report-less boards) ── */
const delayStyle = (d: number) => ({ '--d': `${d}s` }) as CSSProperties

/** Scope wrapper for report-style sections outside the report body: defines the
 *  report CSS variables (gutter, card width, reveal) and runs the reveal hook. */
export function ReportScope({ children }: { children?: ReactNode }) {
  const rootRef = useRef<HTMLDivElement>(null)
  useReveal(rootRef)
  return <div ref={rootRef} className={s.body}>{children}</div>
}

/** Report section block (26px / gutter padding). */
export function ReportSection({ children, style }: { children?: ReactNode; style?: CSSProperties }) {
  return <section className={s.section} style={style}>{children}</section>
}

/** Report hero block (meta / title / tools); `afterCover` tightens the top padding. */
export function ReportHero({ children, afterCover = false }: { children?: ReactNode; afterCover?: boolean }) {
  return <section className={s.hero} style={afterCover ? { paddingTop: 18 } : undefined}>{children}</section>
}

/** Report heading: 14px bold + trailing hairline, optional count and an optional
 *  right-aligned control (`right`, rendered after the hairline). */
export function ReportHeading({ children, count = null, right = null }: { children?: ReactNode; count?: ReactNode; right?: ReactNode }) {
  return (
    <h2 data-rv className={`${s.rv} ${s.h2}`}>
      {children}
      {count != null && <span className={s.cnt}>{count}</span>}
      {right && <span className={s.hRight}>{right}</span>}
    </h2>
  )
}

/** Pattern-tag chips (pill, surface-2) — shared with the building detail info rows. */
export function ReportTags({ items = [] }: { items?: string[] }) {
  return (
    <div className={s.tags}>
      {items.map((x, i) => <span key={`${x}-${i}`} className={s.tag}>{x}</span>)}
    </div>
  )
}

/** Horizontal 4:5 card row (bleeds to the page edges) — same as the building row. */
export function ReportRow({ children }: { children?: ReactNode }) {
  return <div className={s.row}>{children}</div>
}

/** One 4:5 report card shell; `className` lets callers add overrides (e.g. cursor). */
export function ReportCard({ children, className = '', onClick, ...rest }: { children?: ReactNode; className?: string; onClick?: () => void; [k: string]: unknown }) {
  return (
    <div className={`${s.card} ${className}`} onClick={onClick} {...rest}>{children}</div>
  )
}

/** "추천 순위": one horizontal row of BuildingCard with rank pills; hidden when empty. */
export function RecommendationsSection({ recommendations = [], onOpenBuilding }: { recommendations?: ReportBuildingCard[]; onOpenBuilding?: (card: ReportBuildingCard, rank?: number) => void }) {
  const { t } = useTranslation()
  if (recommendations.length === 0) return null
  return (
    <section className={s.section}>
      <h2 data-rv className={`${s.rv} ${s.h2}`}>{t('results.recTitle')}</h2>
      <div data-rv className={`${s.rv} ${s.row}`} style={delayStyle(0.1)}>
        {recommendations.map((card, i) => (
          <BuildingCard key={cardId(card) || i} card={card} rank={i + 1} onOpen={onOpenBuilding} />
        ))}
      </div>
    </section>
  )
}

/** "추천 사무소": ArchitectRow list; hidden when empty. */
export function ArchitectsSection({ architects = [], onOpenArchitect }: { architects?: ReportArchitect[]; onOpenArchitect?: (architectId?: number | string) => void }) {
  const { t } = useTranslation()
  if (architects.length === 0) return null
  return (
    <section className={s.section}>
      <h2 data-rv className={`${s.rv} ${s.h2}`}>{t('board.recommendedOffice')}</h2>
      <div className={s.archList}>
        {architects.map((architect, i) => (
          <ArchitectRow
            key={architect.architect_id ?? i}
            architect={architect}
            onOpen={onOpenArchitect}
            style={delayStyle(Math.min(0.1 + i * 0.1, 0.5))}
          />
        ))}
      </div>
    </section>
  )
}

/* ── Body ───────────────────────────────────────────────────────────────── */
/**
 * Props:
 *   canSaveImage      boolean      - the report is the viewer's own: show the save-picture button
 *   finalReport       object       - { persona_type, description, pattern_paragraph, dominant_* }
 *   axisScores        object|null  - see TasteSpectrum
 *   personaArch       unknown      - raw persona_arch: the scene's arch and the line under the name
 *   meta              { buildingCount, reactionCount, ownerLabel?, onOwner? }
 *                       (ownerLabel + onOwner render an "@handle ›" pill in the meta row)
 *   likedBuildings    ImageCard[]  - liked-buildings row (hidden when empty)
 *   recommendations   ImageCard[]  - recommendation rows (hidden when empty)
 *   onOpenBuilding    (card, rank?) => void
 *   architects        object[]     - recommended architects (useBoard.recommendedArchitects shape:
 *                       { architect_id, name, buildings[] }); section hidden when empty
 *   onOpenArchitect   (architectId) => void   - tap on an architect row
 *   topNotice         ReactNode    - rendered at the very top, above the scene
 *   actionsSlot       ReactNode    - rendered under the taste spectrum
 *   metaSlot          ReactNode    - replaces the default meta row (merged board page: owner link / visibility toggle)
 *   titleSlot         ReactNode    - replaces the persona-name <h1> (owner rename input in edit mode)
 *   likedSlot         ReactNode    - replaces the liked-buildings row (owner edit grid)
 *   footerSlot        ReactNode    - rendered after the last section (owner: delete board)
 */
export interface PersonaReportBodyProps {
  canSaveImage?: boolean
  finalReport?: FinalReport | null
  axisScores?: AxisScoresMap | null
  personaArch?: unknown
  meta?: ReportMeta | null
  likedBuildings?: ReportBuildingCard[]
  recommendations?: ReportBuildingCard[]
  onOpenBuilding?: (card: ReportBuildingCard, rank?: number) => void
  architects?: ReportArchitect[]
  onOpenArchitect?: (architectId?: number | string) => void
  topNotice?: ReactNode
  actionsSlot?: ReactNode
  metaSlot?: ReactNode
  titleSlot?: ReactNode
  likedSlot?: ReactNode
  footerSlot?: ReactNode
}

export function PersonaReportBody({
  canSaveImage = false, finalReport, axisScores, personaArch,
  meta, likedBuildings = [], recommendations = [], onOpenBuilding,
  architects = [], onOpenArchitect, topNotice = null, actionsSlot = null,
  metaSlot = null, titleSlot = null, likedSlot = null, footerSlot = null,
}: PersonaReportBodyProps) {
  const { t, language } = useTranslation()
  const rootRef = useRef<HTMLDivElement>(null)
  const [specPlay, setSpecPlay] = useState(false)
  const [reduced] = useState(prefersReducedMotion)

  const onReveal = useCallback((node: Element) => {
    if ((node as HTMLElement).dataset.spec) setSpecPlay(true)
  }, [])
  useReveal(rootRef, onReveal)

  const report = localizeReport(finalReport || {}, language)
  const scores = axisScores || {}
  const legacy = isLegacyAxisScores(axisScores)
  const archSentence = describePersonaArch(personaArch, language)

  const tags = [
    ...(report.dominant_programs || []),
    ...(report.dominant_styles || []),
    ...(report.dominant_materials || []),
  ]

  const delay = (d: number) => ({ '--d': `${d}s` }) as CSSProperties

  return (
    <div ref={rootRef} className={`${s.body} ${s.report}`}>
      {topNotice && <div className={s.topNotice}>{topNotice}</div>}

      <ReportScene personaArch={personaArch} fileName={report.persona_type} canSave={canSaveImage} />

      {/* Persona + taste */}
      <section className={s.hero}>
        {metaSlot || <MetaRow meta={meta} />}
        {titleSlot || (
          <div data-rv className={`${s.rv} ${s.nameRow}`} style={delay(0.1)}>
            <h1 className={s.personaName}>{report.persona_type}</h1>{isAiName(report) && <> <AiLabel short /></>}
          </div>
        )}
        {archSentence && <p data-rv className={`${s.rv} ${s.archLine}`} style={delay(0.2)}>{archSentence}</p>}
        {legacy && (
          <p data-rv className={`${s.rv} ${s.legacy}`}>{t('persona.legacySpectrum')}</p>
        )}
        <div data-rv data-spec="1" className={s.rv} style={delay(0.3)}>
          <TasteSpectrum axisScores={scores} animate={!reduced} play={specPlay} />
        </div>
        {actionsSlot && <div data-rv className={`${s.rv} ${s.actions}`} style={delay(0.4)}>{actionsSlot}</div>}
      </section>

      {/* Pattern analysis */}
      <section className={`${s.section} ${s.accent}`}>
        <h2 data-rv className={`${s.rv} ${s.h2}`}>{t('persona.patternTitle')}</h2>
        <p data-rv className={`${s.rv} ${s.aiLine}`} style={delay(0.05)}><AiLabel /></p>
        <PatternParagraph data-rv className={`${s.rv} ${s.pattern}`} style={delay(0.1)} text={report.pattern_paragraph} />
        {report.description && (
          <p data-rv className={`${s.rv} ${s.description}`} style={delay(0.15)}>{report.description}</p>
        )}
        <div className={s.tags}>
          {tags.map((tag, i) => (
            <span
              key={`${i}-${tag}`}
              data-rv
              className={`${s.rv} ${s.pop} ${s.whiteChip}`}
              style={delay(Math.min(0.2 + i * TAG_STAGGER_S, TAG_STAGGER_MAX_S))}
            >
              {tag}
            </span>
          ))}
        </div>
      </section>

      {/* Liked buildings */}
      {likedSlot || (likedBuildings.length > 0 && (
        <section className={s.section}>
          <h2 data-rv className={`${s.rv} ${s.h2}`}>{t('detailB3.buildingsYouLiked')}</h2>
          <div data-rv className={`${s.rv} ${s.row}`} style={delay(0.1)}>
            {likedBuildings.map((card, i) => (
              <BuildingCard key={cardId(card) || i} card={card} onOpen={onOpenBuilding} />
            ))}
          </div>
        </section>
      ))}

      {/* Recommendations — one row of the same card, rank pills */}
      <RecommendationsSection recommendations={recommendations} onOpenBuilding={onOpenBuilding} />

      {/* Recommended architects */}
      <ArchitectsSection architects={architects} onOpenArchitect={onOpenArchitect} />

      {footerSlot && <div className={s.cardBlock}>{footerSlot}</div>}
    </div>
  )
}

/* ── State cards ────────────────────────────────────────────────────────── */
/** The basic arch with a title and lines under it (report and result states).
 *  The host sizes the arch with --note-arch. */
export function ArchNote({ mood = 'open', title, body, hint }: { mood?: 'open' | 'flat'; title?: ReactNode; body?: ReactNode; hint?: ReactNode }) {
  return (
    <>
      <div className={s.noteStand}>
        <span className={s.noteShadow} />
        <Arch size="var(--note-arch, 180px)" mood={mood} className={s.noteArch} />
      </div>
      {title && <h2 className={s.noteTitle}>{title}</h2>}
      {body && <p className={s.noteBody}>{body}</p>}
      {hint && <p className={s.noteHint}>{hint}</p>}
    </>
  )
}

export function SkeletonLines() {
  return (
    <div className={s.lines} aria-hidden="true">
      <span className={s.bar} style={{ width: '46%', height: 24 }} />
      <span className={s.bar} style={{ width: '84%' }} />
      <span className={s.bar} style={{ width: '76%' }} />
      <span className={s.bar} style={{ width: '58%' }} />
    </div>
  )
}

export function ReportSkeleton({ label, body }: { label?: string; body?: string }) {
  return (
    <div className={s.stateCard} role="status" aria-live="polite">
      <ArchNote title={label} body={body} />
      <SkeletonLines />
    </div>
  )
}

/* ── Page ───────────────────────────────────────────────────────────────── */
/**
 * Props (plus every PersonaReportBody prop, used when state === 'ready'):
 *   state     'fetching' | 'making' | 'genFail' | 'loadFail' | 'noReport' | 'unavailable' | 'ready'
 *             (loadFail = board fetch failed for a non-403/404 reason; onRetry re-fetches)
 *   confirmRefresh / refreshDisabled - passed to the top bar's refresh button
 *   onBack    () => void   - top-left back button + "뒤로가기" in the state screens
 *   backLabel string|undefined - label for the back button on the ready page
 *   onRetry   () => void   - retry button on the generation-failure / load-failure cards
 *   onProfile () => void   - unavailable-board "프로필로 가기"
 *   makingLabelKey string  - i18n key for the 'making' status line (default persona.loadingMake)
 */
export type PersonaReportState = 'fetching' | 'making' | 'genFail' | 'loadFail' | 'noReport' | 'unavailable' | 'ready'

export interface PersonaReportPageProps extends PersonaReportBodyProps {
  state?: PersonaReportState
  confirmRefresh?: boolean
  refreshDisabled?: boolean
  onBack?: () => void
  backLabel?: string
  onRetry?: () => void
  onProfile?: () => void
  makingLabelKey?: string
}

export default function PersonaReportPage({ state = 'ready', confirmRefresh, refreshDisabled, onBack, backLabel, onRetry, onProfile, makingLabelKey, ...bodyProps }: PersonaReportPageProps) {
  const { t } = useTranslation()

  let content: ReactNode
  if (state === 'fetching' || state === 'making') {
    content = (
      <ReportSkeleton
        label={t(state === 'making' ? (makingLabelKey || 'persona.loadingMake') : 'persona.loadingFetch')}
        body={state === 'making' ? t('persona.makingBody') : undefined}
      />
    )
  } else if (state === 'genFail' || state === 'loadFail') {
    content = (
      <div className={s.stateCard}>
        <ArchNote mood="flat" title={t(state === 'loadFail' ? 'persona.loadFailTitle' : 'persona.genFailTitle')} />
        <button type="button" className={`${btn.strong} ${s.noteAction}`} onClick={onRetry}>{t('results.retry')}</button>
        <button type="button" className={`${btn.secondary} ${s.noteAction}`} onClick={onBack}>{t('board.back')}</button>
      </div>
    )
  } else if (state === 'noReport') {
    content = (
      <div className={s.stateCard}>
        <ArchNote title={t('persona.noReportTitle')} body={t('persona.noReportOwner')} />
        <button type="button" className={`${btn.strong} ${s.noteAction}`} onClick={onBack}>{t('board.back')}</button>
      </div>
    )
  } else if (state === 'unavailable') {
    content = (
      <div className={s.stateCard}>
        <ArchNote mood="flat" title={t('persona.unavailableTitle')} body={t('persona.unavailableBody')} />
        <button type="button" className={`${btn.strong} ${s.noteAction}`} onClick={onProfile}>{t('persona.toProfile')}</button>
        <button type="button" className={`${btn.secondary} ${s.noteAction}`} onClick={onBack}>{t('board.back')}</button>
      </div>
    )
  } else {
    content = <PersonaReportBody {...bodyProps} />
  }

  return (
    <div className={s.page}>
      {/* Stays on top, so report text never runs under the round buttons. */}
      <PageLogoHeader padding="20px 16px 32px" style={{ position: 'sticky', top: 0, zIndex: 5, background: 'var(--color-tint-page)' }} />
      <PageTopControls
        onTint
        confirmRefresh={confirmRefresh}
        refreshDisabled={refreshDisabled}
        leading={<PageBackButton inline onClick={onBack} label={state === 'ready' ? backLabel : undefined} />}
      />
      <div className={state === 'ready' ? s.column : `${s.column} ${s.stateColumn}`}>{content}</div>
    </div>
  )
}
