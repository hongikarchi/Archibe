import Modal from './Modal.tsx'
import Arch from './Arch.tsx'
import PentagonChart from './PentagonChart.tsx'
import EmptyPentagon from './EmptyPentagon.tsx'
import { TYPE_CODES } from '../constants/personalityTypes.ts'
import { useTranslation } from '../i18n/index.ts'
import { splitTypeName } from '../utils/pentagon.ts'
import { specialArchOf } from '../utils/specialArch.ts'
import s from './PentagonSheet.module.css'

/*
 * PentagonSheet — the sheet the special arch band on a profile opens
 * (DESIGN.md §8.14). With `vector`: the type in words, why the arch looks like
 * this, and the pentagon. Without: "not assessed yet".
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
  const code = typeCode && TYPE_CODES.includes(typeCode) ? typeCode : null
  const name = code
    ? t(`personality.types.${code}`)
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
      className={s.sheet}
    >
      {vector ? (
        <>
          <p className={s.sub}>{[trait, typeCode].filter(Boolean).join(', ')}</p>
          {code && (
            <>
              <p className={s.about}>{t(`personality.about.${code}`)}</p>
              <div className={s.archBlock}>
                <Arch size={64} still special={specialArchOf(code)} className={s.arch} />
                <div className={s.why}>
                  <p className={s.whyTitle}>{t('profilePersonality.archTitle')}</p>
                  <p>{t(`personality.archColor.${code[0] + code[3]}`)}</p>
                  <p>{t(`personality.archFace.${code[1] + code[2]}`)}</p>
                </div>
              </div>
            </>
          )}
          <div className={s.chart}>
            <PentagonChart vector={vector} compare={compare} plain />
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
