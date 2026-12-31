import { test, describe } from 'node:test'
import assert from 'node:assert/strict'
import { readPersonaArch, sceneOf, personaArchSentence, describePersonaArch } from './personaArch.ts'
import { shareContent } from './shareBoard.ts'

const arch = (body, color, head, side) => ({ body, color, head, side, v: 1 })

describe('readPersonaArch', () => {
  test('keeps valid parts', () => {
    assert.deepEqual(readPersonaArch(arch('stone', null, 'vine', 'plant')), { body: 'stone', color: null, head: 'vine', side: 'plant' })
    assert.deepEqual(readPersonaArch(arch('color', 'mint', null, null)), { body: 'color', color: 'mint', head: null, side: null })
  })
  test('null for no value, an unknown body, color or version', () => {
    for (const value of [null, undefined, 'stone', 1, {}, arch('marble'), arch('constructor'), arch('toString'),
      arch('color', null), arch('color', 'red'), arch('color', 'constructor'), { body: 'wood', v: 2 }]) {
      assert.equal(readPersonaArch(value), null, JSON.stringify(value))
    }
  })
  test('drops an unknown head or side, and a color on a material body', () => {
    assert.deepEqual(readPersonaArch(arch('wood', 'mint', 'constructor', 'constructor')), { body: 'wood', color: null, head: null, side: null })
    assert.deepEqual(readPersonaArch(arch('wood', null, 'hat', 'car')), { body: 'wood', color: null, head: null, side: null })
  })
})

describe('sceneOf', () => {
  test('follows the body, and the color of a color body', () => {
    assert.deepEqual(sceneOf(readPersonaArch(arch('glass'))), { sky: '#7FB0F7', ground: '#2B62B8', shadow: '#1D4C97' })
    assert.deepEqual(sceneOf(readPersonaArch(arch('color', 'coral'))), { sky: '#FFE0DC', ground: '#F2B49E', shadow: '#D5917A' })
  })
})

describe('personaArchSentence', () => {
  const cases = [
    [arch('basic', null, null, null), '까만 몸통의 아치예요.', 'An arch with a black body.'],
    [arch('basic', null, null, 'mailbox'), '까만 몸통 옆에 우편함을 둔 아치예요.', 'An arch with a black body, next to a mailbox.'],
    [arch('stone', null, 'vine', null), '돌을 쌓은 몸통에 흘러내린 덩굴 정원이 있는 아치예요.', 'An arch with a stone body and a hanging vine garden.'],
    [arch('glass', null, 'castle', 'lamp'), '유리로 된 몸통에 성곽이 있고, 옆에 스탠드 조명을 둔 아치예요.', 'An arch with a glass body and a castle tower, next to a floor lamp.'],
    [arch('brick', null, 'bird', 'cone'), '벽돌을 쌓은 몸통에 머리에 앉은 새가 있고, 옆에 교통 콘을 둔 아치예요.', 'An arch with a brick body and a bird on its head, next to a traffic cone.'],
    [arch('color', 'coral', 'antenna', 'books'), '산호색 몸통에 안테나가 있고, 옆에 책을 둔 아치예요.', 'An arch with a coral body and an antenna, next to a stack of books.'],
    [arch('color', 'sunny', 'pinwheel', 'plant'), '노란 몸통에 바람개비가 있고, 옆에 작은 나무를 둔 아치예요.', 'An arch with a yellow body and a pinwheel, next to a small tree.'],
  ]
  for (const [value, ko, en] of cases) {
    test(en, () => {
      assert.equal(personaArchSentence(readPersonaArch(value), 'ko'), ko)
      assert.equal(personaArchSentence(readPersonaArch(value), 'en'), en)
    })
  }
  test('no persona arch, no sentence', () => {
    assert.equal(describePersonaArch(null, 'ko'), '')
  })
})

describe('shareContent', () => {
  test('board name, then the sentence', () => {
    const base = { defaultName: '보드', personaType: '정원 애호가', aiMark: 'AI' }
    assert.equal(shareContent({ ...base, name: '내 보드', archSentence: '콘크리트 몸통의 아치예요.' }).text, '내 보드\n콘크리트 몸통의 아치예요.')
    assert.equal(shareContent({ ...base, name: '내 보드' }).text, '내 보드')
    assert.equal(shareContent({ ...base, name: '', archSentence: 'x' }).text, '정원 애호가 (AI)\nx')
  })
})
