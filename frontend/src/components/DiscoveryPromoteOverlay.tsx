import { useEffect, useRef, useState } from 'react'
import { useTranslation } from '../i18n/index.ts'
import StageCard from './StageCard.tsx'
import SwipeDeck from './SwipeDeck.tsx'
import btn from './Button.module.css'
import s from './DiscoveryPromoteOverlay.module.css'

// Stage card that takes the deck's place during the trigger / cap card's
// promote call. phase: 'loading' | 'error'. Captures all pointer input.
// Past SLOW_AFTER_MS of loading the body line is replaced.
const SLOW_AFTER_MS = 5000

// Drawn above the arch, in the arch drawing's units (mockups B3, B4).
const dots = (
  <svg viewBox="4 -2 16 5.9" focusable="false">
    {[9.6, 12, 14.4].map((x, i) => (
      <circle key={x} className={s.dot} cx={x} cy="1.3" r=".62" style={{ animationDelay: `${i * 0.3}s` }} />
    ))}
  </svg>
)
const gloom = (
  <svg viewBox="4 -2 16 5.9" focusable="false">
    <path className={s.gloom} d="M9.3 .2v2.4M10.9-.7v2.9M12.5-.1v1.9M14.1-.8v3.1" />
  </svg>
)

interface DiscoveryPromoteOverlayProps {
  phase: 'loading' | 'error'
  errorInfo?: any // TODO(ts): describePromoteError result (components/promoteError.ts)
  onRetry: () => void
  onBack: () => void
}

export default function DiscoveryPromoteOverlay({ phase, errorInfo, onRetry, onBack }: DiscoveryPromoteOverlayProps) {
  const { t } = useTranslation()
  const [slow, setSlow] = useState(false)
  const rootRef = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (phase === 'error') {
      // Retry is the last button of the card.
      rootRef.current?.querySelector<HTMLButtonElement>('button:last-of-type')?.focus({ preventScroll: true })
      return
    }
    const timer = setTimeout(() => setSlow(true), SLOW_AFTER_MS)
    return () => {
      clearTimeout(timer)
      setSlow(false)
    }
  }, [phase])

  const failed = phase === 'error'
  // Retrying alone cannot fix these two, so they keep their own message.
  const reason = errorInfo?.reason
  const failBody = reason === 'verify_required' || reason === 'unauthorized'
    ? t(`discovery.promoteReason_${reason}`)
    : t('discovery.promoteFailedBody')

  return (
    // key: a fresh live region, so the switch to the error is announced
    <div
      key={phase}
      ref={rootRef}
      className={failed ? s.overlay : `${s.overlay} ${s.busy}`}
      role={failed ? 'alert' : 'status'}
      aria-live={failed ? undefined : 'polite'}
    >
      <SwipeDeck active tone="accent">
        <StageCard
          mood={failed ? 'sad' : 'open'}
          title={t(failed ? 'discovery.promoteFailedTitle' : 'discovery.tasteAnalyzingWait')}
          body={failed ? failBody : t(slow ? 'discovery.tasteAnalyzingSlow' : 'discovery.tasteAnalyzingBody')}
          above={failed ? gloom : dots}
          actions={failed && <>
            <button type="button" className={btn.cta} onClick={onBack}>
              {t('discovery.backToDiscovery')}
            </button>
            <button type="button" className={btn.cta} onClick={onRetry}>
              {t('discovery.retry')}
            </button>
          </>}
        />
      </SwipeDeck>
    </div>
  )
}
