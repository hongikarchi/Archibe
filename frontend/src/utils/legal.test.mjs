/** utils/legal.test.mjs — node --test src/utils/legal.test.mjs */
import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { POLICY_VERSION } from '../content/legal/operator.ts'
import { consentBody, consentErrorKey, isConsentComplete, EMPTY_CONSENT } from './consent.ts'
import { deleteConfirmWord, deleteErrorKey, isDeleteReady, localKeysToPurge } from './accountDelete.ts'
import { aiImageFileName, labelLayout, saveAiImage } from './aiImageLabel.ts'
import { isPublicPath } from './publicPaths.ts'
import { isTitleFromPersona } from './boardCoverTitle.ts'
import { shareContent } from './shareBoard.ts'
import { peerName } from '../components/messaging/messagingUtils.ts'

test('POLICY_VERSION equals the backend CONSENT_POLICY_VERSION', () => {
  const settings = readFileSync(new URL('../../../backend/config/settings.py', import.meta.url), 'utf8')
  const match = settings.match(/^CONSENT_POLICY_VERSION\s*=\s*['"]([^'"]+)['"]/m)
  assert.ok(match, 'CONSENT_POLICY_VERSION not found in backend/config/settings.py')
  assert.equal(POLICY_VERSION, match[1])
})

test('consent needs both boxes and sends the policy version', () => {
  assert.equal(isConsentComplete(EMPTY_CONSENT), false)
  assert.equal(isConsentComplete({ terms: true, age: false }), false)
  assert.equal(isConsentComplete({ terms: false, age: true }), false)
  assert.equal(isConsentComplete({ terms: true, age: true }), true)
  assert.deepEqual(consentBody({ terms: true, age: true }), {
    consent_accepted: true, age_confirmed: true, consent_policy_version: POLICY_VERSION,
  })
  assert.equal(consentErrorKey({ data: { detail: 'age_required' } }), 'consent.errorAge')
  assert.equal(consentErrorKey({ data: { detail: 'policy_outdated' } }), 'consent.errorOutdated')
  assert.equal(consentErrorKey(new Error('x')), null)
})

test('deletion needs the typed word, and the password when the account has one', () => {
  const base = { language: 'ko', needsPassword: false, password: '' }
  assert.equal(isDeleteReady({ ...base, typed: ' 탈퇴 ' }), true)
  assert.equal(isDeleteReady({ ...base, typed: '탈퇴'.normalize('NFD') }), true)
  assert.equal(isDeleteReady({ ...base, typed: 'DELETE' }), false)
  assert.equal(isDeleteReady({ ...base, language: 'en', typed: 'DELETE' }), true)
  assert.equal(isDeleteReady({ ...base, needsPassword: true, typed: '탈퇴' }), false)
  assert.equal(isDeleteReady({ ...base, needsPassword: true, password: 'pw', typed: '탈퇴' }), true)
  assert.equal(deleteConfirmWord('en'), 'DELETE')
  assert.equal(deleteErrorKey({ status: 403, data: { detail: 'admin_account' } }), 'accountDelete.errorAdmin')
  assert.equal(deleteErrorKey({ status: 400, data: { detail: 'password_invalid' } }), 'accountDelete.errorPassword')
  assert.equal(deleteErrorKey({ status: 429 }), 'accountDelete.errorTooMany')
  assert.equal(deleteErrorKey(new Error('x')), 'accountDelete.errorFailed')
})

test('deletion purges everything about the person and keeps device preferences', () => {
  const keys = ['archithon_access', 'archithon_projects_7', 'archithon_assessment_7', '__debugMode',
    'archithon_language', 'archithon_theme', 'someone_else']
  assert.deepEqual(localKeysToPurge(keys),
    ['archithon_access', 'archithon_projects_7', 'archithon_assessment_7', '__debugMode'])
})

test('a saved AI image is labelled, or else named as AI-generated', async () => {
  assert.equal(aiImageFileName('persona-1', 'png'), 'persona-1-ai-generated.png')
  const box = labelLayout(1024, 1024)
  assert.ok(box.y > 0 && box.y + box.height < 1024)
  const saved = []
  const args = { src: 'data:x', mime: 'image/png', name: aiImageFileName('p', 'png'), label: 'AI',
    download: (file, name) => saved.push([file, name]) }
  await saveAiImage({ ...args, render: async () => 'labelled' })
  await saveAiImage({ ...args, render: async () => { throw new Error('no canvas') } })
  assert.deepEqual(saved, [['labelled', 'p-ai-generated.png'], ['data:x', 'p-ai-generated.png']])
})

test('only the two documents are public paths', () => {
  assert.equal(isPublicPath('/terms'), true)
  assert.equal(isPublicPath('/privacy/'), true)
  assert.equal(isPublicPath('/settings'), false)
})

test('a deleted participant is shown as a deleted user', () => {
  const t = key => key
  assert.equal(peerName({ deleted: true, user_id: null, display_name: '' }, t), 'messaging.deletedUser')
  assert.equal(peerName({ handle: 'dain', deleted: false }, t), 'dain')
  assert.equal(peerName(null, t), 'messaging.unknownUser')
})

test('text taken from a report is marked as AI-written', () => {
  assert.equal(isTitleFromPersona({ boardName: ' ', personaType: 'Quiet' }), true)
  assert.equal(isTitleFromPersona({ boardName: 'Mine', personaType: 'Quiet' }), false)
  assert.equal(isTitleFromPersona({ boardName: '', personaType: '' }), false)
  const base = { defaultName: 'Board', aiMark: 'written by AI' }
  assert.deepEqual(shareContent({ ...base, name: 'Mine', personaType: 'Quiet' }),
    { title: 'Mine · Quiet (written by AI)', text: 'Mine' })
  assert.deepEqual(shareContent({ ...base, personaType: 'Quiet' }),
    { title: 'Board · Quiet (written by AI)', text: 'Quiet (written by AI)' })
  assert.equal(shareContent({ ...base, name: 'Quiet', personaType: 'Quiet' }).text, 'Quiet (written by AI)')
  assert.deepEqual(shareContent({ ...base, name: 'Mine' }), { title: 'Mine', text: 'Mine' })
})
