import { test, describe } from 'node:test'
import assert from 'node:assert/strict'
import { ARCH_BODIES, ARCH_PALETTES } from '../components/archColors.ts'
import { ARCH_SIDES, readPersonaArch, sceneOf, personaArchSentence, describePersonaArch } from './personaArch.ts'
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
  test('reads a hidden head as null and keeps the other parts', () => {
    for (const head of ['roof', 'chimney', 'antenna', 'castle', 'pinwheel', 'bird']) {
      assert.deepEqual(readPersonaArch(arch('color', 'mint', head, 'plant')), { body: 'color', color: 'mint', head: null, side: 'plant' }, head)
    }
    assert.equal(readPersonaArch(arch('wood', null, 'little', null)).head, 'little')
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
    [arch('wood', null, 'vine', 'suitcase'), '나무를 유독 좋아해서 나무 옷을 입었어요. 정원이 있는 곳을 자주 골라서 덩굴이 자랐어요. 호텔이나 식당을 자주 골라서 여행 가방을 챙겼어요.',
      'Extra fond of wood, so it wears a wooden coat. Often picks places with gardens, so vines grew all over. Often picks hotels or restaurants, so it packed a suitcase.'],
    [arch('glass', null, 'little', null), '유리를 유독 좋아해서 투명하게 반짝여요. 정원도 종종 골라서 풀이 조금 돋았어요.',
      'Extra fond of glass, so it sparkles crystal clear. Picks a garden now and then, so a little grass sprouted.'],
    [arch('concrete', null, 'castle', null), '콘크리트를 유독 좋아해서 단단하게 굳혔어요.', 'Extra fond of concrete, so it set good and solid.'],
    [arch('color', 'coral', null, 'cone'), '실험적이고 역동적인 쪽에 끌려서 산호색이 됐어요. 역이나 다리를 자주 골라서 교통 콘을 세웠어요.',
      'Drawn to the experimental and dynamic, so it turned coral. Often picks stations or bridges, so it put out a traffic cone.'],
  ]
  for (const [value, ko, en] of cases) {
    test(en, () => {
      assert.equal(personaArchSentence(readPersonaArch(value), 'ko'), ko)
      assert.equal(personaArchSentence(readPersonaArch(value), 'en'), en)
    })
  }
  test('every body, color and side has a text in both languages', () => {
    const bodies = Object.keys(ARCH_BODIES).filter(b => b !== 'basic').map(b => arch(b))
    const colors = Object.keys(ARCH_PALETTES).map(c => arch('color', c))
    for (const lang of ['ko', 'en']) {
      for (const value of [...bodies, ...colors]) {
        const alone = describePersonaArch(value, lang)
        assert.match(alone, /\.$/)
        for (const side of ARCH_SIDES) {
          const both = describePersonaArch({ ...value, side }, lang)
          assert.ok(both.startsWith(`${alone} `) && both.endsWith('.') && !both.includes('undefined'), both)
        }
      }
    }
  })
  test('both garden heads have a text in both languages', () => {
    for (const lang of ['ko', 'en']) {
      const alone = describePersonaArch(arch('wood'), lang)
      for (const head of ['vine', 'little']) {
        const text = describePersonaArch(arch('wood', null, head), lang)
        assert.ok(text.startsWith(`${alone} `) && text.endsWith('.') && !text.includes('undefined'), text)
      }
    }
  })
  test('no text without an arch or for the basic arch', () => {
    assert.equal(describePersonaArch(null, 'ko'), '')
    assert.equal(describePersonaArch(arch('basic', null, null, 'mailbox'), 'ko'), '')
  })
})

describe('shareContent', () => {
  test('board name, then the sentence', () => {
    const base = { defaultName: '보드', personaType: '정원 애호가', aiMark: 'AI' }
    assert.equal(shareContent({ ...base, name: '내 보드', archSentence: '콘크리트를 유독 좋아해서 단단하게 굳혔어요.' }).text, '내 보드\n콘크리트를 유독 좋아해서 단단하게 굳혔어요.')
    assert.equal(shareContent({ ...base, name: '내 보드' }).text, '내 보드')
    assert.equal(shareContent({ ...base, name: '', archSentence: 'x' }).text, '정원 애호가 (AI)\nx')
  })
})
