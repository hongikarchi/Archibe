/**
 * utils/reportText.test.mjs
 * Unit tests for reportText.js using Node's built-in test runner (no extra deps).
 * Run with: node --test frontend/src/utils/reportText.test.mjs
 */
import { test, describe } from 'node:test'
import assert from 'node:assert/strict'

import { isAiName, localizeReport } from './reportText.ts'

describe('localizeReport', () => {
  test('per-field fallback: uses i18n[language] field when present, falls back to top-level field when a field is missing from the block', () => {
    const report = {
      persona_type: 'TOP-LEVEL TYPE',
      pattern_paragraph: 'TOP-LEVEL PATTERN',
      description: 'TOP-LEVEL DESC',
      dominant_programs: ['museum'],
      i18n: {
        ko: {
          persona_type: 'KO TYPE',
          // pattern_paragraph intentionally omitted — should fall back to top-level
          description: 'KO DESC',
        },
        en: {
          persona_type: 'EN TYPE',
          pattern_paragraph: 'EN PATTERN',
          description: 'EN DESC',
        },
      },
    }

    const ko = localizeReport(report, 'ko')
    assert.equal(ko.persona_type, 'KO TYPE')
    assert.equal(ko.pattern_paragraph, 'TOP-LEVEL PATTERN') // fallback: missing from ko block
    assert.equal(ko.description, 'KO DESC')
    // dominant_* untouched
    assert.deepEqual(ko.dominant_programs, ['museum'])

    const en = localizeReport(report, 'en')
    assert.equal(en.persona_type, 'EN TYPE')
    assert.equal(en.pattern_paragraph, 'EN PATTERN')
    assert.equal(en.description, 'EN DESC')
  })

  test('missing i18n block entirely: returns the report unchanged (old flat-model reports)', () => {
    const report = {
      persona_type: 'Old School',
      pattern_paragraph: 'legacy pattern',
      description: 'legacy description',
    }
    const result = localizeReport(report, 'en')
    assert.deepEqual(result, report)
  })

  test('missing language in i18n block: falls back to top-level fields for every text field', () => {
    const report = {
      persona_type: 'TOP TYPE',
      pattern_paragraph: 'TOP PATTERN',
      description: 'TOP DESC',
      i18n: {
        ko: { persona_type: 'KO TYPE', pattern_paragraph: 'KO PATTERN', description: 'KO DESC' },
        // no 'en' block
      },
    }
    const result = localizeReport(report, 'en')
    assert.equal(result.persona_type, 'TOP TYPE')
    assert.equal(result.pattern_paragraph, 'TOP PATTERN')
    assert.equal(result.description, 'TOP DESC')
  })

  test('blank pattern_paragraph in i18n block falls back to top-level', () => {
    const report = {
      pattern_paragraph: 'TOP PATTERN',
      i18n: { ko: { pattern_paragraph: '' }, en: { pattern_paragraph: '   ' } },
    }
    assert.equal(localizeReport(report, 'ko').pattern_paragraph, 'TOP PATTERN')
    assert.equal(localizeReport(report, 'en').pattern_paragraph, 'TOP PATTERN')
  })

  test('blank in i18n block and top-level falls back to the other language', () => {
    const report = {
      pattern_paragraph: '',
      i18n: { ko: { pattern_paragraph: '' }, en: { pattern_paragraph: 'EN PATTERN' } },
    }
    assert.equal(localizeReport(report, 'ko').pattern_paragraph, 'EN PATTERN')
  })

  test('all-blank pattern_paragraph stays blank', () => {
    const report = { pattern_paragraph: '', i18n: { ko: { pattern_paragraph: '' }, en: {} } }
    assert.equal(localizeReport(report, 'ko').pattern_paragraph, '')
  })

  test('does not mutate the input report', () => {
    const report = {
      persona_type: 'TOP TYPE',
      i18n: { ko: { persona_type: 'KO TYPE' } },
    }
    const snapshot = JSON.stringify(report)
    localizeReport(report, 'ko')
    assert.equal(JSON.stringify(report), snapshot)
  })

  test('handles null/undefined report gracefully', () => {
    assert.equal(localizeReport(null, 'ko'), null)
    assert.equal(localizeReport(undefined, 'en'), undefined)
  })

  test('non-object report is returned unchanged', () => {
    assert.equal(localizeReport('not an object', 'ko'), 'not an object')
  })
})

describe('isAiName', () => {
  test('a report stored before name_source keeps the AI label', () => {
    assert.equal(isAiName({ persona_type: 'x' }), true)
  })
  test('a tag-built name has none, also after localizing', () => {
    const report = { name_source: 'tags', persona_type: 'x', i18n: { ko: { persona_type: 'y' } } }
    assert.equal(isAiName(report), false)
    assert.equal(isAiName(localizeReport(report, 'ko')), false)
  })
})
