/**
 * Facts about the operator that only the operator can supply. Fill every null before
 * launch: while one is null, the page shows a "draft" notice and a marked blank.
 */
export const OPERATOR: Record<OperatorField, string | null> = {
  name: null,             // legal name of the person or company that runs Archibe
  privacyOfficer: null,   // name (or department) responsible for personal data
  contactEmail: null,     // address that receives privacy requests
  effectiveDate: null,    // date the documents take effect, e.g. 2027-02-01
  tagServiceCountry: null, // country where TypeSafe AI processes the search text
}

export type OperatorField = 'name' | 'privacyOfficer' | 'contactEmail' | 'effectiveDate' | 'tagServiceCountry'

/** Version of the terms and the privacy policy. Must equal CONSENT_POLICY_VERSION in backend settings.py. */
export const POLICY_VERSION = '2.0'

export const isOperatorComplete = Object.values(OPERATOR).every(Boolean)

const BLANK: Record<'ko' | 'en', Record<OperatorField, string>> = {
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

export function operatorText(field: OperatorField, language: 'ko' | 'en'): string {
  return OPERATOR[field] || BLANK[language][field]
}
