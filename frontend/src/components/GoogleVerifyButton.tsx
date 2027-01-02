/**
 * components/GoogleVerifyButton.jsx
 * Thin wrapper that calls useGoogleLogin inside a GoogleOAuthProvider-guarded tree.
 * ONLY mount this component when googleConfigured === true (parent's responsibility).
 * Encapsulates the hook so VerifyGateModal never calls useGoogleLogin unconditionally.
 */

import { useGoogleLogin } from '@react-oauth/google'
import type { ReactNode } from 'react'
import type { UseGoogleLoginOptionsAuthCodeFlow } from '@react-oauth/google'
import { useTranslation } from '../i18n/index.ts'
import { inAppBrowser } from '../utils/inAppBrowser.ts'
import OpenInBrowser from './OpenInBrowser.tsx'
import btn from './Button.module.css'
import w from './Window.module.css'

/**
 * Props:
 *   onSuccess       (codeResponse) => void
 *   onError         (errorResponse) => void
 *   onNonOAuthError (err) => void
 *   disabled        bool
 *   loading         bool
 *   label           string — button text (default: t('auth.verifyWithGoogle'))
 *   renderTrigger   ({ onClick, loading, disabled }) => node — optional custom trigger;
 *                   replaces the default button (the hook stays inside this component)
 */
interface GoogleVerifyButtonProps {
  onSuccess?: UseGoogleLoginOptionsAuthCodeFlow['onSuccess']
  onError?: UseGoogleLoginOptionsAuthCodeFlow['onError']
  onNonOAuthError?: UseGoogleLoginOptionsAuthCodeFlow['onNonOAuthError']
  disabled?: boolean
  loading?: boolean
  label?: string
  renderTrigger?: (args: { onClick: () => void; loading: boolean; disabled: boolean }) => ReactNode
}

export default function GoogleVerifyButton({ onSuccess, onError, onNonOAuthError, disabled, loading, label, renderTrigger }: GoogleVerifyButtonProps) {
  const { t } = useTranslation()
  const googleLogin = useGoogleLogin({
    flow: 'auth-code',
    onSuccess,
    onError,
    onNonOAuthError,
  })

  const inApp = inAppBrowser(navigator.userAgent)

  if (renderTrigger) {
    // In an app's own browser the trigger opens the gate sheet, which shows the notice.
    const onClick = inApp
      ? () => window.dispatchEvent(new CustomEvent('archithon:verify-required', { detail: { reason: 'old-id' } }))
      : () => googleLogin()
    return renderTrigger({ onClick, loading: !!loading, disabled: !!disabled })
  }

  if (inApp) return <OpenInBrowser inApp={inApp} linking />

  return (
    <button type="button" className={btn.cta} onClick={() => googleLogin()} disabled={disabled}>
      {loading ? (
        <span className={w.spinner} aria-hidden="true" />
      ) : (
        <svg width="18" height="18" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true">
          <path d="M12 10.2v3.9h5.5c-.2 1.3-1.6 3.8-5.5 3.8a6 6 0 1 1 0-12c1.9 0 3.1.8 3.8 1.5l2.6-2.5A9.6 9.6 0 1 0 12 21.6c5.5 0 9.2-3.9 9.2-9.4 0-.7-.1-1.3-.2-2H12z" />
        </svg>
      )}
      {loading ? t('auth.verifying') : (label || t('auth.verifyWithGoogle'))}
    </button>
  )
}
