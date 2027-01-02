import { test } from 'node:test'
import assert from 'node:assert/strict'
import { SPECIAL_PALETTES } from '../components/archColors.ts'
import { TYPE_CODES } from '../constants/personalityTypes.ts'
import { specialArchOf } from './specialArch.ts'

test('colour by letters 1+4, eyes and head by letters 2+3', () => {
  const looks = { LO: ['big', 'antenna'], LD: ['sure', 'castle'], SO: ['smile', 'bird'], SD: ['calm', 'chimney'] }
  assert.equal(TYPE_CODES.length, 16)
  for (const code of TYPE_CODES) {
    const { colors, eyes, head } = specialArchOf(code)
    assert.equal(colors, SPECIAL_PALETTES[code[0] + code[3]], code)
    assert.deepEqual([eyes, head], looks[code.slice(1, 3)], code)
  }
})

test('the basic arch with the yellow bag without a known type', () => {
  for (const code of [null, undefined, '', 'XXXX', 'clon', 'constructor']) {
    assert.deepEqual(specialArchOf(code), { colors: SPECIAL_PALETTES.basic, eyes: 'open', head: null }, String(code))
  }
  assert.equal(SPECIAL_PALETTES.basic.scene, null)
  assert.equal(SPECIAL_PALETTES.basic.bag, '#FFD65C')
})
