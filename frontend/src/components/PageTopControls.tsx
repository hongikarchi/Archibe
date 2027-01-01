import { useContext, useState } from 'react'
import type { CSSProperties, ReactNode, SyntheticEvent } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'

import { useTheme } from '../hooks/useTheme.ts'
import { useLanguage } from '../hooks/useLanguage.ts'
import { useTranslation } from '../i18n/index.ts'
import { useUnreadNotifications } from '../hooks/useUnreadNotifications.ts'
import { discoveryNavigationGuard } from '../utils/discoveryGuard.ts'
import { PageRefreshContext } from '../context/_pageRefreshContext.ts'
import ConfirmDialog from './ConfirmDialog.tsx'
import FloatingIconButton from './FloatingIconButton.tsx'
import RefreshIcon from './RefreshIcon.tsx'
import SegmentedControl from './SegmentedControl.tsx'
import styles from './PageTopControls.module.css'

/**
 * PageTopControls — the fixed top bar (DESIGN.md §3.2, "Top bar exception").
 * LEFT rail = [`leading` (back), refresh, `trailing` (own-profile settings)],
 * the centre is left to PageLogoHeader's wordmark, RIGHT rail = [`beforeBell`
 * (own-profile share), notification bell with unread badge (hidden on
 * /notifications itself)].
 *
 * Refresh is a soft one (MainLayout remounts the current route, no reload) and
 * passes the Discovery leave guard. `onRefresh` replaces both: the page
 * reloads its own data in place (Discovery keeps its draft). `refresh={false}` where the page's own left
 * button already uses that icon. `confirmRefresh`: ask first (unsaved input).
 * `refreshDisabled`: do nothing (save / upload / generation in flight).
 *
 * `showPreferences` (login and onboarding only, where Settings is not reachable
 * yet): theme pill left and language pill right, no bell. Theme pill is a
 * 2-theme shortcut; "selected" shows only on an exact theme match.
 *
 * Positioning is OWNED by this component. `band` adds a page-colored fade under
 * the rails for pages whose content scrolls beneath them. `onTint`: card-colored
 * circles, for the tinted page behind result cards and the report.
 */
interface PageTopControlsProps {
  leading?: ReactNode
  trailing?: ReactNode
  beforeBell?: ReactNode
  refresh?: boolean
  onRefresh?: () => void
  confirmRefresh?: boolean
  refreshDisabled?: boolean
  showPreferences?: boolean
  band?: boolean
  onTint?: boolean
}

export default function PageTopControls({
  leading = null, trailing = null, beforeBell = null, refresh = true, onRefresh, confirmRefresh = false, refreshDisabled = false,
  showPreferences = false, band = false, onTint = false,
}: PageTopControlsProps) {
  const pageRefresh = useContext(PageRefreshContext)
  const { theme, setTheme } = useTheme()
  const { language, setLanguage } = useLanguage()
  const { t } = useTranslation()
  const navigate = useNavigate()
  const { pathname } = useLocation()
  // Disabled for logged-out / onboarding users: no notification request.
  const { count: unreadCount } = useUnreadNotifications(!showPreferences)
  const unreadBadgeLabel = unreadCount > 9 ? '9+' : String(unreadCount)
  const bellLabel = unreadCount > 0
    ? `${t('profile.notifications')}, ${t('messaging.unreadCount', { n: unreadCount })}`
    : t('profile.notifications')

  const [askRefresh, setAskRefresh] = useState(false)

  const stop = (e: SyntheticEvent) => e.stopPropagation()
  const railClass = onTint ? `${styles.controls} ${styles.onTint}` : styles.controls

  function handleBellClick() {
    // Same Discovery leave-warning gate as TabBar.
    if (discoveryNavigationGuard.check) {
      discoveryNavigationGuard.check('/notifications', () => navigate('/notifications'))
    } else {
      navigate('/notifications')
    }
  }

  function handleRefreshClick() {
    if (onRefresh) {
      onRefresh()
      return
    }
    const proceed = () => {
      if (confirmRefresh) setAskRefresh(true)
      else pageRefresh?.()
    }
    if (discoveryNavigationGuard.check) {
      discoveryNavigationGuard.check('refresh', proceed)
    } else {
      proceed()
    }
  }

  return (
    <>
      {/* Opt-in backing band (`band`): pages whose content scrolls under the
          fixed rails get a page-colored fade so content never visibly collides
          with the transparent round buttons. Click-through, sits under the rails. */}
      {band && <div aria-hidden="true" style={bandStyle} />}
      <div
        onPointerDown={stop}
        onMouseDown={stop}
        onTouchStart={stop}
        className={railClass}
        style={showPreferences ? pillLeftRailStyle : leftRailStyle}
      >
        {leading}
        {!showPreferences && refresh && (onRefresh || pageRefresh) && (
          <FloatingIconButton
            onClick={handleRefreshClick}
            title={t('topbar.refresh')}
            ariaLabel={t('topbar.refresh')}
            disabled={refreshDisabled}
          >
            <RefreshIcon />
          </FloatingIconButton>
        )}
        {trailing}

      {showPreferences && (
        <SegmentedControl
          as="radio"
          variant="pill"
          size="sm"
          pillHeight={22}
          style={pillStyle}
          options={[
            { value: 'github-light', ariaLabel: 'Light theme', icon: (
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round">
                <circle cx="12" cy="12" r="4" />
                <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41" />
              </svg>
            ) },
            { value: 'github-dark', ariaLabel: 'Dark theme', icon: (
              <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
              </svg>
            ) },
          ]}
          value={theme}
          onChange={setTheme}
          optionClassName="pressable"
          optionStyle={(opt, isActive) => tgIconStyle(isActive)}
          highlightStyle={{ background: 'var(--color-bg)', boxShadow: '0 1px 3px rgba(0,0,0,0.14)' }}
          renderOption={(opt) => opt.icon}
        />
      )}
      </div>
      <div
        onPointerDown={stop}
        onMouseDown={stop}
        onTouchStart={stop}
        className={railClass}
        style={showPreferences ? pillRightRailStyle : rightRailStyle}
      >
      {!showPreferences && beforeBell}
      {showPreferences ? (
        <SegmentedControl
          as="radio"
          variant="pill"
          size="sm"
          pillHeight={22}
          style={pillStyle}
          options={[
            { value: 'ko', label: t('login.common.langKo') },
            { value: 'en', label: t('login.common.langEn') },
          ]}
          value={language}
          onChange={setLanguage}
          optionClassName="pressable"
          optionStyle={(opt, isActive) => tgStyle(isActive)}
          highlightStyle={{ background: 'var(--color-bg)', boxShadow: '0 1px 3px rgba(0,0,0,0.14)' }}
          renderOption={(opt) => opt.label}
        />
      ) : pathname !== '/notifications' && (
        <FloatingIconButton
          onClick={handleBellClick}
          title={t('profile.notifications')}
          ariaLabel={bellLabel}
        >
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M6 9a6 6 0 0 1 12 0c0 6 2.5 7 2.5 7h-17S6 15 6 9M10 20h4" />
          </svg>
          {unreadCount > 0 && (
            <span aria-hidden="true" style={badgeStyle}>
              {unreadBadgeLabel}
            </span>
          )}
        </FloatingIconButton>
      )}
      </div>
      {/* Outside the rails: they stop pointer events and sit on their own layer. */}
      <ConfirmDialog
        open={askRefresh}
        title={t('topbar.refreshTitle')}
        body={t('topbar.refreshBody')}
        cancelLabel={t('modalB3.cancel')}
        confirmLabel={t('topbar.refresh')}
        onCancel={() => setAskRefresh(false)}
        onConfirm={() => { setAskRefresh(false); pageRefresh?.() }}
      />
    </>
  )
}

