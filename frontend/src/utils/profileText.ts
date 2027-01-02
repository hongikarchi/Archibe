/*
 * The text lines of a person's identity, shared by the profile, the business card
 * and the logged-out profile page.
 */
import { TYPE_CODES } from '../constants/personalityTypes.ts'
import { splitTypeName } from './personality.ts'

export interface RoleOption { value: string; label_en?: string; label_ko?: string }

/**
 * Role display rule (SETTINGS-POLISH-1 §A.5): legacy free-text `role` if present;
 * else the localized `onboarding_role` label except 'other' (means nothing to
 * others); else nothing.
 */
export function roleText(
  user: { role?: string; onboarding_role?: string } | null | undefined,
  roleOptions: RoleOption[],
  language: string,
): string {
  if (user?.role) return user.role
  const code = user?.onboarding_role
  if (!code || code === 'other') return ''
  const opt = roleOptions.find(r => r.value === code)
  if (!opt) return ''
  return (language === 'ko' ? (opt.label_ko || opt.label_en) : (opt.label_en || opt.label_ko)) || ''
}

/** The personality type name in words; '' without a known type. */
export function typeTitle(typeCode: string | null | undefined, t: (key: string) => string): string {
  return typeCode && TYPE_CODES.includes(typeCode)
    ? splitTypeName(t(`personality.types.${typeCode}`)).title
    : ''
}
