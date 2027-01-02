/**
 * TutorialPopup — full-screen swipe-gesture teaching overlay.
 * FRONT-FLOW-1: relocated from SwipePage (Taste) to DiscoveryPage — shown once,
 * on first Discovery entry for newly registered accounts (flag set in
 * LoginPage's register-success path, owned end-to-end by DiscoveryPage).
 * Copy now Discovery-semantic (left = dislike, right = like) and fully via i18n.
 * Colors: left/dislike = neutral (var(--color-text-muted), non-destructive in
 * Discovery), right/like = var(--accent-1). Backdrop uses var(--color-scrim)
 * (canvas design port, 2026-08-29 — matches overlay-tutorial.html's
 * rgba(0,0,0,0.65)); the white-on-scrim TEXT stays literal
 * rgba(255,255,255,...) — a theme-independent on-scrim idiom.
 * The component itself is "dumb": it only calls onClose(); the caller
 * (DiscoveryPage) owns the localStorage flags.
 */
import { useState, useEffect } from 'react'
import { useTranslation } from '../i18n/index.ts'

interface TutorialPopupProps {
  visible?: boolean
  onClose: () => void
}

export default function TutorialPopup({ visible, onClose }: TutorialPopupProps) {
  const { t } = useTranslation()
  const [isTouch, setIsTouch] = useState(false)

  useEffect(() => {
    const mql = window.matchMedia('(pointer: coarse)')
    setIsTouch(mql.matches)

    const handler = e => setIsTouch(e.matches)
    if (mql.addEventListener) mql.addEventListener('change', handler)
    else mql.addListener(handler)

    return () => {
      if (mql.removeEventListener) mql.removeEventListener('change', handler)
      else mql.removeListener(handler)
    }
  }, [])

  if (!visible) return null

  function handleClose() {
    onClose()
  }

  const iconStyle = { marginBottom: 12, opacity: 0.9 }
  const textStyle: React.CSSProperties = { color: 'rgba(255,255,255,0.9)', fontSize: 16, fontWeight: 700, letterSpacing: '0.02em', textAlign: 'center' }
  const subTextStyle: React.CSSProperties = { color: 'rgba(255,255,255,0.6)', fontSize: 13, marginTop: 4, fontWeight: 500 }
  const leftColor = 'var(--color-text-muted)'
  const rightColor = 'var(--accent-1)'

  return (
    <div
      onClick={handleClose}
      style={{
        position: 'fixed', inset: 0,
        background: 'var(--color-scrim)',
        backdropFilter: 'blur(3px)',
        zIndex: 10000,
        display: 'flex', flexDirection: 'column',
        alignItems: 'center', justifyContent: 'center',
        cursor: 'pointer',
      }}
    >
      <div style={{
         position: 'relative', width: '100%', maxWidth: 400, height: '100%',
         display: 'flex', flexDirection: 'column',
         alignItems: 'center', justifyContent: 'center',
      }}>

        {isTouch ? (
          <div style={{ display: 'flex', width: '100%', justifyContent: 'space-between', padding: '0 32px' }}>
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', flex: 1 }}>
              <svg style={{ ...iconStyle, color: leftColor }} width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round">
                <path d="M15 18l-6-6 6-6" />
                <path d="M21 18l-6-6 6-6" opacity="0.3" />
              </svg>
              <div style={textStyle}>{t('discovery.tutorial.swipeLeftTitle')}</div>
              <div style={{...subTextStyle, color: leftColor}}>{t('discovery.tutorial.swipeLeftSub')}</div>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', flex: 1 }}>
               <svg style={{ ...iconStyle, color: rightColor }} width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round">
                <path d="M9 18l6-6-6-6" />
                <path d="M3 18l6-6-6-6" opacity="0.3" />
              </svg>
              <div style={textStyle}>{t('discovery.tutorial.swipeRightTitle')}</div>
              <div style={{...subTextStyle, color: rightColor}}>{t('discovery.tutorial.swipeRightSub')}</div>
            </div>
          </div>
        ) : (
          <div style={{ display: 'flex', width: '100%', justifyContent: 'space-between', padding: '0 40px' }}>
            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', flex: 1 }}>
              <div style={{...iconStyle, display: 'flex', alignItems: 'center', justifyContent: 'center', width: 44, height: 44, border: `2.5px solid ${leftColor}`, borderRadius: 8, color: leftColor}}>
                <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round">
                  <path d="M15 18l-6-6 6-6" />
                </svg>
              </div>
              <div style={textStyle}>{t('discovery.tutorial.leftArrowTitle')}</div>
              <div style={{...subTextStyle, color: leftColor}}>{t('discovery.tutorial.leftArrowSub')}</div>
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', flex: 1 }}>
              <div style={{...iconStyle, display: 'flex', alignItems: 'center', justifyContent: 'center', width: 44, height: 44, border: `2.5px solid ${rightColor}`, borderRadius: 8, color: rightColor}}>
                <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="3" strokeLinecap="round">
                  <path d="M9 18l6-6-6-6" />
                </svg>
              </div>
              <div style={textStyle}>{t('discovery.tutorial.rightArrowTitle')}</div>
              <div style={{...subTextStyle, color: rightColor}}>{t('discovery.tutorial.rightArrowSub')}</div>
            </div>
          </div>
        )}

        {/* Spacer to avoid middle card area; less on a low screen, for the button below */}
        <div style={{ height: 'clamp(40px, calc(100dvh - 470px), 180px)' }} />

        <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center' }}>
           <svg style={{ ...iconStyle, color: 'rgba(255,255,255,0.85)' }} width="36" height="36" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
             <circle cx="12" cy="12" r="10" strokeOpacity="0.3"/>
             <circle cx="12" cy="12" r="4" fill="currentColor" fillOpacity="0.4"/>
           </svg>
           <div style={textStyle}>{t('discovery.tutorial.tapCardTitle')}</div>
           <div style={subTextStyle}>{t('discovery.tutorial.tapCardSub')}</div>
        </div>

      </div>

      {/* No onClick of its own: the click reaches the overlay, which closes once.
          Outside the 400px column so it lines up with the TabBar. */}
      <button
        type="button"
        style={{
          position: 'absolute', left: 16, right: 16, bottom: 82,
          minHeight: 50, maxWidth: 'var(--tabbar-max-width)', margin: '0 auto',
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          border: 0, borderRadius: 'var(--radius-pill)',
          background: 'var(--accent-1-fill)', color: '#fff',
          fontFamily: 'inherit', fontSize: 16, fontWeight: 700, cursor: 'pointer',
        }}
      >
        {t('discovery.tutorial.continueHint')}
      </button>
    </div>
  )
}
