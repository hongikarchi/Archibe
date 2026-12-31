/**
 * DiscoveryTriggerCard — injected into the Discovery deck when draftLikeCount
 * reaches the TASTE_NUDGE_THRESHOLD (10). Rendered inside a SwipeGestureFrame:
 *   RIGHT swipe or button → promote Discovery draft to a Taste session (→ /swipe)
 *   LEFT  swipe or button → dismiss, keep swiping Discovery
 */
import type { CSSProperties } from 'react'
import { useTranslation } from '../i18n/index.ts'
import StageCard from './StageCard.tsx'
import SwipeChoiceButtons from './SwipeChoiceButtons.tsx'
import s from './DiscoveryTriggerCard.module.css'
import type { CardLeanStore } from '../hooks/useCardLean.ts'

// Three bursts in the arch drawing's units (mockup B1). Like the arch parts, the
// drawing keeps its colors in every theme (DESIGN.md §1.5).
const BURSTS = [
  { x: 3.1, y: 0.95, r: 3.9, delay: '0s', color: '#FFD24A' },
  { x: 20.9, y: 0.6, r: 4, delay: '0.45s', color: '#FF8A5C' },
  { x: 12, y: -0.75, r: 2.9, delay: '0.95s', color: '#D5E6FF' },
]

// Twelve rays, long and short in turn, each with a dot beyond it.
function rays({ x, y, r }: { x: number; y: number; r: number }) {
  return Array.from({ length: 12 }, (_, i) => {
    const long = i % 2 === 0
    const [from, to, dot] = long ? [0.42, 0.74, 1] : [0.3, 0.53, 0.72]
    const dx = Math.sin((i * Math.PI) / 6) * r
    const dy = -Math.cos((i * Math.PI) / 6) * r
    return (
      <g key={i} className={long ? s.bright : s.soft}>
        <path d={`M${x + dx * from} ${y + dy * from}L${x + dx * to} ${y + dy * to}`} />
        <circle cx={x + dx * dot} cy={y + dy * dot} r=".27" />
      </g>
    )
  })
}

const fireworks = (
  <svg className={s.fireworks} viewBox="4 -2 16 5.9" focusable="false" aria-hidden="true">
    {BURSTS.map(b => (
      <g key={b.delay} className={s.burst} style={{ animationDelay: b.delay, '--burst': b.color } as CSSProperties}>{rays(b)}</g>
    ))}
  </svg>
)

interface DiscoveryTriggerCardProps {
  leanStore?: CardLeanStore | null
  onSwipe?: (dir: 'left' | 'right') => void // absent on a hidden under-card
}

export default function DiscoveryTriggerCard({ leanStore, onSwipe }: DiscoveryTriggerCardProps) {
  const { t } = useTranslation()
  return (
    <StageCard
      leanStore={leanStore}
      rock={!!onSwipe}
      mood="happy"
      above={fireworks}
      title={t('discovery.triggerCard.title')}
      body={t('discovery.triggerCard.body')}
      actions={
        <SwipeChoiceButtons
          left={t('discovery.triggerCard.keep')}
          right={t('discovery.triggerCard.deeper')}
          onSwipe={onSwipe}
        />
      }
    />
  )
}
