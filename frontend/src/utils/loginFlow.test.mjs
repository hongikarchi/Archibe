/**
 * utils/loginFlow.test.mjs
 * Unit tests for loginFlow.js using Node's built-in test runner (no extra deps).
 * Run with: node --test frontend/src/utils/loginFlow.test.mjs
 */
import { test, describe } from 'node:test'
import assert from 'node:assert/strict'

// Import the module under test. Node ESM resolves relative paths from cwd,
// so run from the repo root or frontend/ directory.
import {
  ONBOARDING_ROLES,
  hasGoogleLogin,
  isIdFormatValid,
  idLoginErrorKey,
  shouldPromptGoogleLink,
  socialLoginErrorKey,
} from './loginFlow.ts'

// ---------------------------------------------------------------------------
// ONBOARDING_ROLES shape
// ---------------------------------------------------------------------------
describe('ONBOARDING_ROLES', () => {
  test('has exactly 5 entries (SETTINGS-POLISH-1: mirrors backend ONBOARDING_ROLE_CHOICES)', () => {
    assert.equal(ONBOARDING_ROLES.length, 5)
  })

  test('each entry has {value, label_en, label_ko} string properties', () => {
    for (const role of ONBOARDING_ROLES) {
      assert.equal(typeof role.value, 'string', `${role.value}.value must be string`)
      assert.equal(typeof role.label_en, 'string', `${role.value}.label_en must be string`)
      assert.equal(typeof role.label_ko, 'string', `${role.value}.label_ko must be string`)
      assert.ok(role.value.length > 0, 'value must be non-empty')
      assert.ok(role.label_en.length > 0, 'label_en must be non-empty')
      assert.ok(role.label_ko.length > 0, 'label_ko must be non-empty')
    }
  })

  test('contains the required 5 values', () => {
    const values = ONBOARDING_ROLES.map(r => r.value)
    const required = ['student', 'architect', 'designer', 'enthusiast', 'other']
    for (const v of required) {
      assert.ok(values.includes(v), `missing role value: ${v}`)
    }
  })
})

// ---------------------------------------------------------------------------
// isIdFormatValid
// ---------------------------------------------------------------------------
describe('isIdFormatValid', () => {
  test('accepts ASCII letters + digits + underscore', () => {
    assert.equal(isIdFormatValid('dain_kim'), true)
    assert.equal(isIdFormatValid('ab'), true)
    assert.equal(isIdFormatValid('a1b2c3_def'), true)
  })

  test('accepts Hangul syllables', () => {
    assert.equal(isIdFormatValid('건축가김'), true)
    assert.equal(isIdFormatValid('아이디'), true)
  })

  test('rejects IDs with spaces', () => {
    assert.equal(isIdFormatValid('dain kim'), false)
    assert.equal(isIdFormatValid('건축 가'), false)
  })

  test('rejects too short (< 2 NFC chars)', () => {
    assert.equal(isIdFormatValid('a'), false)
    assert.equal(isIdFormatValid(''), false)
  })

  test('rejects too long (> 20 NFC chars)', () => {
    assert.equal(isIdFormatValid('a'.repeat(21)), false)
    assert.equal(isIdFormatValid('a'.repeat(20)), true)
  })

  test('rejects special characters', () => {
    assert.equal(isIdFormatValid('dain-kim'), false)
    assert.equal(isIdFormatValid('dain.kim'), false)
    assert.equal(isIdFormatValid('@dain'), false)
  })

  test('rejects non-string input', () => {
    assert.equal(isIdFormatValid(null), false)
    assert.equal(isIdFormatValid(undefined), false)
    assert.equal(isIdFormatValid(42), false)
  })
})

