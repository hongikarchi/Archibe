import ArchScene from '../ArchScene.tsx'
import { useTranslation } from '../../i18n/index.ts'
import { specialArchOf } from '../../utils/specialArch.ts'
import s from './ProfileArch.module.css'

interface ProfileArchProps {
  typeCode?: string | null
  /** Visible line on the ground strip, with `onOpen`. */
  hint?: string
  onOpen?: () => void
}

/*
 * The person's special arch above their profile photo. With `onOpen` the whole
 * band is one button (the type sheet, DESIGN.md §8.14); without, decoration only.
 */
export default function ProfileArch({ typeCode, hint, onOpen }: ProfileArchProps) {
  const { t } = useTranslation()
  return (
    <div className={s.band} aria-hidden={onOpen ? undefined : true}>
      <ArchScene still special={specialArchOf(typeCode)} />
      {onOpen && (
        <button
          type="button"
          className={s.open}
          onClick={onOpen}
          aria-label={`${t('profilePersonality.openDetail')}, ${hint}`}
          aria-haspopup="dialog"
        >
          <span>{hint}</span>
        </button>
      )}
    </div>
  )
}
