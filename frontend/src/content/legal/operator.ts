import type { LegalLanguage } from './types.ts'

/**
 * Facts about the operator that only the operator can supply. Fill every null before
 * launch: while one is null, the page shows a "draft" notice and a marked blank.
 */
export const OPERATOR: Record<OperatorField, string | Record<LegalLanguage, string> | null> = {
  // No company yet: change it when one is registered.
  name: { ko: 'Archibe 팀(대표 김민석)', en: 'Archibe team (represented by 김민석)' },
  privacyOfficer: '김민석', // responsible for personal data
  contactEmail: 'help@archibe.app', // receives privacy requests
  effectiveDate: '2027-01-02',  // date the documents take effect, e.g. 2027-02-01
  tagServiceCountry: { ko: '미국', en: 'United States' }, // typesafe.ai/privacy, read 2027-01-02
}

export type OperatorField = 'name' | 'privacyOfficer' | 'contactEmail' | 'effectiveDate' | 'tagServiceCountry'

/** Version of the terms and the privacy policy. Must equal CONSENT_POLICY_VERSION in backend settings.py. */
export const POLICY_VERSION = '2.0'

export const isOperatorComplete = Object.values(OPERATOR).every(Boolean)

const BLANK: Record<LegalLanguage, Record<OperatorField, string>> = {
  ko: {
    name: '[운영자 이름: 출시 전 입력]',
    privacyOfficer: '[개인정보 보호책임자: 출시 전 입력]',
    contactEmail: '[문의 이메일: 출시 전 입력]',
    effectiveDate: '[시행일: 출시 전 입력]',
    tagServiceCountry: '[처리 국가: 출시 전 확인]',
  },
  en: {
    name: '[operator name: to be added before launch]',
    privacyOfficer: '[privacy officer: to be added before launch]',
    contactEmail: '[contact email: to be added before launch]',
    effectiveDate: '[effective date: to be added before launch]',
    tagServiceCountry: '[processing country: to be confirmed before launch]',
  },
}

export function operatorText(field: OperatorField, language: LegalLanguage): string {
  const value = OPERATOR[field]
  const text = typeof value === 'object' ? value?.[language] : value
  return text || BLANK[language][field]
}
