import { Link } from 'react-router-dom'
import { useTranslation } from '../i18n/index.ts'
import type { ConsentValue } from '../utils/consent.ts'
import styles from './ConsentFields.module.css'

/**
 * The two required checkboxes and the AI notice (a notice, not a choice).
 * Links open in a new tab so the half-filled form stays.
 */
export default function ConsentFields({ value, onChange, disabled = false }: {
  value: ConsentValue
  onChange: (next: ConsentValue) => void
  disabled?: boolean
}) {
  const { t } = useTranslation()
  return (
    <div className={styles.wrap}>
      <div className={styles.row}>
        <label className={styles.check}>
          <input
            type="checkbox"
            checked={value.terms}
            onChange={e => onChange({ ...value, terms: e.target.checked })}
            disabled={disabled}
            aria-required="true"
          />
          <span>{t('consent.terms')}</span>
        </label>
        <Link className={styles.link} to="/terms" target="_blank" rel="noopener noreferrer">
          {t('legal.terms')}
        </Link>
      </div>
      <div className={styles.row}>
        <label className={styles.check}>
          <input
            type="checkbox"
            checked={value.age}
            onChange={e => onChange({ ...value, age: e.target.checked })}
            disabled={disabled}
            aria-required="true"
          />
          <span>{t('consent.age')}</span>
        </label>
      </div>
      <p className={styles.notice}>
        {t('consent.aiNotice')}{' '}
        <Link className={styles.link} to="/privacy" target="_blank" rel="noopener noreferrer">
          {t('legal.privacy')}
        </Link>
      </p>
    </div>
  )
}
