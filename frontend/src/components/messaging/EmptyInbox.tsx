import { useNavigate } from 'react-router-dom'
import Arch from '../Arch.tsx'
import btn from '../Button.module.css'
import palette from '../ArchScene.module.css'
import s from './EmptyInbox.module.css'
import { useTranslation } from '../../i18n/index.ts'

/**
 * EmptyInbox — no conversations yet (DESIGN.md §8.16 "Messages, empty"): a basic arch
 * with a notebook wanders over the scene, then a line and the way to Social.
 */

/* Fixed drawing colors, the same in every theme (DESIGN.md §1.5). */
function Notebook() {
  return (
    <svg viewBox="0 0 40 44" fill="none" overflow="visible" aria-hidden="true" focusable="false">
      <rect x="5" y="5" width="28" height="35" rx="4" fill="#E4572E" />
      <rect x="9" y="8" width="24" height="29" rx="2.5" fill="#FFFFFF" />
      <path d="M14 16h14M14 22h14M14 28h8" stroke="#9CC6FF" strokeWidth="2.4" strokeLinecap="round" />
      <path d="M3 12h6M3 19h6M3 26h6M3 33h6" stroke="#0B0C0E" strokeWidth="2.2" strokeLinecap="round" />
      <g className={s.pen}>
        <path d="M37 13L27.5 30.5" stroke="#FFC93C" strokeWidth="4.6" strokeLinecap="round" />
        <path d="M27.5 30.5l-1.3 3.2" stroke="#0B0C0E" strokeWidth="2.4" strokeLinecap="round" />
      </g>
    </svg>
  )
}

export default function EmptyInbox() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  return (
    <div className={s.empty}>
      <div className={`${palette.palette} ${s.scene}`} aria-hidden="true">
        <span className={s.ground} />
        <div className={s.walker}>
          <span className={s.shadow} />
          <div className={s.turn}>
            <Arch size="100%" className={s.arch} />
            <div className={s.hold}><Notebook /></div>
          </div>
        </div>
      </div>
      <h2 className={s.title}>{t('messaging.emptyTitle')}</h2>
      <p className={s.body}>{t('messaging.emptyBody')}</p>
      <button type="button" className={`${btn.strong} ${s.cta}`} onClick={() => navigate('/people')}>
        {t('messaging.findPeople')}
      </button>
    </div>
  )
}
