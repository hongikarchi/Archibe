import { useState, useEffect } from 'react'
import type { ReactNode } from 'react'
import { ThemeContext } from './_themeContext.ts'
import type { Theme } from './_themeContext.ts'
import { getToken } from '../api/core.ts'
import { updateMyProfile } from '../api/profiles.ts'

const VALID_THEMES: Theme[] = ['github-light', 'github-dark', 'ayu-light', 'synthwave-84']

/**
 * Migrate legacy theme keys stored before the design-system redesign:
 *   'dark'  → 'github-dark'
 *   'light' → 'github-light'
 *   unknown → 'github-light'
 */
function migrateTheme(raw: unknown): Theme {
  if (raw === 'dark') return 'github-dark'
  if (raw === 'light') return 'github-light'
  if (VALID_THEMES.includes(raw as Theme)) return raw as Theme
  return 'github-light'
}

export function ThemeProvider({ children }: { children?: ReactNode }) {
  const [theme, setThemeState] = useState<Theme>(() => {
    const raw = localStorage.getItem('archithon_theme')
    return migrateTheme(raw)
  })

  // Apply theme attribute + persist
  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme)
    localStorage.setItem('archithon_theme', theme)
  }, [theme])

  // The font choice is gone; drop what older versions stored.
  useEffect(() => {
    localStorage.removeItem('archithon_font')
  }, [])

  function setTheme(next: string) {
    if (!VALID_THEMES.includes(next as Theme)) return
    setThemeState(next as Theme)
    if (getToken()) updateMyProfile({ theme: next }).catch(() => {})
  }

  // Apply server-side theme on login (cross-device sync).
  // Does NOT PATCH back — server is the source of truth here.
  function hydrate(serverTheme: unknown) {
    setThemeState(migrateTheme(serverTheme))
  }

  return (
    <ThemeContext.Provider value={{ theme, setTheme, hydrate }}>
      {children}
    </ThemeContext.Provider>
  )
}

