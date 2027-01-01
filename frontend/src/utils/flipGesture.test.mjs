import test from 'node:test'
import assert from 'node:assert/strict'
import { dragAxis, flipDirection } from './flipGesture.ts'

test('a small jitter stays a tap', () => {
  assert.equal(dragAxis(5, -5), null)
})

test('the dominant direction decides the axis', () => {
  assert.equal(dragAxis(20, 8), 'horizontal')
  assert.equal(dragAxis(8, 20), 'vertical')
})

test('only a long enough sideways drag turns the circle', () => {
  assert.equal(flipDirection('horizontal', -40), -1)
  assert.equal(flipDirection('horizontal', 40), 1)
  assert.equal(flipDirection('horizontal', 20), 0)
  assert.equal(flipDirection('vertical', 80), 0)
})
