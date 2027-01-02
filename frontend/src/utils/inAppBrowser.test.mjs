/**
 * utils/inAppBrowser.test.mjs
 * Run with: node --test frontend/src/utils/inAppBrowser.test.mjs
 */
import { test, describe } from 'node:test'
import assert from 'node:assert/strict'

import { inAppBrowser, externalHref, pageToOpen } from './inAppBrowser.ts'

const IPHONE = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_7 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko)'

const EMBEDDED = [
  ['iOS Instagram', 'instagram', false, `${IPHONE} Mobile/23D8133 Instagram 421.1.6.39.52 (iPhone15,2; iOS 26_3_1; en_GB; en-GB; scale=3.00; 1179x2556; IABMV/1; 910922286) NW/3 Safari/604.1`],
  ['Android Instagram', 'instagram', true, 'Mozilla/5.0 (Linux; Android 15; SM-S921B Build/AP3A.240905.015.A2; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/143.0.7499.34 Mobile Safari/537.36 Instagram 410.0.0.53.71 Android (35/15; 480dpi; 1080x2340; samsung; SM-S921B; e1s; s5e9945; pl_PL; 843214567; IABMV/1)'],
  ['Android Threads', 'threads', true, 'Mozilla/5.0 (Linux; Android 14; Pixel 8 Build/AP2A.240905.003; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/130.0.6723.58 Mobile Safari/537.36 Barcelona 355.0.0.39.109 Android (34/14; 420dpi; 1080x2205; Google/google; Pixel 8; shiba; shiba; en_US; 657318936)'],
  ['iOS Threads', 'threads', false, `${IPHONE} Mobile/15E148 Barcelona 400.0.0.21.70 (iPhone16,2; iOS 18_7)`],
  ['iOS Facebook', 'facebook', false, 'Mozilla/5.0 (iPhone; CPU iPhone OS 26_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/23B85 Safari/604.1 [FBAN/FBIOS;FBAV/550.0.0.34.65;FBBV/890804754;FBDV/iPhone14,6;FBMD/iPhone;FBSN/iOS;FBSV/26.1;FBSS/2;FBID/phone;FBLC/en_US;FBOP/5;FBRV/897488997;IABMV/1]'],
  ['iOS Facebook, other form', 'facebook', false, 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_6_2 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/22G100 Safari/604.1 MetaIAB Facebook'],
  ['Android Facebook without wv', 'facebook', true, 'Mozilla/5.0 (Linux; Android 16; SM-S711U Build/BP4A.251205.006) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/157.0.8103.34 Mobile Safari/537.36 [FB_IAB/FB4A;FBAV/586.0.0.52.53;IABMV/1;]'],
  ['iOS KakaoTalk', 'kakao', false, 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Mobile/15E148 KAKAOTALK 10.4.5'],
  ['Android KakaoTalk', 'kakao', true, 'Mozilla/5.0 (Linux; Android 15; SM-S938N Build/AP3A.240905.015.A2; wv) AppleWebKit/537.36 (KHTML, like Gecko) Version/4.0 Chrome/137.0.7151.61 Mobile Safari/537.36 KAKAOTALK/25.4.3 (INAPP)'],
  ['iOS X', 'x', false, `${IPHONE} Mobile/15E148 Twitter for iPhone/11.42`],
]

const NORMAL = [
  ['iOS Safari and Safari View Controller', `${IPHONE} Version/26.4 Mobile/15E148 Safari/604.1`],
  ['iOS Chrome', `${IPHONE} CriOS/143.0.7499.38 Mobile/15E148 Safari/604.1`],
  ['iOS Firefox', 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) FxiOS/130.1  Mobile/15E148 Safari/605.1.15'],
  ['iOS Edge', 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) EdgiOS/128.0.2739.82 Version/18.0 Mobile/15E148 Safari/604.1'],
  ['Android Chrome and Custom Tabs', 'Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Mobile Safari/537.36'],
  ['Samsung Internet', 'Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) SamsungBrowser/28.0 Chrome/130.0.0.0 Mobile Safari/537.36'],
  ['desktop Chrome on Windows', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36'],
  ['empty string', ''],
]

describe('inAppBrowser', () => {
  for (const [name, app, android, ua] of EMBEDDED) {
    test(name, () => assert.deepEqual(inAppBrowser(ua), { app, android }))
  }
  for (const [name, ua] of NORMAL) {
    test(`null: ${name}`, () => assert.equal(inAppBrowser(ua), null))
  }
})

describe('externalHref', () => {
  const page = 'https://archi.archibe.app/user/12?utm_source=instagram&utm_medium=social'

  test('KakaoTalk uses its own link on both platforms', () => {
    for (const android of [true, false]) {
      const href = externalHref({ app: 'kakao', android }, page)
      assert.ok(href.startsWith('kakaotalk://web/openExternal?url='))
      assert.equal(decodeURIComponent(href.split('url=')[1]), page)
    }
  })

  test('Android gets an intent link that keeps the query', () => {
    for (const app of ['instagram', 'threads', 'facebook']) {
      assert.equal(
        externalHref({ app, android: true }, page),
        'intent://archi.archibe.app/user/12?utm_source=instagram&utm_medium=social#Intent;scheme=https;end',
      )
    }
  })

  test('the intent link keeps an http scheme and the port', () => {
    assert.equal(
      externalHref({ app: 'instagram', android: true }, 'http://localhost:5174/login'),
      'intent://localhost:5174/login#Intent;scheme=http;end',
    )
  })

  test('iOS Instagram and Threads use their extbrowser links', () => {
    for (const [app, prefix] of [['instagram', 'instagram://extbrowser/?url='], ['threads', 'barcelona://extbrowser/?url=']]) {
      const href = externalHref({ app, android: false }, page)
      assert.ok(href.startsWith(prefix))
      assert.equal(decodeURIComponent(href.split('url=')[1]), page)
    }
  })

  test('iOS Facebook uses x-safari', () => {
    assert.equal(externalHref({ app: 'facebook', android: false }, page), `x-safari-${page}`)
  })

  test('iOS X has no link', () => {
    assert.equal(externalHref({ app: 'x', android: false }, page), null)
  })
})

describe('pageToOpen', () => {
  const login = 'https://archi.archibe.app/login'
  const landed = 'https://archi.archibe.app/swipe?utm_source=instagram'

  test('keeps the landing query on /login', () => assert.equal(pageToOpen(login, landed), landed))
  test('is the current page elsewhere', () => {
    const current = 'https://archi.archibe.app/user/12?tab=boards'
    assert.equal(pageToOpen(current, landed), current)
  })
  test('drops the hash', () => {
    assert.equal(pageToOpen(`${login}#a`), login)
    assert.equal(pageToOpen(login, `${landed}#b`), landed)
  })
  test('never hands on a login callback', () => {
    assert.equal(pageToOpen(login, 'https://archi.archibe.app/auth/kakao/callback?code=abc'), login)
  })
  test('goes to /login, query kept, after landing on a legal page', () => {
    for (const path of ['/terms', '/privacy', '/privacy/']) {
      assert.equal(pageToOpen(login, `https://archi.archibe.app${path}?utm_source=instagram`), `${login}?utm_source=instagram`)
    }
  })
  test('falls back when the landing address is missing', () => {
    assert.equal(pageToOpen(login), login)
    assert.equal(pageToOpen(login, ''), login)
  })
})
