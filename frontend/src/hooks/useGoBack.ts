import { useLocation, useNavigate, type NavigateFunction } from 'react-router-dom'

/**
 * useGoBack — handler for a page's back button. Goes to the previous screen of
 * the app; a page opened directly by its address has none, so it goes to
 * `fallback` instead.
 */
export function useGoBack(fallback: string): () => void {
  const navigate = useNavigate()
  const { key } = useLocation()
  return () => goBack(navigate, fallback, key, window.history.state?.idx)
}

/**
 * `locationKey` is 'default' only until the first screen is replaced (a redirect,
 * or the fallback below), so the router's own position in the tab's history
 * (`idx`, 0 = first screen) is checked too: /settings/account -> /settings ->
 * /user/me must not leave the app on the second step.
 */
export function goBack(navigate: NavigateFunction, fallback: string, locationKey: string, historyIndex?: number) {
  if (locationKey !== 'default' && historyIndex !== 0) navigate(-1)
  else navigate(fallback, { replace: true })
}
