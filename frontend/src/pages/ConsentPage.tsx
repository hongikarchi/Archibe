/**
 * /consent — an account made before the current terms agrees to them here.
 * ProtectedRoute holds such a user on this page; the other ways out are logging
 * out and deleting the account.
 */
import { useRef, useState } from 'react'
import type { CSSProperties, FormEvent } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import styles from './LoginPage.module.css'
import { acceptConsent } from '../api/auth.ts'
import ConsentFields from '../components/ConsentFields.tsx'
import DeleteAccountModal from '../components/DeleteAccountModal.tsx'
import PageLogoHeader from '../components/PageLogoHeader.tsx'
import PageTopControls from '../components/PageTopControls.tsx'
import { paperFaceStyle, inkGhostStyle, inkPrimaryStyle } from '../components/cardLanguage.ts'
import { setConsentRequired, useConsentRequired } from '../hooks/useConsentRequired.ts'
import { reportJobs } from '../hooks/useReportJobs.ts'
import { useTranslation } from '../i18n/index.ts'
import { EMPTY_CONSENT, consentBody, consentErrorKey, isConsentComplete } from '../utils/consent.ts'
import { ONBOARDING_FLAG_KEY } from '../utils/onboardingFlag.ts'
import { takeReturn } from '../utils/loginReturn.ts'

export default function ConsentPage({ onLogout, onAccountDeleted }: {
  onLogout: () => void
  onAccountDeleted: () => void
}) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const required = useConsentRequired()
  const [consent, setConsent] = useState(EMPTY_CONSENT)
  const [busy, setBusy] = useState(false)
  const [errorKey, setErrorKey] = useState('')
  const [deleteOpen, setDeleteOpen] = useState(false)

  // Set before the flag drops, because the redirect below renders as it does.
  const nextRef = useRef('/')

  if (!required) return <Navigate to={nextRef.current} replace />

  const canSubmit = isConsentComplete(consent) && !busy

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    if (!canSubmit) return
    setBusy(true)
    setErrorKey('')
    try {
      const user = await acceptConsent(consentBody(consent))
      // Drop the "failed" state of AI jobs that were refused before agreeing.
      reportJobs.reset()
      const stillRequired = user?.consent_required === true
      // A login that started on a public profile returns there.
      if (!stillRequired) nextRef.current = takeReturn() || '/'
      setConsentRequired(stillRequired)
    } catch (err: any) {
      if (err?.data?.detail === 'onboarding_required') {
        sessionStorage.setItem(ONBOARDING_FLAG_KEY, '1')
        nextRef.current = '/onboarding' // which takes the remembered path
        setConsentRequired(false)
        navigate('/onboarding', { replace: true })
        return
      }
      setErrorKey(consentErrorKey(err) || 'consent.failed')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className={styles.page} style={pageStyle}>
      <PageTopControls showPreferences />
      <PageLogoHeader style={{ position: 'absolute', top: 0, left: 0 }} />
      <main style={mainStyle}>
        <form onSubmit={handleSubmit} className={styles.cardIn} style={cardStyle}>
          <h1 style={titleStyle}>{t('consent.title')}</h1>
          <p style={reasonStyle}>{t('consent.reason')}</p>
          <ConsentFields value={consent} onChange={setConsent} disabled={busy} />
          <button type="submit" className={styles.cta} disabled={!canSubmit} style={inkPrimaryStyle(!canSubmit)}>
            {t('consent.submit')}
          </button>
          <p role="alert" style={errorStyle}>{errorKey ? t(errorKey) : ''}</p>
          <button type="button" className={styles.btn} style={{ ...inkGhostStyle(busy), minHeight: 44 }} onClick={onLogout} disabled={busy}>
            {t('auth.logout')}
          </button>
          <button type="button" style={deleteLinkStyle} onClick={() => setDeleteOpen(true)} disabled={busy}>
            {t('consent.deleteInstead')}
          </button>
        </form>
      </main>
      {deleteOpen && <DeleteAccountModal onClose={() => setDeleteOpen(false)} onDeleted={onAccountDeleted} />}
    </div>
  )
}

const pageStyle: CSSProperties = {
  height: 'var(--page-height)',
  overflowY: 'auto',
  display: 'flex',
  justifyContent: 'center',
  padding: '64px 16px 24px',
  boxSizing: 'border-box',
}

const mainStyle: CSSProperties = { width: '100%', maxWidth: 420, margin: 'auto 0' }

const cardStyle: CSSProperties = { ...paperFaceStyle({ radius: 20 }), padding: '32px 28px', gap: 10 }

const titleStyle: CSSProperties = {
  margin: 0,
  color: 'var(--color-text)',
  fontSize: 'var(--fs-title)',
  fontWeight: 700,
  letterSpacing: '-0.01em',
  wordBreak: 'keep-all',
}

const reasonStyle: CSSProperties = {
  margin: 0,
  color: 'var(--color-text-2)',
  fontSize: 'var(--fs-body)',
  lineHeight: 1.6,
  wordBreak: 'keep-all',
}

const errorStyle: CSSProperties = {
  margin: 0,
  minHeight: 18,
  color: 'var(--color-destructive)',
  fontSize: 'var(--fs-caption)',
  fontWeight: 500,
  textAlign: 'center',
}

const deleteLinkStyle: CSSProperties = {
  alignSelf: 'center',
  minHeight: 44,
  padding: '0 8px',
  border: 0,
  background: 'transparent',
  color: 'var(--color-text-muted)',
  fontFamily: 'inherit',
  fontSize: 'var(--fs-caption)',
  textDecoration: 'underline',
  cursor: 'pointer',
}
