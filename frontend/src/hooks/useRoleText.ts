import { useEffect, useState } from 'react'
import { getRoles } from '../api/meta.ts'
import { useLanguage } from './useLanguage.ts'
import { roleText, type RoleOption } from '../utils/profileText.ts'

/** The role line of a user, with the role list loaded for localizing `onboarding_role`. */
export function useRoleText(user: { role?: string; onboarding_role?: string } | null | undefined): string {
  const { language } = useLanguage()
  const [roleOptions, setRoleOptions] = useState<RoleOption[]>([])
  useEffect(() => {
    let cancelled = false
    getRoles().then(list => { if (!cancelled) setRoleOptions(list) })
    return () => { cancelled = true }
  }, [])
  return roleText(user, roleOptions, language)
}
