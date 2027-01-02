import test from 'node:test'
import assert from 'node:assert/strict'
import { axisSide, DECISION_SPEED, personalityVector, ROW_ORDER, splitTypeName } from './personality.ts'
import { TYPE_CODES } from '../constants/personalityTypes.ts'

test('side and percent; exactly 0 counts as minus', () => {
  assert.deepEqual(axisSide([0.375], 0), { plus: true, percent: 69, word: 'personality.pole.workStyle.plus' })
  assert.deepEqual(axisSide([0], 0), { plus: false, percent: 50, word: 'personality.pole.workStyle.minus' })
  assert.equal(axisSide([0, 0, 0, 0, -1], DECISION_SPEED).percent, 100)
})

test('the four words match the letters of all 16 type codes', () => {
  // Words in name order: workStyle, collaboration, role, approach.
  const letters = [{ plus: 'C', minus: 'R' }, { plus: 'O', minus: 'D' }, { plus: 'L', minus: 'S' }, { plus: 'N', minus: 'T' }]
  assert.equal(TYPE_CODES.length, 16)
  for (const code of TYPE_CODES) {
    // Code and vector order: workStyle, role, collaboration, approach.
    const vector = [code[0] === 'C', code[1] === 'L', code[2] === 'O', code[3] === 'N'].map(plus => (plus ? 0.5 : -0.5))
    const words = ROW_ORDER.map((i, row) => letters[row][axisSide(vector, i).word.split('.').pop()])
    assert.deepEqual(words, [code[0], code[2], code[1], code[3]], code)
  }
})

test('vector follows the axis order; no profile gives null', () => {
  assert.deepEqual(personalityVector({ axis_1: 1, axis_2: 2, axis_3: 3, axis_4: 4, axis_5: 5 }), [1, 2, 3, 4, 5])
  assert.equal(personalityVector(null), null)
})

test('type name is split into title and trait without the dash', () => {
  assert.deepEqual(splitTypeName('개념적 독립 서포터 — 전통형'), { title: '개념적 독립 서포터', trait: '전통형' })
  assert.deepEqual(splitTypeName('나만의 건축 성향'), { title: '나만의 건축 성향', trait: '' })
})
