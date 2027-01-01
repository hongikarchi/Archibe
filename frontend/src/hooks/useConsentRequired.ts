/**
 * useConsentRequired — "this account still has to agree to the current terms"
 * (`consent_required` on the login payload and GET /auth/me/). Kept in
 * sessionStorage like the onboarding flag, so ProtectedRoute holds it across a
 * reload; a small store so App re-renders when a late /auth/me/ answer sets it.
 */
import { useSyncExternalStore } from 'react'

const KEY = 'archithon_consent_required'
const listeners = new Set<() => void>()

export function isConsentPending(): boolean {
  return sessionStorage.getItem(KEY) === '1'
}

export function setConsentRequired(required: boolean) {
  if (isConsentPending() === required) return
  if (required) sessionStorage.setItem(KEY, '1')
  else sessionStorage.removeItem(KEY)
  listeners.forEach(fn => fn())
}

function subscribe(fn: () => void) {
  listeners.add(fn)
  return () => listeners.delete(fn)
}

export function useConsentRequired(): boolean {
  return useSyncExternalStore(subscribe, isConsentPending, isConsentPending)
}
