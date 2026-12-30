/**
 * hooks/useGoBack.test.mjs
 * Where a page's back button goes (issue #593).
 */
import test from 'node:test'
import assert from 'node:assert/strict'
import { goBack } from './useGoBack.ts'

function press(locationKey, historyIndex) {
  const calls = []
  goBack((...args) => calls.push(args), '/settings', locationKey, historyIndex)
  return calls
}

const FALLBACK = [['/settings', { replace: true }]]

test('a page reached inside the app goes back to the previous screen', () => {
  assert.deepEqual(press('k3x9', 2), [[-1]])
})

test('a page opened directly by its address goes to the fallback, replacing itself', () => {
  assert.deepEqual(press('default', 0), FALLBACK)
})

test('a first screen that was replaced still has nothing behind it', () => {
  assert.deepEqual(press('k3x9', 0), FALLBACK)
})

test('without a history position the location key alone decides', () => {
  assert.deepEqual(press('k3x9', undefined), [[-1]])
  assert.deepEqual(press('default', undefined), FALLBACK)
})
