/**
 * utils/workImage.test.mjs
 * canvasToBlob: WebP when the browser can encode it, else JPEG on a white ground.
 * A browser that cannot encode WebP answers with a PNG, not null.
 */
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { canvasToBlob } from './workImage.ts'

const WEBP = { type: 'image/webp' }
const PNG = { type: 'image/png' }
const JPEG = { type: 'image/jpeg' }

/** A canvas whose toBlob gives `answers` in turn and records what was done to it. */
function fakeCanvas(...answers) {
  const log = []
  const ctx = {
    setTransform: (...m) => log.push(`setTransform ${m.join(' ')}`),
    fillRect(...r) { log.push(`fillRect ${this.fillStyle} ${this.globalCompositeOperation} ${r.join(' ')}`) },
  }
  const canvas = {
    width: 4,
    height: 3,
    getContext: () => ctx,
    toBlob(done, type) {
      log.push(`toBlob ${type}`)
      done(answers.shift())
    },
  }
  return { canvas, log }
}

test('WebP is kept, with one encode and nothing painted', async () => {
  const { canvas, log } = fakeCanvas(WEBP)
  assert.equal(await canvasToBlob(canvas), WEBP)
  assert.deepEqual(log, ['toBlob image/webp'])
})

test('a PNG answer becomes a JPEG, white painted behind first', async () => {
  const { canvas, log } = fakeCanvas(PNG, JPEG)
  assert.equal(await canvasToBlob(canvas), JPEG)
  assert.deepEqual(log, [
    'toBlob image/webp',
    'setTransform 1 0 0 1 0 0',
    'fillRect #fff destination-over 0 0 4 3',
    'toBlob image/jpeg',
  ])
})

test('no WebP answer falls back to JPEG', async () => {
  assert.equal(await canvasToBlob(fakeCanvas(null, JPEG).canvas), JPEG)
})

test('without a JPEG the first answer is used', async () => {
  assert.equal(await canvasToBlob(fakeCanvas(PNG, null).canvas), PNG)
})

test('no answer at all rejects', async () => {
  await assert.rejects(canvasToBlob(fakeCanvas(null, null).canvas), /Canvas encoding failed/)
})
