/**
 * CardSkeleton — deck loading skeleton (DESIGN.md §8.8): a flat card with the
 * photo card's corner and its text lines, pulsing via `.lp-skel` (index.css).
 */

import { useCardSize } from '../hooks/useCardSize.ts'
import { useTranslation } from '../i18n/index.ts'

export default function CardSkeleton({ label }: { label?: string | null }) {
  const { t } = useTranslation()
  const { width: CARD_WIDTH, height: CARD_HEIGHT } = useCardSize()

  return (
    <div
      role="status"
      aria-busy="true"
      aria-live="polite"
      style={{
        position: 'absolute',
        top: 0,
        left: 0,
        width: CARD_WIDTH,
        height: CARD_HEIGHT,
        boxSizing: 'border-box',
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'flex-end',
        gap: 8,
        padding: 24,
        borderRadius: 'var(--radius-md)',
        background: 'var(--color-surface-2)',
      }}
    >
      <div className="lp-skel" style={{ height: 16, width: '62%', animationDelay: '0s' }} />
      <div className="lp-skel" style={{ height: 16, width: '38%', animationDelay: '0.15s' }} />
      <div className="lp-skel" style={{ height: 16, width: '52%', animationDelay: '0.3s' }} />
      <span style={{ fontSize: 'var(--fs-caption)', fontWeight: 500, color: 'var(--color-text-muted)', marginTop: 4 }}>
        {label ?? t('discovery.loading')}
      </span>
    </div>
  )
}
