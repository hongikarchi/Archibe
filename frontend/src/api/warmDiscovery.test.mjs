/**
 * api/warmDiscovery.test.mjs
 * The first Discover chunk is asked for ahead: handed out once, only while
 * fresh and only to the same user. A null take means the page fetches as usual.
 */
import { test, beforeEach } from 'node:test'
import assert from 'node:assert/strict'

let user
let failNext = false
const calls = []
const images = []

globalThis.window = { location: { origin: 'https://app.example' } }
globalThis.localStorage = { getItem: () => 'token', setItem() {}, removeItem() {} }
globalThis.sessionStorage = { getItem: () => user }
Object.defineProperty(globalThis, 'navigator', { configurable: true, value: {} })
globalThis.Image = class {
  constructor() { images.push(this) }
  decode() { return Promise.resolve() }
}
globalThis.fetch = async (url) => {
  calls.push(String(url))
  if (failNext) {
    failNext = false
    return { ok: false, status: 500, json: async () => ({ detail: 'boom' }) }
  }
  const cards = [1, 2, 3].map(i => ({ image_id: `bld_${i}`, image_url: `https://a/${i}`, image_srcset: `s${i} 2x` }))
  return { ok: true, status: 200, json: async () => ({ cards }) }
}

const { warmDiscoveryFeed, takeWarmDiscoveryFeed, _resetWarmDiscoveryFeed } = await import('./discovery.ts')
const settle = () => new Promise(r => setTimeout(r, 5))

beforeEach(() => {
  _resetWarmDiscoveryFeed()
  user = 'u1'
  calls.length = 0
})

test('one request, photos of the first 2 cards, handed out once', async () => {
  warmDiscoveryFeed()
  warmDiscoveryFeed()
  await settle()
  assert.equal(calls.length, 1)
  assert.deepEqual(images.map(i => [i.src, i.srcset]), [['https://a/1', 's1 2x'], ['https://a/2', 's2 2x']])
  assert.equal((await takeWarmDiscoveryFeed()).cards.length, 3)
  assert.equal(takeWarmDiscoveryFeed(), null)
  warmDiscoveryFeed() // Discover has been opened: nothing more to ask ahead
  assert.equal(calls.length, 1)
})

test('expired after 10 minutes', async (t) => {
  t.mock.timers.enable({ apis: ['Date'], now: 0 })
  warmDiscoveryFeed()
  t.mock.timers.setTime(10 * 60 * 1000 + 1)
  assert.equal(takeWarmDiscoveryFeed(), null)
})

test('never shown to another user', () => {
  warmDiscoveryFeed()
  user = 'u2'
  assert.equal(takeWarmDiscoveryFeed(), null)
})

test('signed out: nothing is asked', () => {
  user = null
  warmDiscoveryFeed()
  assert.equal(calls.length, 0)
})

test('failure while in flight resolves null', async () => {
  failNext = true
  warmDiscoveryFeed()
  assert.equal(await takeWarmDiscoveryFeed(), null)
})

test('failure before the take leaves nothing to take', async () => {
  failNext = true
  warmDiscoveryFeed()
  await settle()
  assert.equal(takeWarmDiscoveryFeed(), null)
})
