/**
 * components/OpenInBrowser.tsx
 * Stands in for the Google button inside an app's own browser (utils/inAppBrowser.ts),
 * where Google refuses its sign-in.
 */

import { useState } from 'react'
import { useTranslation } from '../i18n/index.ts'
import { externalHref, pageToOpen } from '../utils/inAppBrowser.ts'
import type { InApp } from '../utils/inAppBrowser.ts'
import btn from './Button.module.css'
import w from './Window.module.css'

// `linking`: the person is signed in and only connects Google. The browser does not share that
// sign-in, and Google first would make a second account there, so the text says what comes first.
export default function OpenInBrowser({ inApp, linking }: { inApp: InApp; linking?: boolean }) {
  const { t } = useTranslation()
  const [copy, setCopy] = useState<'copied' | 'refused' | null>(null)
  const page = pageToOpen(window.location.href, performance.getEntriesByType('navigation')[0]?.name)
  const href = externalHref(inApp, page)
  const menu = inApp.app === 'kakao' ? (inApp.android ? 'kakaoAndroid' : 'kakaoIos')
    : inApp.app === 'x' ? 'x' : 'meta'

  async function handleCopy() {
    try {
      await navigator.clipboard.writeText(page)
      setCopy('copied')
    } catch {
      setCopy('refused')
    }
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
      <p className={w.text} style={{ wordBreak: 'keep-all' }}>{t(linking ? 'inApp.bodyLinking' : 'inApp.body')}</p>
      {href && <a className={btn.cta} href={href}>{t('inApp.open')}</a>}
      <button type="button" className={href ? btn.secondary : btn.cta} onClick={handleCopy}>
        {t(copy === 'copied' ? 'inApp.copied' : 'inApp.copy')}
      </button>
      {copy === 'refused' && (
        <>
          <input
            className={w.input}
            value={page}
            readOnly
            onFocus={e => e.target.select()}
            aria-label={t('inApp.address')}
          />
          <p className={w.hint} role="alert">{t('inApp.copyFailed')}</p>
        </>
      )}
      <p className={w.hint} style={{ wordBreak: 'keep-all' }}>{t(`inApp.menu.${menu}`)}</p>
    </div>
  )
}
