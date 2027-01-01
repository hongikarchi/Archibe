/*
 * Where to go after a login that started on a public profile page. Only two
 * shapes of path are accepted, checked again on read: anything else in storage
 * must never steer the app.
 */
const KEY = 'archithon_login_return'
const ALLOWED = /^(\/user\/\d+|\/board\/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$/i

export function safeReturnPath(value: unknown): string | null {
  return typeof value === 'string' && ALLOWED.test(value) ? value : null
}

export function rememberReturn(path: string): void {
  try {
    if (safeReturnPath(path)) sessionStorage.setItem(KEY, path)
  } catch { /* storage blocked: login lands on the start page */ }
}

export function clearReturn(): void {
  try { sessionStorage.removeItem(KEY) } catch { /* storage blocked */ }
}

/** The remembered path (or null), removed by reading it. */
export function takeReturn(): string | null {
  try {
    const path = safeReturnPath(sessionStorage.getItem(KEY))
    sessionStorage.removeItem(KEY)
    return path
  } catch {
    return null
  }
}
