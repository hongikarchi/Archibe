/** Pure parts of account deletion (components/DeleteAccountModal, App). */

/** Device preferences that are not about the person and survive a deletion. */
const KEPT_KEYS = ['archithon_language', 'archithon_theme', 'archithon_font']

/** localStorage keys to remove once the account is gone. */
export function localKeysToPurge(keys: string[]): string[] {
  return keys.filter(k => (k.startsWith('archithon_') || k === '__debugMode') && !KEPT_KEYS.includes(k))
}

export function deleteConfirmWord(language: string): string {
  return language === 'en' ? 'DELETE' : '탈퇴'
}

export function isDeleteReady({ typed, language, needsPassword, password }: {
  typed: string, language: string, needsPassword: boolean, password: string,
}): boolean {
  return typed.trim().normalize('NFC') === deleteConfirmWord(language) && (!needsPassword || password.length > 0)
}

export function deleteErrorKey(err: any): string {
  const detail = err?.data?.detail
  if (detail === 'password_invalid') return 'accountDelete.errorPassword'
  if (detail === 'admin_account') return 'accountDelete.errorAdmin'
  if (err?.status === 429) return 'accountDelete.errorTooMany'
  return 'accountDelete.errorFailed'
}
