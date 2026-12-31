/**
 * DiscoveryCapCard — shown when the Discovery like cap (50) is reached.
 *   RIGHT swipe or button → promote to Taste (blocking overlay flow)
 *   LEFT  swipe or button → go to the Profile tab (through the Discovery leave guard)
 */
import { useTranslation } from '../i18n/index.ts'
import StageCard from './StageCard.tsx'
import SwipeChoiceButtons from './SwipeChoiceButtons.tsx'
import type { CardLeanStore } from '../hooks/useCardLean.ts'

interface DiscoveryCapCardProps {
  leanStore?: CardLeanStore | null
  onSwipe?: (dir: 'left' | 'right') => void
}

export default function DiscoveryCapCard({ leanStore, onSwipe }: DiscoveryCapCardProps) {
  const { t } = useTranslation()
  return (
    <StageCard
      leanStore={leanStore}
      rock={!!onSwipe}
      mood="happy"
      title={t('discovery.capCard.title')}
      body={t('discovery.capCard.body')}
      actions={
        <SwipeChoiceButtons
          left={t('discovery.capCard.profile')}
          right={t('discovery.capCard.precise')}
          onSwipe={onSwipe}
        />
      }
    />
  )
}
