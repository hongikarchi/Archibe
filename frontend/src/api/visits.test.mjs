/** api/visits.test.mjs — node --test src/api/visits.test.mjs */
import test from 'node:test'
import assert from 'node:assert/strict'
import { sourceFrom, startVisit, countStep, countSignIn } from './visits.ts'

function storage() {
  const map = new Map()
  return {
    getItem: k => map.get(k) ?? null,
    setItem: (k, v) => { map.set(k, String(v)) },
    removeItem: k => { map.delete(k) },
  }
}

let calls = []
function browser(status = 204) {
  globalThis.sessionStorage = storage()
  globalThis.localStorage = storage()
  globalThis.localStorage.setItem('archithon_access', 'token')
  calls = []
  globalThis.fetch = async (url, options) => {
    calls.push({ url: String(url), options })
    return new Response(null, { status })
  }
}
const bodies = () => calls.map(c => JSON.parse(c.options.body))
const state = () => JSON.parse(sessionStorage.getItem('archithon_visit'))
const settle = () => new Promise(resolve => setImmediate(resolve))

test('only a listed channel name is kept, everything else is unknown', () => {
  for (const name of ['instagram', 'youtube', 'x', 'threads', 'tistory']) {
    assert.equal(sourceFrom(`?utm_source=${name}`), name)
  }
  assert.equal(sourceFrom('?utm_source=%20InstaGram%20'), 'instagram')
  assert.equal(sourceFrom('?utm_source=YOUTUBE&a=1'), 'youtube')
  assert.equal(sourceFrom(''), 'unknown')
  assert.equal(sourceFrom('?ref=instagram'), 'unknown')
  assert.equal(sourceFrom('?utm_source='), 'unknown')
  assert.equal(sourceFrom('?utm_source=someone@example.com'), 'unknown')
})

test('each step is sent once', () => {
  browser()
  startVisit('?utm_source=threads')
  countSignIn(false)
  countSignIn(false)
  for (const step of ['visit', 'report', 'report', 'follow', 'follow']) countStep(step)
  assert.deepEqual(bodies().map(b => b.step), ['visit', 'login', 'report', 'follow'])
  assert.ok(bodies().every(b => b.source === 'threads'))
})

test('a reload keeps the first source and sends nothing', () => {
  browser()
  startVisit('?utm_source=instagram')
  startVisit('?utm_source=youtube')
  startVisit('')
  assert.equal(calls.length, 1)
  assert.equal(state().source, 'instagram')
})

test('no step is sent without a visit', () => {
  browser()
  countStep('report')
  assert.equal(calls.length, 0)
})

test('the request carries source and step and no sign-in', () => {
  browser()
  startVisit('?utm_source=x')
  const [{ url, options }] = calls
  assert.match(url, /\/api\/v1\/visits\/$/)
  assert.equal(options.method, 'POST')
  assert.equal(options.credentials, 'omit')
  assert.equal(options.keepalive, true)
  assert.equal(options.priority, 'low')
  assert.deepEqual(options.headers, { 'Content-Type': 'application/json' })
  assert.deepEqual(Object.keys(JSON.parse(options.body)).sort(), ['source', 'step'])
})

test('a 404 stops the visit', async () => {
  browser(404)
  startVisit('?utm_source=tistory')
  await settle()
  assert.equal(state().off, true)
  countStep('report')
  startVisit('')
  assert.equal(calls.length, 1)
})

test('an admin browser sends nothing from then on', () => {
  browser()
  startVisit('')
  countSignIn(true)
  assert.equal(localStorage.getItem('archithon_admin_browser'), '1')
  countSignIn(false)
  countStep('report')
  assert.equal(calls.length, 1)
  globalThis.sessionStorage = storage()
  startVisit('?utm_source=x')
  assert.equal(calls.length, 1)
})

test('a failing request does not throw and is not retried', async () => {
  browser()
  let tries = 0
  globalThis.fetch = async () => { tries += 1; throw new TypeError('network') }
  startVisit('')
  await settle()
  countStep('visit')
  assert.equal(tries, 1)
  globalThis.fetch = () => { throw new TypeError('sync') }
  assert.doesNotThrow(() => countStep('report'))
})

test('storage that throws counts nothing and does not throw', () => {
  const blocked = () => { throw new Error('SecurityError') }
  browser()
  globalThis.sessionStorage = { getItem: blocked, setItem: blocked }
  assert.doesNotThrow(() => { startVisit(''); countStep('report'); countSignIn(false) })
  globalThis.sessionStorage = { getItem: () => null, setItem: blocked }
  assert.doesNotThrow(() => startVisit(''))
  globalThis.sessionStorage = storage()
  globalThis.localStorage = { getItem: blocked, setItem: blocked }
  assert.doesNotThrow(() => { startVisit(''); countSignIn(true) })
  assert.equal(calls.length, 0)
})
