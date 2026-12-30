/** api/accountDelete.test.mjs — node --test src/api/accountDelete.test.mjs */
import test from 'node:test'
import assert from 'node:assert/strict'
import { callApi } from './core.ts'
import { deleteAccount } from './auth.ts'

const store = new Map()
globalThis.localStorage = {
  getItem: k => store.get(k) ?? null,
  setItem: (k, v) => { store.set(k, String(v)) },
  removeItem: k => { store.delete(k) },
}
let events = []
globalThis.window = { dispatchEvent: e => { events.push(e.type) } }

const json = (status, body = {}) => new Response(status === 204 ? null : JSON.stringify(body), { status })
let calls = []
function server(routes) {
  store.clear()
  store.set('archithon_access', 'a')
  store.set('archithon_refresh', 'r')
  events = []
  calls = []
  globalThis.fetch = async url => {
    const path = String(url).replace(/^.*\/api\/v1/, '')
    calls.push(path)
    return routes[path]()
  }
}
const timeout = () => { throw new TypeError('network') }

test('a poll that gets 401 while the delete is in flight does not log out', async () => {
  let answer
  server({
    '/auth/account/delete/': () => new Promise(resolve => { answer = resolve }),
    '/poll/': () => json(401),
    '/auth/token/refresh/': () => json(401),
  })
  const deleting = deleteAccount()
  await assert.rejects(callApi('GET', '/poll/'), { status: 401 })
  assert.deepEqual(events, [])
  assert.equal(store.get('archithon_access'), 'a')
  answer(json(204))
  await deleting
  assert.deepEqual(events, [])
})

test('the held expiry is acted on when the delete fails and the account stays', async () => {
  let answer
  server({
    '/auth/account/delete/': () => new Promise(resolve => { answer = resolve }),
    '/poll/': () => json(401),
    '/auth/token/refresh/': () => json(401),
  })
  const deleting = deleteAccount('pw')
  await assert.rejects(callApi('GET', '/poll/'), { status: 401 })
  answer(json(400, { detail: 'password_invalid' }))
  await assert.rejects(deleting, { status: 400 })
  assert.deepEqual(events, ['archithon:session-expired'])
})

test('a timed-out delete succeeds when the server no longer knows the account', async () => {
  server({
    '/auth/account/delete/': timeout,
    '/auth/me/': () => json(401),
    '/auth/token/refresh/': () => json(401),
  })
  await deleteAccount()
  assert.deepEqual(events, [])
})

test('a timed-out delete fails when the account is still there or unreachable', async () => {
  server({ '/auth/account/delete/': timeout, '/auth/me/': () => json(200) })
  await assert.rejects(deleteAccount(), TypeError)
  server({ '/auth/account/delete/': timeout, '/auth/me/': timeout })
  await assert.rejects(deleteAccount(), TypeError)
  server({ '/auth/account/delete/': timeout, '/auth/me/': () => json(401), '/auth/token/refresh/': timeout })
  await assert.rejects(deleteAccount(), TypeError)
})

test('403 consent_required is announced once, without retry or logout', async () => {
  server({ '/taste/recognize/': () => json(403, { detail: 'consent_required' }) })
  await assert.rejects(callApi('POST', '/taste/recognize/', {}), { status: 403 })
  assert.deepEqual(events, ['archithon:consent-required'])
  assert.equal(calls.length, 1)
  assert.equal(store.get('archithon_access'), 'a')
})
