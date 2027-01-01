/**
 * api/findConversation.test.mjs
 * The message button of a profile I do not follow (FollowCta): the conversation id of
 * the follow status is used as it is; only a server that sends none has its list searched.
 */
import { test, beforeEach } from 'node:test'
import assert from 'node:assert/strict'

const calls = []
globalThis.window = { location: { origin: 'https://app.example' } }
globalThis.localStorage = { getItem: () => 'token', setItem() {}, removeItem() {} }
globalThis.fetch = async (url) => {
  calls.push(String(url))
  const results = [
    { id: 11, other: { user_id: 1 }, closed: false },
    { id: 12, other: { user_id: 2 }, closed: false },
  ]
  return { ok: true, status: 200, json: async () => ({ results }) }
}

const { findConversation } = await import('./messaging.ts')

beforeEach(() => { calls.length = 0 })

test('goes to the id of the status without reading the list', async () => {
  const peer = { user_id: 2, handle: 'bob' }
  assert.deepEqual(await findConversation(peer, 512), { id: 512, other: peer, closed: false })
  assert.equal(calls.length, 0)
})

test('an older server sends no id: the list is searched', async () => {
  // The profile page takes the user id from the address, so it can be a string.
  assert.equal((await findConversation({ user_id: '2' })).id, 12)
  assert.equal(calls.length, 1)
  assert.match(calls[0], /\/conversations\/$/)
})

test('nothing found is undefined, so the button can say so', async () => {
  assert.equal(await findConversation({ user_id: 3 }), undefined)
  assert.equal(await findConversation({ user_id: 3 }, null), undefined)
})
