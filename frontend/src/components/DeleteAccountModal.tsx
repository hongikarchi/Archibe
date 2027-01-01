import { useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import Modal from './Modal.tsx'
import PasswordInput from './PasswordInput.tsx'
import { deleteAccount, getMe } from '../api/auth.ts'
import { useTranslation } from '../i18n/index.ts'
import { deleteConfirmWord, deleteErrorKey, isDeleteReady } from '../utils/accountDelete.ts'
import btn from './Button.module.css'
import w from './Window.module.css'
import styles from './DeleteAccountModal.module.css'

/** Sheet for POST /auth/account/delete/ (settings and /consent). */
export default function DeleteAccountModal({ onClose, onDeleted }: {
  onClose: () => void
  onDeleted: () => void
}) {
  const { t, language } = useTranslation()
  const [needsPassword, setNeedsPassword] = useState(false)
  const [typed, setTyped] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [errorKey, setErrorKey] = useState('')

  useEffect(() => {
    let cancelled = false
    // If this fails the server still asks: password_invalid reveals the field.
    getMe().then(me => { if (!cancelled && me?.has_password) setNeedsPassword(true) }).catch(() => {})
    return () => { cancelled = true }
  }, [])

  const ready = isDeleteReady({ typed, language, needsPassword, password })

  async function handleSubmit(e: FormEvent) {
    e.preventDefault()
    if (!ready || busy) return
    setBusy(true)
    setErrorKey('')
    try {
      await deleteAccount(needsPassword ? password : undefined)
      onDeleted()
    } catch (err: any) {
      if (err?.data?.detail === 'password_invalid') setNeedsPassword(true)
      setErrorKey(deleteErrorKey(err))
      setBusy(false)
    }
  }

  return (
    <Modal open onClose={busy ? () => {} : onClose} title={t('accountDelete.title')} closeLabel={t('modalB3.close')} zIndex={1000} portal>
      <form onSubmit={handleSubmit} className={styles.form}>
        <p className={styles.heading}>{t('accountDelete.deletedTitle')}</p>
        <p className={styles.text}>{t('accountDelete.deletedBody')}</p>
        <p className={styles.heading}>{t('accountDelete.keptTitle')}</p>
        <ul className={styles.text}>
          <li>{t('accountDelete.keptMessages')}</li>
          <li>{t('accountDelete.keptReports')}</li>
          <li>{t('accountDelete.keptBackups')}</li>
        </ul>
        <p className={styles.warning}>{t('accountDelete.irreversible')}</p>

        <label className={styles.field}>
          <span className={w.label}>{t('accountDelete.typeWord', { word: deleteConfirmWord(language) })}</span>
          <input
            type="text"
            className={w.input}
            value={typed}
            onChange={e => setTyped(e.target.value)}
            autoComplete="off"
            autoCapitalize="off"
            spellCheck={false}
            disabled={busy}
          />
        </label>
        {needsPassword && (
          <label className={styles.field}>
            <span className={w.label}>{t('account.currentPassword')}</span>
            <PasswordInput
              value={password}
              onChange={e => setPassword(e.target.value)}
              autoComplete="current-password"
              className={w.input}
              disabled={busy}
            />
          </label>
        )}

        {errorKey && <p className={styles.warning} role="alert">{t(errorKey)}</p>}

        <button type="submit" className={`${btn.destructive} ${styles.submit}`} disabled={!ready || busy}>
          {busy ? t('accountDelete.deleting') : t('accountDelete.confirm')}
        </button>
      </form>
    </Modal>
  )
}
