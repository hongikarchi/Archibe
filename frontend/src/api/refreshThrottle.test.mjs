/**
 * api/refreshThrottle.test.mjs
 * A throttled token refresh (429) keeps the person signed in; a refused one (401) signs out.
 */
import { test, beforeEach } from 'node:test'
import assert from 'node:assert/strict'

const store = new Map()
let events
let refreshStatus
let refreshCalls

globalThis.window = { dispatchEvent: e => events.push(e.type) }
globalThis.localStorage = {
  getItem: k => store.get(k) ?? null,
  setItem: (k, v) => store.set(k, v),
  removeItem: k => store.delete(k),
}
globalThis.fetch = async (url) => {
  if (!String(url).endsWith('/auth/token/refresh/')) {
    return new Response('{}', { status: store.get('archithon_access') === 'new' ? 200 : 401 })
  }
  refreshCalls += 1
  if (refreshStatus === 200) return Response.json({ access: 'new', refresh: 'r2' })
  return Response.json({ detail: 'no' }, { status: refreshStatus, headers: { 'Retry-After': '30' } })
}

const { callApi, setTokens, getToken } = await import('./core.ts')

beforeEach(() => {
  events = []
  refreshCalls = 0
  setTokens('old', 'r1')
})

test('429: still signed in, every waiting call fails with 429, the next one refreshes', async () => {
  refreshStatus = 429
  const results = await Promise.allSettled([callApi('GET', '/a/'), callApi('GET', '/b/')])
  assert.deepEqual(results.map(r => [r.reason?.status, r.reason?.retryAfter]), [[429, 30], [429, 30]])
  assert.equal(refreshCalls, 1)
  assert.equal(getToken(), 'old')
  assert.equal(store.get('archithon_refresh'), 'r1')
  assert.deepEqual(events, [])

  refreshStatus = 200
  await callApi('GET', '/a/')
  assert.equal(getToken(), 'new')
})

test('401: signed out', async () => {
  refreshStatus = 401
  await assert.rejects(callApi('GET', '/a/'), { status: 401 })
  assert.equal(getToken(), null)
  assert.deepEqual(events, ['archithon:session-expired'])
})
