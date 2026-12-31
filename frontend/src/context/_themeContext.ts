import { createContext } from 'react'

export type Theme = 'github-light' | 'github-dark' | 'ayu-light' | 'synthwave-84'

export interface ThemeContextValue {
  theme: Theme
  setTheme: (next: string) => void
  hydrate: (serverTheme: unknown) => void
}

/** Raw React context — consumed via hooks/useTheme.js, provided by context/ThemeContext.jsx */
export const ThemeContext = createContext<ThemeContextValue | null>(null)
