import test from 'node:test'
import assert from 'node:assert/strict'
import { pentagonPoints, personalityVector, splitTypeName } from './pentagon.ts'

test('full values give the outline, -1 collapses to the centre', () => {
  assert.equal(pentagonPoints([1, -1, -1, -1, -1], 10, 20, 20), '20,10 20,20 20,20 20,20 20,20')
})

test('vector follows the axis order; no profile gives null', () => {
  assert.deepEqual(personalityVector({ axis_1: 1, axis_2: 2, axis_3: 3, axis_4: 4, axis_5: 5 }), [1, 2, 3, 4, 5])
  assert.equal(personalityVector(null), null)
})

test('type name is split into title and trait without the dash', () => {
  assert.deepEqual(splitTypeName('개념적 독립 서포터 — 전통형'), { title: '개념적 독립 서포터', trait: '전통형' })
  assert.deepEqual(splitTypeName('나만의 건축 성향'), { title: '나만의 건축 성향', trait: '' })
})
