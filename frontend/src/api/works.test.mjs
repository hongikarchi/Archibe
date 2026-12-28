/**
 * api/works.test.mjs
 * The status of a listed work (also against an older server that sends none), and
 * the cover key of an upload reaching the server.
 */
import { test } from 'node:test'
import assert from 'node:assert/strict'

const bodies = []
globalThis.window = { location: { origin: 'https://app.example' } }
globalThis.localStorage = { getItem: () => 'token', setItem() {}, removeItem() {} }
globalThis.fetch = async (url, options) => {
  bodies.push(JSON.parse(options.body))
  return { ok: true, status: 201, json: async () => ({ upload_id: 'u1', status: 'processing' }) }
}

const { workStatus, finalizeWork } = await import('./works.ts')

test('the status of the server wins over the old fields', () => {
  assert.equal(workStatus({ status: 'processing', is_publishable: true, gate_reason: null }), 'processing')
  assert.equal(workStatus({ status: 'published', is_publishable: false, gate_reason: 'x' }), 'published')
})

test('an older server sends no status: it is derived', () => {
  assert.equal(workStatus({ is_publishable: true, gate_reason: null }), 'published')
  assert.equal(workStatus({ is_publishable: false, gate_reason: 'x' }), 'rejected')
  assert.equal(workStatus({ is_publishable: false, gate_reason: null }), 'processing')
})

test('finalizeWork passes the cover key on', async () => {
  await finalizeWork({ title: 't', r2_keys: ['a', 'b'], cover_r2_key: 'a' })
  assert.equal(bodies.length, 1)
  assert.equal(bodies[0].cover_r2_key, 'a')
})
