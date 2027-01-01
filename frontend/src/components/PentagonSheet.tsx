import Modal from './Modal.tsx'
import PentagonChart from './PentagonChart.tsx'
import EmptyPentagon from './EmptyPentagon.tsx'
import { TYPE_CODES } from '../constants/personalityTypes.ts'
import { useTranslation } from '../i18n/index.ts'
import { splitTypeName } from '../utils/pentagon.ts'
import s from './PentagonSheet.module.css'

/*
 * PentagonSheet — the sheet behind the pentagon side of the profile photo
 * (DESIGN.md §8.14). With `vector`: accent sheet with the type in words.
 * Without: quiet sheet, "not assessed yet".
 */
interface PentagonSheetProps {
  vector: number[] | null
  typeCode?: string
  /** Viewer's own values, dashed over another person's shape. */
  compare?: number[] | null
  action?: { label: string; onClick: () => void } | null
  onClose: () => void
}

export default function PentagonSheet({ vector, typeCode, compare = null, action, onClose }: PentagonSheetProps) {
  const { t } = useTranslation()
  const name = typeCode && TYPE_CODES.includes(typeCode)
    ? t(`personality.types.${typeCode}`)
    : t('personality.typeFallback')
  const { title, trait } = splitTypeName(name)

  return (
    <Modal
      open
      portal
      zIndex={400}
      onClose={onClose}
      closeLabel={t('profilePersonality.close')}
      title={vector ? title : t('profilePersonality.notAssessedTitle')}
      className={`${s.sheet} ${vector ? s.accent : s.quiet}`}
    >
      {vector ? (
        <>
          <p className={s.sub}>{[trait, typeCode].filter(Boolean).join(', ')}</p>
          <div className={s.chart}>
            <PentagonChart vector={vector} compare={compare} />
          </div>
          {compare && <p className={s.legend}>{t('profilePersonality.legend')}</p>}
        </>
      ) : (
        <div className={s.empty}>
          <EmptyPentagon />
        </div>
      )}
      {action && (
        <button type="button" className={s.action} onClick={action.onClick}>
          {action.label}
        </button>
      )}
    </Modal>
  )
}
