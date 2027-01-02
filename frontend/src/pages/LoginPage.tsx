/**
 * pages/LoginPage.jsx
 * Single-screen social login: Google (auth-code popup) or Kakao (redirect).
 * Accounts made earlier with ID + password sign in through a quiet fallback
 * form, then are asked to link Google (VerifyGateModal, reason 'old-id').
 * First-time users are sent to /onboarding by App.handleLogin
 * (user.onboarding_required) to pick their ID, affiliation and objective.
 *
 * Layout: fixed top bar, the arch and tagline centred in the free space, the
 * sign-in buttons and legal links at the bottom. The page scrolls when short.
 */

import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useLocation } from 'react-router-dom'
import styles from './LoginPage.module.css'
import form from '../components/AuthForm.module.css'
import btn from '../components/Button.module.css'
import Arch from '../components/Arch.tsx'
import PageLogoHeader from '../components/PageLogoHeader.tsx'
import * as api from '../api/client.ts'
import GoogleLoginButton from '../components/GoogleLoginButton.tsx'
import KakaoLoginButton from '../components/KakaoLoginButton.tsx'
import PageTopControls from '../components/PageTopControls.tsx'
import PasswordInput from '../components/PasswordInput.tsx'
import { hasGoogleLogin, idLoginErrorKey, shouldPromptGoogleLink, socialLoginErrorKey } from '../utils/loginFlow.ts'
import { useTranslation } from '../i18n/index.ts'
import { clearReturn } from '../utils/loginReturn.ts'

export default function LoginPage({ onLogin }) {
  const { t } = useTranslation()
  const location = useLocation()
  const callbackErrorKey = location.state?.errorKey // set by KakaoCallbackPage

  const [loading, setLoading] = useState(null)
  const [error, setError]     = useState<{ key?: string; params?: Record<string, unknown>; text?: string } | null>(callbackErrorKey ? { key: callbackErrorKey } : null)

  const [showIdForm, setShowIdForm] = useState(false)
  const [handle, setHandle]     = useState('')
  const [password, setPassword] = useState('')

  // Set by App right after an account deletion; shown once.
  const [deleted] = useState(() => sessionStorage.getItem('archithon_account_deleted') === '1')
  useEffect(() => { sessionStorage.removeItem('archithon_account_deleted') }, [])

  // A remembered "go back there" counts only when the public profile (or a failed
  // Kakao round trip) brought the person here.
  useEffect(() => {
    if (!location.state?.keepReturn && !location.state?.errorKey) clearReturn()
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  const googleConfigured = hasGoogleLogin(import.meta.env.VITE_GOOGLE_CLIENT_ID)
  const isBusy           = loading !== null
  const errorText        = error && (error.key ? t(error.key, error.params) : error.text)

  async function handleGoogleSuccess(codeResponse) {
    setLoading('google')
    setError(null)
    try {
      const user = await api.socialLogin('google', { code: codeResponse.code })
      onLogin(user)
    } catch (err) {
      const key = socialLoginErrorKey(err)
      const detail = err?.data?.detail || err?.message || 'Unknown error'
      setError(key ? { key } : { key: 'login.error.googleFailed', params: { detail } })
    } finally {
      setLoading(null)
    }
  }

  function handleGoogleError(errorResponse) {
    const detail = errorResponse?.error_description || errorResponse?.error || 'cancelled or failed'
    setError({ key: 'login.error.googleError', params: { detail } })
    setLoading(null)
  }

  function handleGoogleNonOAuthError(err) {
    if (err?.type === 'popup_closed') {
      setError(null)
    } else if (err?.type === 'popup_failed_to_open') {
      setError({ key: 'login.error.popupBlocked' })
    } else {
      setError({ key: 'login.error.loginStart' })
    }
    setLoading(null)
  }

  // Inside the ID form while it is open: above the buttons it would be far from the fields.
  const errorLine = <p role="alert" className={form.error}>{errorText || ''}</p>

  async function handleIdSubmit(e: FormEvent) {
    e.preventDefault()
    setLoading('id')
    setError(null)
    try {
      const user = await api.login(handle.trim(), password)
      onLogin(user)
      // onLogin has set the user and navigated by now (both before its first
      // await), so the globally mounted gate modal can show.
      if (googleConfigured && shouldPromptGoogleLink(user)) {
        window.dispatchEvent(new CustomEvent('archithon:verify-required', { detail: { reason: 'old-id' } }))
      }
    } catch (err) {
      setError({ key: idLoginErrorKey(err) })
    } finally {
      setLoading(null)
    }
  }

  async function handleDevClick() {
    setError(null)
    setLoading('dev')
    try {
      const secret = import.meta.env.VITE_DEV_LOGIN_SECRET
      if (!secret) throw new Error('VITE_DEV_LOGIN_SECRET not set in frontend/.env')
      const user = await api.devLogin(secret)
      onLogin(user)
    } catch (err) {
      setError({ key: 'login.error.devFailed', params: { detail: err.message } })
    } finally {
      setLoading(null)
    }
  }

  return (
    <div className={styles.page}>
      <PageLogoHeader fixed />
      <PageTopControls band showPreferences />
      <main className={`${form.enter} ${styles.main}`}>
        <section className={styles.section} aria-label={t('login.google')}>
          <div className={styles.hero}>
            <Arch size={116} onDark />
            <h1 className={styles.tagline}>{t('login.tagline')}</h1>
            {deleted && <p role="status" className={styles.deleted}>{t('accountDelete.done')}</p>}
          </div>

          <div className={styles.column}>
            {!showIdForm && errorLine}
            {googleConfigured && (
              <GoogleLoginButton
                onSuccess={handleGoogleSuccess}
                onError={handleGoogleError}
                onNonOAuthError={handleGoogleNonOAuthError}
                disabled={isBusy}
                loading={loading === 'google'}
                label={t('login.google')}
                className={btn.secondary}
              />
            )}
            <KakaoLoginButton disabled={isBusy} />
            <button
              type="button"
              className={form.textBtn}
              onClick={() => setShowIdForm(v => !v)}
              disabled={isBusy}
              aria-expanded={showIdForm}
            >
              {t('login.idToggle')}
            </button>

            {showIdForm && (
              <form onSubmit={handleIdSubmit} className={styles.column}>
                <label>
                  <span className={form.label}>{t('login.idLabel')}</span>
                  <input
                    type="text"
                    value={handle}
                    onChange={e => setHandle(e.target.value)}
                    autoComplete="username"
                    autoCapitalize="none"
                    spellCheck={false}
                    required
                    disabled={isBusy}
                    className={form.input}
                  />
                </label>
                <label>
                  <span className={form.label}>{t('login.passwordLabel')}</span>
                  <PasswordInput
                    value={password}
                    onChange={e => setPassword(e.target.value)}
                    autoComplete="current-password"
                    required
                    disabled={isBusy}
                    className={form.input}
                  />
                </label>
                {errorLine}
                <button type="submit" className={btn.cta} disabled={isBusy}>
                  {t('login.idSubmit')}
                </button>
              </form>
            )}

            {import.meta.env.DEV && (
              <button
                type="button"
                className={form.textBtn}
                onClick={handleDevClick}
                disabled={isBusy}
              >
                {t('login.dev.button')}
              </button>
            )}
          </div>
        </section>

        <nav className={styles.legal}>
          <Link to="/terms">{t('legal.terms')}</Link>
          <span aria-hidden="true">·</span>
          <Link to="/privacy">{t('legal.privacy')}</Link>
        </nav>
      </main>
    </div>
  )
}
