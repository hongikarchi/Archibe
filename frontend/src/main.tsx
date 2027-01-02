import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { GoogleOAuthProvider } from '@react-oauth/google'
import { BrowserRouter } from 'react-router-dom'
import './tokens.css'
import './index.css'
import { ThemeProvider } from './context/ThemeContext.tsx'
import { LanguageProvider } from './context/LanguageContext.tsx'
import App from './App.tsx'
import { startVisit } from './api/visits.ts'

const clientId = import.meta.env.VITE_GOOGLE_CLIENT_ID

// Conditional provider mount — if VITE_GOOGLE_CLIENT_ID is empty or unset,
// render App directly (no GoogleOAuthProvider wrapper, no literal fallback string).
// If set, wrap with GoogleOAuthProvider so @react-oauth/google hooks work.
const tree = (
  <StrictMode>
    <BrowserRouter>
      <ThemeProvider>
        <LanguageProvider>
          <App />
        </LanguageProvider>
      </ThemeProvider>
    </BrowserRouter>
  </StrictMode>
)

// Before the first render: the router's first redirect ('/' -> '/login') drops the
// query. The address is left as it is: that redirect removes utm_source anyway,
// in-app share links are made after it, and a page that stays (public profile)
// must keep it for 'open in browser'.
startVisit()

createRoot(document.getElementById('root')!).render(
  clientId
    ? <GoogleOAuthProvider clientId={clientId}>{tree}</GoogleOAuthProvider>
    : tree
)
