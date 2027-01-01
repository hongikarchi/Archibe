/** Pure parts of the consent forms (onboarding and /consent). */
import { POLICY_VERSION } from '../content/legal/operator.ts'

export interface ConsentValue {
  terms: boolean
  age: boolean
}

export const EMPTY_CONSENT: ConsentValue = { terms: false, age: false }

export function isConsentComplete(value: ConsentValue): boolean {
  return value.terms && value.age
}

/** The consent fields both endpoints require; call only once both boxes are checked. */
export function consentBody(value: ConsentValue) {
  return {
    consent_accepted: value.terms,
    age_confirmed: value.age,
    consent_policy_version: POLICY_VERSION,
  }
}

/** i18n key for a consent refusal the server named; null = not a consent error. */
export function consentErrorKey(err: any): string | null {
  const detail = err?.data?.detail
  if (detail === 'age_required') return 'consent.errorAge'
  if (detail === 'policy_outdated') return 'consent.errorOutdated'
  return null
}
