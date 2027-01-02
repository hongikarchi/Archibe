import Modal from './Modal.tsx'
import Arch from './Arch.tsx'
import TypeBars from './TypeBars.tsx'
import { TYPE_CODES } from '../constants/personalityTypes.ts'
import { useTranslation } from '../i18n/index.ts'
import { splitTypeName } from '../utils/personality.ts'
import { specialArchOf } from '../utils/specialArch.ts'
import s from './PersonalitySheet.module.css'

/*
 * PersonalitySheet — the sheet the special arch band on a profile opens
 * (DESIGN.md §8.14). With `vector`: the type in words, why the arch looks like
 * this, and the type bars. Without: "not assessed yet".
 */
interface PersonalitySheetProps {
  vector: number[] | null
  typeCode?: string
  /** Viewer's own values, marked on another person's bars. */
  compare?: number[] | null
  action?: { label: string; onClick: () => void } | null
  onClose: () => void
}

export default function PersonalitySheet({ vector, typeCode, compare = null, action, onClose }: PersonalitySheetProps) {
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
      {vector && (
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
        </>
      )}
      <div className={s.bars}>
        <TypeBars vector={vector} compare={compare} />
      </div>
      {action && (
        <button type="button" className={s.action} onClick={action.onClick}>
          {action.label}
        </button>
      )}
    </Modal>
  )
}
