/**
 * components/VerifyGateModal.jsx
 * Shown when a guest user tries to create a 4th board (board_limit_reached).
 * Terminal-aesthetic copy matches the LoginPage wizard.
 * On Google verify success → links email (POST /auth/link-email/) → flips
 * is_guest=False → re-fetches /auth/me/ → calls onPromoted(freshUser, false)
 * → closes modal.
 *
 * Mounted globally in App.jsx. Listens for 'archithon:verify-required' event.
 * Also opened after an ID + password login with no linked provider (reason
 * 'old-id', dispatched by LoginPage).
 *
 * Verify flow: uses useGoogleEmailVerify (same as AccountScreen "구글로 이메일 인증").
 * To change the verify logic, edit src/hooks/useGoogleEmailVerify.js — NOT this file.
 *
 * A sheet (DESIGN.md §8.10); zIndex 10100 keeps it above the sheet that
 * triggered it (SaveBoardModal).
 */

import { hasGoogleLogin } from '../utils/loginFlow.ts'
import { useGoogleEmailVerify } from '../hooks/useGoogleEmailVerify.ts'
import { useTranslation } from '../i18n/index.ts'
import GoogleVerifyButton from './GoogleVerifyButton.tsx'
import Modal from './Modal.tsx'
import btn from './Button.module.css'
import w from './Window.module.css'

// Copy per gate reason; anything not listed is the board-limit gate.
const DEFAULT_COPY = { title: 'auth.gateTitle', body: 'auth.gateBody', button: 'auth.gateVerifyBtn' }
const REASON_COPY: Record<string, typeof DEFAULT_COPY> = {
  messaging: { title: 'auth.gateMessagingTitle', body: 'auth.gateMessagingBody', button: 'auth.gateVerifyBtn' },
  guest_not_allowed: { title: 'auth.gateLinkedTitle', body: 'auth.gateLinkedBody', button: 'auth.gateOldIdBtn' },
  'old-id': { title: 'auth.gateOldIdTitle', body: 'auth.gateOldIdBody', button: 'auth.gateOldIdBtn' },
}

interface VerifyGateModalProps {
  onClose: () => void
  onPromoted: (freshUser: any, merged: boolean) => void // TODO(ts): user shape lives in App state
  reason?: string | null
}

export default function VerifyGateModal({ onClose, onPromoted, reason = null }: VerifyGateModalProps) {
  const googleConfigured = hasGoogleLogin(import.meta.env.VITE_GOOGLE_CLIENT_ID)
  const { t } = useTranslation()
  // The board-limit copy would be wrong for the other reasons.
  const copy = REASON_COPY[reason ?? ''] ?? DEFAULT_COPY

  // useGoogleLogin is NOT called here — it lives inside GoogleVerifyButton,
  // which is only rendered when googleConfigured === true (inside GoogleOAuthProvider).

  // Shared verify hook — identical flow to AccountScreen "구글로 이메일 인증".
  // onVerified: guest is now verified (is_guest=false). Pass freshUser to
  // onPromoted so App.jsx can re-sync state, then close the modal.
  const {
    loading,
    error,
    onSuccess: handleVerifySuccess,
    onError: handleVerifyError,
    onNonOAuthError: handleVerifyNonOAuthError,
  } = useGoogleEmailVerify({
    onVerified: (freshUser) => {
      // link-email does NOT merge accounts (no token swap, no merged flag).
      // Treat as in-place promote: merged=false, pass the fresh user object.
      onPromoted(freshUser, false)
      onClose()
    },
  })

  return (
    <Modal
      open
      portal
      onClose={onClose}
      title={t(copy.title)}
      zIndex={10100}
      closeLabel={t('auth.gateCancelAria')}
    >
      <p className={w.text}>{t(copy.body)}</p>

      {error && (
        <p className={w.error} role="alert">
          {t(error.key, error.params)}
          {reason === 'old-id' && error.key === 'auth.verifyAlreadyLinked' && ` ${t('auth.oldIdStillWorks')}`}
        </p>
      )}

      <div className={w.stack}>
        {/* GoogleVerifyButton conditionally rendered so hook stays inside GoogleOAuthProvider */}
        {googleConfigured ? (
          <GoogleVerifyButton
            onSuccess={handleVerifySuccess}
            onError={handleVerifyError}
            onNonOAuthError={handleVerifyNonOAuthError}
            disabled={loading}
            loading={loading}
            label={t(copy.button)}
          />
        ) : (
          <p className={w.hint}>{t('auth.gateGoogleUnavailable')}</p>
        )}

        <button
          type="button"
          className={btn.secondary}
          onClick={onClose}
          disabled={loading}
        >
          {t('auth.gateLater')}
        </button>
      </div>

      {/* Legal footer */}
      <p className={w.hint} style={{ marginTop: 16 }}>{t('auth.gateFooter')}</p>
    </Modal>
  )
}
