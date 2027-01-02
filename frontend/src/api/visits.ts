/**
 * api/visits.ts — from which social channel did this visit come (#669).
 *
 * The browser remembers the channel of the link that opened the tab and tells the
 * server each step (visit, login, report, follow) once. The server only adds to a
 * total per day and channel: nothing here says who it was.
 *
 * A "visit" is one tab, so the state lives in sessionStorage. Counting is worth
 * less than the page: nothing here throws, is awaited or retried, and it is not
 * callApi, which would send the token and log the person out on a 401.
 */
import { BASE } from './core.ts'

const SOURCES = ['instagram', 'youtube', 'x', 'threads', 'tistory']

export type VisitStep = 'visit' | 'login' | 'report' | 'follow'

interface VisitState { source: string, sent: VisitStep[], off?: true }

const STATE_KEY = 'archithon_visit'
const ADMIN_KEY = 'archithon_admin_browser'

/** The listed channel named by utm_source, else 'unknown'. The raw value goes nowhere. */
export function sourceFrom(search: string): string {
  const value = new URLSearchParams(search).get('utm_source')?.trim().toLowerCase()
  return value && SOURCES.includes(value) ? value : 'unknown'
}

function read(): VisitState | null {
  const raw = sessionStorage.getItem(STATE_KEY)
  return raw ? JSON.parse(raw) : null
}

function write(state: VisitState) {
  sessionStorage.setItem(STATE_KEY, JSON.stringify(state))
}

// 404 = counting is switched off on the server: this visit sends nothing more.
function switchOff() {
  const state = read()
  if (state) write({ ...state, off: true })
}

function send(source: string, step: VisitStep) {
  fetch(`${BASE}/visits/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ source, step }),
    credentials: 'omit',
    keepalive: true,
    priority: 'low',
  })
    .then(res => { if (res.status === 404) switchOff() })
    .catch(() => {})
}

export function countStep(step: VisitStep) {
  try {
    const state = read()
    if (!state || state.off || state.sent.includes(step) || localStorage.getItem(ADMIN_KEY)) return
    // Marked before sending: never twice, and a lost request stays lost.
    write({ ...state, sent: [...state.sent, step] })
    send(state.source, step)
  } catch { /* no storage or no fetch: count nothing */ }
}

/** Once per tab: a reload or a return from a login page keeps the first source. */
export function startVisit(search?: string) {
  try {
    if (read()) return
    write({ source: sourceFrom(search ?? window.location.search), sent: [] })
    countStep('visit')
  } catch { /* count nothing */ }
}

/** Our own browsers are left out from the first admin sign-in on. */
export function countSignIn(isAdmin: boolean) {
  if (!isAdmin) return countStep('login')
  try {
    localStorage.setItem(ADMIN_KEY, '1')
  } catch { /* count nothing */ }
}
