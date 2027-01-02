// Detects an app's own embedded browser, where Google refuses its sign-in.
// Only app tokens are matched, never generic webview signs: current Facebook on Android often
// lacks "; wv)", and current Instagram/Facebook on iOS end in "Safari/604.1".
// X on Android (Custom Tabs) and YouTube on both (default browser) are not embedded, and
// Safari View Controller / Custom Tabs send the plain browser's user agent, so all give null.
// Source: https://github.com/shalanah/inapp-debugger (device table, 2026-12-27).

export type InApp = { app: 'instagram' | 'threads' | 'facebook' | 'kakao' | 'x'; android: boolean }

const APPS: [InApp['app'], RegExp][] = [
  ['threads', /Barcelona/], // first: Threads goes before the others
  ['instagram', /\bInstagram\b/],
  ['facebook', /\bFBA[NV]\/|\bFB_IAB\/|\bMetaIAB\b/],
  ['kakao', /KAKAOTALK/i],
  ['x', /Twitter for iP(hone|ad)/],
]

export function inAppBrowser(ua: string): InApp | null {
  const found = APPS.find(([, token]) => token.test(ua))
  return found ? { app: found[0], android: /Android/.test(ua) } : null
}

// A link that opens `page` in the normal browser; null when the app lets none out.
// These work only from the user's own tap on a link, never from a script, and a blocked one
// fails silently, so the copy button and the menu words are always shown beside it.
export function externalHref({ app, android }: InApp, page: string): string | null {
  const url = encodeURIComponent(page)
  if (app === 'kakao') return `kakaotalk://web/openExternal?url=${url}`
  if (android) {
    const { protocol, host, pathname, search } = new URL(page)
    return `intent://${host}${pathname}${search}#Intent;scheme=${protocol.slice(0, -1)};end`
  }
  if (app === 'instagram') return `instagram://extbrowser/?url=${url}`
  if (app === 'threads') return `barcelona://extbrowser/?url=${url}`
  if (app === 'facebook') return `x-safari-${page}`
  return null
}

// The address to hand over. On /login it is the one this document was first loaded with
// (`landed`): the route guard replaces it with /login and drops its query, e.g. utm_source.
// A login callback (/auth/...) carries a one-time code and must never be handed on. Someone who
// came in on a legal page and went on to sign in wants /login, with the query still counted.
export function pageToOpen(current: string, landed?: string): string {
  const here = current.split('#')[0]
  if (!landed || new URL(current).pathname !== '/login') return here
  const { origin, pathname, search } = new URL(landed)
  if (pathname.startsWith('/auth/')) return here
  if (/^\/(terms|privacy)\/?$/.test(pathname)) return `${origin}/login${search}`
  return landed.split('#')[0]
}
