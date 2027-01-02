/**
 * /terms and /privacy — public pages (logged in or out). The text lives in
 * content/legal/; this only renders it.
 */
import { useEffect } from 'react'
import { Link } from 'react-router-dom'
import PageBackButton from '../components/PageBackButton.tsx'
import PageLogoHeader from '../components/PageLogoHeader.tsx'
import PageShell from '../components/PageShell.tsx'
import PageTitle from '../components/PageTitle.tsx'
import PageTopControls from '../components/PageTopControls.tsx'
import { isOperatorComplete } from '../content/legal/operator.ts'
import { privacyDoc } from '../content/legal/privacy.ts'
import { termsDoc } from '../content/legal/terms.ts'
import type { LegalTable } from '../content/legal/types.ts'
import { useGoBack } from '../hooks/useGoBack.ts'
import { useTranslation } from '../i18n/index.ts'
import styles from './LegalPage.module.css'

export default function LegalPage({ kind }: { kind: 'terms' | 'privacy' }) {
  const { t, language } = useTranslation()
  const goBack = useGoBack('/')
  const doc = (kind === 'terms' ? termsDoc : privacyDoc)(language)
  const other = kind === 'terms' ? 'privacy' : 'terms'

  useEffect(() => {
    const previous = document.title
    document.title = `${doc.title} · Archibe`
    return () => { document.title = previous }
  }, [doc.title])

  return (
    <PageShell
      key={kind} // a fresh scroll position when switching documents
      chrome={<>
        <PageLogoHeader fixed />
        <PageTopControls band showPreferences leading={<PageBackButton inline onClick={goBack} />} />
      </>}
      contentStyle={{ padding: '74px 20px 24px' }}
    >
      <PageTitle>{doc.title}</PageTitle>
      <article className={styles.doc}>
        {!isOperatorComplete && <p className={styles.draft} role="status">{t('legal.draft')}</p>}
        {doc.intro.map((p, i) => <p key={i}>{p}</p>)}
        {doc.sections.map(section => (
          <section key={section.title}>
            <h2>{section.title}</h2>
            {section.table && <Table table={section.table} />}
            {section.body?.map((p, i) => <p key={i}>{p}</p>)}
            {section.list && <ul>{section.list.map((item, i) => <li key={i}>{item}</li>)}</ul>}
          </section>
        ))}
        <p>
          <Link to={`/${other}`}>{t(`legal.${other}`)}</Link>
        </p>
      </article>
    </PageShell>
  )
}

/** On a narrow screen each row becomes a block, each cell labelled by its column. */
function Table({ table }: { table: LegalTable }) {
  return (
    <table className={styles.table}>
      <thead>
        <tr>{table.head.map(h => <th key={h} scope="col">{h}</th>)}</tr>
      </thead>
      <tbody>
        {table.rows.map((row, i) => (
          <tr key={i}>
            {row.map((cell, j) => <td key={j} data-label={table.head[j]}>{cell}</td>)}
          </tr>
        ))}
      </tbody>
    </table>
  )
}
