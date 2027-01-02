import { Fragment, Suspense, useCallback, useState } from 'react'
import { Outlet, useLocation, useNavigate } from 'react-router-dom'
import TabBar from '../components/TabBar.tsx'
import DebugOverlay from '../components/DebugOverlay.tsx'
import RouteFallback from '../components/RouteFallback.tsx'
import { SwipePage } from '../lazyPages.ts'
import PageTopControls from '../components/PageTopControls.tsx'
import { PageRefreshContext } from '../context/_pageRefreshContext.ts'
import { refreshUnreadNotifications } from '../hooks/useUnreadNotifications.ts'
import { refreshUnreadMessages } from '../hooks/useUnreadMessages.ts'

interface MainLayoutProps {
  userId?: string | number | null
  activeProject?: { projectName?: string; sessionId?: string | null; [key: string]: unknown } | null
  activeProjectId?: string | number | null
  currentCard?: unknown
  cardResetToken?: unknown
  sessionProgress?: {
    current_round?: number; total_rounds?: number; phase?: string
    like_count?: number; confidence?: number; can_continue?: boolean
    [key: string]: unknown
  } | null
  isSessionCompleted?: boolean
  isSwipeLoading?: boolean
  isResultLoading?: boolean
  keepExploringChosen?: boolean
  // TODO(ts): tighten handler signatures once SwipePage is typed
  onSwipe?: (...args: any[]) => void
  onViewResults?: (...args: any[]) => void
  onExitToNewProject?: (...args: any[]) => void
  onExitToHome?: (...args: any[]) => void
  nextCard?: unknown
}

export default function MainLayout({
  userId,
  activeProject, activeProjectId,
  currentCard, cardResetToken, sessionProgress, isSessionCompleted, isSwipeLoading, isResultLoading,
  keepExploringChosen,
  onSwipe, onViewResults,
  onExitToNewProject, onExitToHome,
  nextCard = null,
}: MainLayoutProps) {
  const location = useLocation()
  const navigate = useNavigate()
  const pathname = location.pathname

  const isSwipe = pathname === '/swipe'

  // Top-bar refresh: a new key remounts only the routed page, which refetches.
  // URL, location.state, App state and the always-mounted SwipePage are kept.
  const [refreshKey, setRefreshKey] = useState(0)
  const refreshPage = useCallback(() => {
    setRefreshKey(k => k + 1)
    refreshUnreadNotifications({ force: true })
    refreshUnreadMessages({ force: true })
  }, [])

  // PageTopControls (the fixed top bar) is rendered per page; MainLayout only
  // renders it for its own inline "no active project" screen below, which has
  // no page component of its own.

  return (
    <PageRefreshContext.Provider value={refreshPage}>
    <div style={{ height: '100vh', overflow: 'hidden' }}>

      {/* Home sub-routes — only visible when not on swipe */}
      <div style={{ display: !isSwipe ? 'block' : 'none' }}>
        <Suspense fallback={<RouteFallback />}>
          <Fragment key={refreshKey}>
            <Outlet />
          </Fragment>
        </Suspense>
      </div>

      {/* SwipePage — always mounted, shown/hidden via display */}
      <div
        data-offscreen={isSwipe && activeProject ? undefined : ''}
        style={{ display: isSwipe && activeProject ? 'block' : 'none' }}
      >
        <Suspense fallback={isSwipe && activeProject ? <RouteFallback /> : null}>
        <SwipePage
          key={activeProjectId}
          currentCard={currentCard}
          cardResetToken={cardResetToken}
          progress={sessionProgress}
          isCompleted={isSessionCompleted}
          isLoading={isSwipeLoading}
          isResultLoading={isResultLoading}
          keepExploringChosen={keepExploringChosen}
          projectName={activeProject?.projectName}
          onSwipe={onSwipe}
          onViewResults={onViewResults}
          onExitToNewProject={onExitToNewProject}
          onExitToHome={onExitToHome}
          nextCard={nextCard}
        />
        </Suspense>
      </div>

      {/* No active project on swipe tab */}
      {isSwipe && !activeProject && (
        <>
          <PageTopControls refresh={false} />
          <div style={{
            height: 'var(--page-height)', background: 'var(--color-bg)', display: 'flex',
            flexDirection: 'column', alignItems: 'center', justifyContent: 'center',
            gap: 12, padding: '24px 24px var(--tabbar-clearance)',
          }}>
            <div style={{ fontSize: 48 }}>🃏</div>
            <p style={{ fontSize: 16, fontWeight: 700, margin: 0, letterSpacing: '0.2em', color: 'var(--color-text)' }}>ARCHIBE</p>
            <p style={{ color: 'var(--color-text-dim)', fontSize: 13 }}>Start a taste analysis to begin swiping</p>
            <button
              onClick={() => navigate('/search')}
              style={{
                marginTop: 8, padding: '12px 28px', borderRadius: 'var(--radius-pill)',
                background: 'var(--accent-1-fill)',
                color: '#fff', fontSize: 14, fontWeight: 600,
                border: 'none', cursor: 'pointer', fontFamily: 'inherit',
              }}
            >
              Start Taste Analysis
            </button>
          </div>
        </>
      )}

      {typeof window !== 'undefined' && ((window as unknown as { __debugMode?: boolean }).__debugMode || localStorage.getItem('__debugMode') === 'true') && (
        <DebugOverlay
          userId={userId}
          swipeDebug={undefined}
          session={sessionProgress ? {
            id: activeProject?.sessionId || null,
            round: sessionProgress.current_round,
            total: sessionProgress.total_rounds,
            phase: sessionProgress.phase,
            like_count: sessionProgress.like_count,
            confidence: sessionProgress.confidence,
            can_continue: sessionProgress.can_continue,
          } : null}
        />
      )}

      <TabBar />
    </div>
    </PageRefreshContext.Provider>
  )
}