// ---------------------------------------------------------------------------
// ID + password login fallback
// ---------------------------------------------------------------------------
describe('idLoginErrorKey', () => {
  const http = status => Object.assign(new Error('x'), { status })

  test('only HTTP 400 reads as wrong ID or password', () => {
    assert.equal(idLoginErrorKey(http(400)), 'login.error.wrongIdPassword')
  })

  test('429 is the throttle', () => {
    assert.equal(idLoginErrorKey(http(429)), 'login.error.tooManyTries')
  })

  test('fetch failure and timeout are network errors', () => {
    assert.equal(idLoginErrorKey(new TypeError('Failed to fetch')), 'login.error.network')
    assert.equal(idLoginErrorKey(Object.assign(new Error('aborted'), { name: 'AbortError' })), 'login.error.network')
  })

  test('anything else is a generic failure', () => {
    assert.equal(idLoginErrorKey(http(500)), 'login.error.idFailed')
    assert.equal(idLoginErrorKey(undefined), 'login.error.idFailed')
  })
})

describe('shouldPromptGoogleLink', () => {
  test('prompts when no provider is linked', () => {
    assert.equal(shouldPromptGoogleLink({ providers: [] }), true)
    assert.equal(shouldPromptGoogleLink({ providers: [], onboarding_required: false }), true)
  })

  test('does not prompt when a provider is linked', () => {
    assert.equal(shouldPromptGoogleLink({ providers: ['google'] }), false)
    assert.equal(shouldPromptGoogleLink({ providers: ['kakao'] }), false)
  })

  test('does not interrupt onboarding', () => {
    assert.equal(shouldPromptGoogleLink({ providers: [], onboarding_required: true }), false)
  })

  test('does not prompt on an unknown user shape', () => {
    assert.equal(shouldPromptGoogleLink({}), false)
    assert.equal(shouldPromptGoogleLink(null), false)
  })
})

// ---------------------------------------------------------------------------
// hasGoogleLogin
// ---------------------------------------------------------------------------
describe('hasGoogleLogin', () => {
  test('empty string returns false', () => {
    assert.equal(hasGoogleLogin(''), false)
  })

  test('undefined returns false', () => {
    assert.equal(hasGoogleLogin(undefined), false)
  })

  test('null returns false', () => {
    assert.equal(hasGoogleLogin(null), false)
  })

  test('whitespace-only string returns false', () => {
    assert.equal(hasGoogleLogin('   '), false)
  })

  test('a real-looking client ID returns true', () => {
    assert.equal(hasGoogleLogin('123456789.apps.googleusercontent.com'), true)
  })

  test('any non-empty non-whitespace string returns true', () => {
    assert.equal(hasGoogleLogin('some-client-id'), true)
  })

  // Conditional-mount contract: GoogleLoginButton / GoogleVerifyButton are ONLY
  // rendered when hasGoogleLogin returns true, ensuring useGoogleLogin (which
  // requires GoogleOAuthProvider) is never called without its provider context.
  test('false result means Google hook components must not be mounted', () => {
    assert.equal(hasGoogleLogin(''), false)
    assert.equal(hasGoogleLogin(undefined), false)
    assert.equal(hasGoogleLogin('   '), false)
  })

  test('true result confirms GoogleOAuthProvider is present, safe to mount hook', () => {
    assert.equal(hasGoogleLogin('123456789.apps.googleusercontent.com'), true)
  })
})

// ---------------------------------------------------------------------------
// Social login failures
// ---------------------------------------------------------------------------
test('socialLoginErrorKey: a throttle and a staff account have a sentence, the rest is the page\'s own', () => {
  const throttled = { status: 429, data: { detail: 'Request was throttled.' } }
  assert.equal(socialLoginErrorKey(throttled), 'login.error.tooManyTries')
  assert.equal(socialLoginErrorKey({ status: 403, data: { detail: 'use_google' } }), 'login.useGoogle')
  assert.equal(socialLoginErrorKey({ status: 401, data: { detail: 'kakao_auth_failed' } }), null)
  assert.equal(socialLoginErrorKey(undefined), null)
})
