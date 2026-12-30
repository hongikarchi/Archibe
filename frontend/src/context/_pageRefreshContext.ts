import { createContext } from 'react'

/** Soft refresh of the current page (top-bar button). Provided by MainLayout. */
export const PageRefreshContext = createContext<(() => void) | null>(null)
