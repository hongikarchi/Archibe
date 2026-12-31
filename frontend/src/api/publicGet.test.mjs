import { test } from 'node:test'
import assert from 'node:assert/strict'
import { publicGet } from './core.ts'

const calls = []
const events = []
globalThis.localStorage = { getItem: () => 'old-token', setItem() {}, removeItem() {} }
globalThis.window = { dispatchEvent: e => events.push(e.type) }
let reply = { ok: true, status: 200, json: async () => ({ ok: 1 }) }
globalThis.fetch = async (url, options) => { calls.push({ url, options }); return reply }

test('sends no Authorization header, even with a stored token', async () => {
  assert.deepEqual(await publicGet('/users/1/'), { ok: 1 })
  assert.equal(calls[0].options.headers, undefined)
  assert.match(calls[0].url, /\/users\/1\/$/)
})

test('a 401 is a plain error: no refresh, no session-expired event', async () => {
  calls.length = 0
  reply = { ok: false, status: 401, json: async () => ({ detail: 'nope' }) }
  await assert.rejects(publicGet('/users/1/'), err => err.status === 401)
  assert.equal(calls.length, 1)
  assert.deepEqual(events, [])
})