// ── Styles ──────────────────────────────────────────────────────────────────
// Layout / one-off / dynamic values -> inline per DESIGN.md §4. Colors are
// tokens throughout; the one literal is the mock's own selected-state shadow
// (shadows are a §4 exemption).

const railBase: CSSProperties = {
  position: 'fixed',
  zIndex: 300,
  display: 'flex',
  gap: 8,
  alignItems: 'center',
}
// 10 (top) + 44 (circle) = 54 → opaque to ~52, fade out by 64.
const bandStyle: CSSProperties = {
  position: 'fixed',
  top: 0,
  left: 0,
  right: 0,
  height: 64,
  zIndex: 299,
  pointerEvents: 'none',
  background: 'linear-gradient(to bottom, var(--color-bg) 0, var(--color-bg) 52px, transparent 100%)',
}
// 44px circles: top 10 centres them on the wordmark (y = 20 inset + 24 line / 2).
const leftRailStyle: CSSProperties = { ...railBase, top: 10, left: 16 }
const rightRailStyle: CSSProperties = { ...railBase, top: 10, right: 16 }
// 28px preference pills keep their own inset.
const pillLeftRailStyle: CSSProperties = { ...railBase, top: 16, left: 12 }
const pillRightRailStyle: CSSProperties = { ...railBase, top: 16, right: 12 }

const badgeStyle: CSSProperties = {
  position: 'absolute', top: -3, right: -3,
  minWidth: 15, height: 15, padding: '0 4px',
  borderRadius: 999, background: 'var(--accent-1-fill)', color: '#fff',
  fontSize: 'var(--fs-caption)', fontWeight: 700, lineHeight: '15px', textAlign: 'center',
}

const pillStyle: CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  height: 28,
  boxSizing: 'border-box',
  padding: 2,
  background: 'var(--color-surface)',
  border: '1px solid var(--color-border)',
  borderRadius: 'var(--radius-pill)',
}

// Mock .tg base rule, selected state from .tg-ko/.tg-en/.tg-light/.tg-dark.
// Background + box-shadow moved OUT of here — SegmentedControl's shared
// sliding highlight now owns that "selected" chrome (see its `highlightStyle`
// prop at each call site below); this stays foreground-only (color/type),
// matching the split documented in SegmentedControl's docblock.
function tgStyle(selected: boolean): CSSProperties {
  return {
    border: 0,
    background: 'transparent',
    color: selected ? 'var(--color-text)' : 'var(--color-text-muted)',
    fontSize: 'var(--fs-caption)',
    fontWeight: 600,
    letterSpacing: '0.04em',
    cursor: 'pointer',
    borderRadius: 'var(--radius-pill)',
    height: 22,
    padding: '0 8px',
    display: 'flex',
    alignItems: 'center',
    fontFamily: 'inherit',
    lineHeight: 1,
  }
}

// Mock .tg.tgi icon-only variant — same base, tighter horizontal padding.
function tgIconStyle(selected: boolean): CSSProperties {
  return { ...tgStyle(selected), padding: '0 6px' }
}
