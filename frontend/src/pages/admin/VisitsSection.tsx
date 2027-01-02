/** VisitsSection — which social channel visits came from, and what they did there (#669). */
import { getAdminVisits } from '../../api/admin.ts'
import { useTranslation } from '../../i18n/index.ts'
import SectionCard from './SectionCard.tsx'
import { useAdminSection } from './useAdminSection.ts'
import type { AdminVisitCounts } from '../../types/api.ts'
import styles from './AdminPage.module.css'

const STEPS = ['visit', 'login', 'report', 'follow'] as const
const NUMBER_CELL = { textAlign: 'right', fontVariantNumeric: 'tabular-nums' } as const
const TEXT_CELL = { whiteSpace: 'nowrap' } as const

function CountTable({ rows }: { rows: (AdminVisitCounts & { day?: string })[] }) {
  const { t, language } = useTranslation()
  const byDay = rows.some(row => row.day)
  const fmt = (n: number) => n.toLocaleString(language === 'ko' ? 'ko-KR' : 'en-US')
  return (
    <div className={styles.tableScroll}>
      <table className={styles.table}>
        <thead>
          <tr>
            {byDay && <th>{t('admin.visits.columns.day')}</th>}
            <th>{t('admin.visits.columns.channel')}</th>
            {STEPS.map(step => <th key={step} style={NUMBER_CELL}>{t(`admin.visits.columns.${step}`)}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map(row => (
            <tr key={`${row.day ?? ''}|${row.source}`}>
              {byDay && <td style={TEXT_CELL}>{row.day}</td>}
              <td style={TEXT_CELL}>{t(`admin.visits.sources.${row.source}`)}</td>
              {STEPS.map(step => <td key={step} style={NUMBER_CELL}>{fmt(row[step])}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export default function VisitsSection() {
  const { t } = useTranslation()
  const { data, loading, error, reload } = useAdminSection(getAdminVisits)
  const notes: string[] = t('admin.visits.notes')
  const totals = Array.isArray(data?.totals) ? data.totals : []
  const daily = Array.isArray(data?.daily) ? data.daily : []

  return (
    <SectionCard
      title={t('admin.visits.title')}
      loading={loading}
      error={error}
      onRetry={reload}
      skeletonRows={5}
      right={data && (
        <span className={`${styles.badge} ${data.enabled ? styles.ok : styles.warn}`}>
          {data.enabled ? t('admin.flags.on') : t('admin.flags.off')}
        </span>
      )}
    >
      {data && (
        <>
          {!data.enabled && <p className={styles.muted}>{t('admin.visits.off')}</p>}
          <p className={styles.muted}>{t('admin.visits.period', { days: data.days })}</p>
          <CountTable rows={totals} />
          <details>
            <summary style={{ cursor: 'pointer', padding: '12px 0', fontSize: 'var(--fs-body)', color: 'var(--color-text)' }}>
              {t('admin.visits.byDay')}
            </summary>
            {daily.length > 0
              ? <CountTable rows={daily} />
              : <p className={styles.muted}>{t('admin.visits.empty')}</p>}
          </details>
          <ul className={styles.muted} style={{ paddingLeft: 16, display: 'flex', flexDirection: 'column', gap: 4 }}>
            {Array.isArray(notes) && notes.map(note => <li key={note}>{note}</li>)}
          </ul>
        </>
      )}
    </SectionCard>
  )
}
