/**
 * api/auth.js
 * Authentication: social login, promote, dev login, logout.
 */

import { callApi, clearTokens, getToken, setTokens, holdSessionExpiry, _fetchWithTimeout, BASE } from './core.ts'

/**
 * Exchange a provider auth code for a backend JWT.
 * provider: 'google' | 'kakao'
 * body: { code } (google) | { code, redirect_uri } (kakao)
 * Returns: user object (tokens are stored).
 */
export async function socialLogin(provider: string, body: Record<string, unknown>) {
  clearTokens()  // Remove stale tokens so callApi doesn't send an invalid Authorization header
  const data = await callApi('POST', `/auth/social/${provider}/`, body, false)
  setTokens(data.access, data.refresh)
  return data.user
}

/**
 * Complete first-login onboarding (authenticated).
 * payload: { handle, affiliation, onboarding_role, consent_accepted: true, age_confirmed: true, consent_policy_version }
 * Returns: updated user object (onboarding_required: false).
 */
export async function completeOnboarding(payload) {
  return await callApi('POST', '/auth/onboarding/', payload)
}

/** Agree to the current terms (accounts made before them). Returns the updated user. */
export async function acceptConsent(payload: { consent_accepted: boolean, age_confirmed: boolean, consent_policy_version: string }) {
  return await callApi('POST', '/auth/consent/', payload)
}

const DELETE_TIMEOUT_MS = 30000

/**
 * Whether the server no longer knows this account: /auth/me/ answers 401 and the
 * refresh token is refused too (a live account with an expired token passes).
 * Plain fetches, so a network failure is never read as "deleted".
 */
async function accountIsGone(): Promise<boolean> {
  try {
    const me = await _fetchWithTimeout(`${BASE}/auth/me/`, { headers: { Authorization: `Bearer ${getToken()}` } })
    if (me.status !== 401) return false
    const refresh = localStorage.getItem('archithon_refresh')
    const res = await _fetchWithTimeout(`${BASE}/auth/token/refresh/`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ refresh }),
    })
    if (res.ok) {
      const data = await res.json()
      setTokens(data.access, data.refresh || refresh!)
      return false
    }
    return res.status === 401
  } catch {
    return false
  }
}

/**
 * Delete the account for good. The server answers 204; the caller clears local
 * state. A lost answer (timeout, network) or a 401 is checked against the server
 * before it counts as a failure.
 */
export async function deleteAccount(currentPassword?: string) {
  const release = holdSessionExpiry()
  let deleted = false
  try {
    await callApi('POST', '/auth/account/delete/', {
      confirm: true,
      ...(currentPassword ? { current_password: currentPassword } : {}),
    }, true, DELETE_TIMEOUT_MS)
    deleted = true
  } catch (err: any) {
    if (err?.status && err.status !== 401) throw err
    deleted = await accountIsGone()
    if (!deleted) throw err
  } finally {
    release(deleted)
  }
}

/**
 * Promote a guest account to a verified account via Google OAuth.
 * Must be called with a valid guest JWT already in localStorage.
 *
 * Body sent: { code } — the Google authorization code from the OAuth auth-code flow.
 * The 'provider' field defaults to 'google' on the backend; no need to send it.
 *
 * Returns: { access, refresh, user, promoted: true, merged: bool }
 *   merged: true  → guest deleted, tokens now belong to the existing verified account.
 *   merged: false → guest user in-place promoted (user_id preserved, is_guest: false).
 *
 * Error cases:
 *   400 + detail:'not_a_guest' → the account is already promoted (e.g. another tab
 *                                 completed the flow). Caller should treat as success.
 */
export async function promoteAccount(code: string) {
  // callApi automatically attaches the current access token as Authorization header
  const data = await callApi('POST', '/auth/promote/', { code }, false)
  // Swap to the new tokens issued for the (now-verified) user
  setTokens(data.access, data.refresh)
  return data
}

export async function devLogin(secret: string) {
  const res = await _fetchWithTimeout(`${BASE}/auth/dev-login/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ secret }),
  })
  if (!res.ok) throw new Error(`Dev login failed: ${res.status}`)
  const data = await res.json()
  setTokens(data.access, data.refresh)
  return data.user
}

export async function logout(refreshToken?: string | null) {
  try {
    await callApi('POST', '/auth/logout/', { refresh: refreshToken }, false)
  } catch (err) {
    console.error('[api/client] logout error (ignoring):', err)
  }
  clearTokens()
}

/**
 * Fetch the authenticated user's own profile (includes notifications, handle, etc.).
 * Returns the same UserSerializer shape as the login response.
 */
export async function getMe() {
  return await callApi('GET', '/auth/me/')
}

/**
 * Log in with handle + password.
 * Returns: user object (same shape as socialLogin).
 */
export async function login(handle: string, password: string) {
  clearTokens()
  const data = await callApi('POST', '/auth/login/', { handle, password }, false)
  setTokens(data.access, data.refresh)
  return data.user
}

/**
 * Register a new account with unified ID + password.
 * payload: {
 *   id: string,                  -- unified ID (= handle = display_name)
 *   password: string,
 *   affiliation?: string,
 *   onboarding_role?: string,
 *   consent_accepted: true,
 *   consent_policy_version: string,
 * }
 * Returns: user object. Created account has is_guest=True (unverified).
 */
export async function register(payload) {
  clearTokens()
  const data = await callApi('POST', '/auth/register/', payload, false)
  setTokens(data.access, data.refresh)
  return data.user
}

/**
 * Check availability of a unified ID (handle).
 * GET /auth/check-handle/?id=<value>
 * Returns: { available: bool, reason: string|null }
 * Rate-limited 20/min. No auth required.
 */
export async function checkHandle(value: string) {
  const encoded = encodeURIComponent(value.normalize('NFC'))
  return await callApi('GET', `/auth/check-handle/?id=${encoded}`, null, false)
}

/**
 * Set or change password (authenticated).
 * On success, the backend issues a NEW token pair (old sessions blacklisted).
 * ⚠️ MUST replace stored tokens from this response, else next refresh = silent logout.
 * Returns: user object.
 */
export async function setPassword(password: string, currentPassword?: string | null) {
  const body: { password: string, current_password?: string | null } = { password }
  if (currentPassword !== undefined && currentPassword !== null) {
    body.current_password = currentPassword
  }
  const data = await callApi('POST', '/auth/set-password/', body)
  // Token swap is mandatory — backend blacklists old refresh tokens.
  setTokens(data.access, data.refresh)
  return data.user
}

/**
 * Link a Google account to the current user (email verification).
 * provider: 'google', code: authorization code from auth-code flow.
 * Returns: UserSerializer object (no token pair — user stays logged in).
 */
export async function linkEmail(code: string) {
  return await callApi('POST', '/auth/link-email/', { provider: 'google', code })
}
