/**
 * /consent — an account made before the current terms agrees to them here.
 * ProtectedRoute holds such a user on this page; the other ways out are logging
 * out and deleting the account.
 */
import { useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { Navigate, useNavigate } from 'react-router-dom'
import btn from '../components/Button.module.css'
import form from '../components/AuthForm.module.css'
import { acceptConsent } from '../api/auth.ts'
import ConsentFields from '../components/ConsentFields.tsx'
import DeleteAccountModal from '../components/DeleteAccountModal.tsx'
import PageLogoHeader from '../components/PageLogoHeader.tsx'
import PageTopControls from '../components/PageTopControls.tsx'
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
    <div className={form.page}>
      <PageTopControls band onTint showPreferences />
      <PageLogoHeader fixed />
      <main>
        <form onSubmit={handleSubmit} className={`${form.card} ${form.enter}`}>
          <h1 className={form.title}>{t('consent.title')}</h1>
          <p className={form.subtitle}>{t('consent.reason')}</p>
          <ConsentFields value={consent} onChange={setConsent} disabled={busy} />
          <button type="submit" className={`${btn.cta} ${form.submit}`} disabled={!canSubmit}>
            {t('consent.submit')}
          </button>
          <p role="alert" className={form.error}>{errorKey ? t(errorKey) : ''}</p>
          <button type="button" className={form.textBtn} onClick={onLogout} disabled={busy}>
            {t('auth.logout')}
          </button>
          <button type="button" className={form.deleteLink} onClick={() => setDeleteOpen(true)} disabled={busy}>
            {t('consent.deleteInstead')}
          </button>
        </form>
      </main>
      {deleteOpen && <DeleteAccountModal onClose={() => setDeleteOpen(false)} onDeleted={onAccountDeleted} />}
    </div>
  )
}
