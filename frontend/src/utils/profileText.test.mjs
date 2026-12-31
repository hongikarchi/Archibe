import { test } from 'node:test'
import assert from 'node:assert/strict'
import { roleText, typeTitle } from './profileText.ts'

const options = [{ value: 'student', label_en: 'Student', label_ko: '학생' }]

test('free-text role wins, "other" and unknown codes show nothing', () => {
  assert.equal(roleText({ role: 'Architect', onboarding_role: 'student' }, options, 'ko'), 'Architect')
  assert.equal(roleText({ onboarding_role: 'student' }, options, 'ko'), '학생')
  assert.equal(roleText({ onboarding_role: 'student' }, options, 'en'), 'Student')
  assert.equal(roleText({ onboarding_role: 'other' }, options, 'ko'), '')
  assert.equal(roleText({ onboarding_role: 'nobody' }, options, 'ko'), '')
  assert.equal(roleText(null, options, 'ko'), '')
})

test('the type name is the title part of a known type only', () => {
  const t = () => '개념적 독립 서포터 — 혼자 깊게'
  assert.equal(typeTitle('CSDT', t), '개념적 독립 서포터')
  assert.equal(typeTitle('ZZZZ', t), '')
  assert.equal(typeTitle(undefined, t), '')
})
