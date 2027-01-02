import { useRef, useState, useEffect } from 'react'
import SwipeCard from '../components/SwipeCard.tsx'
import { useCardSize } from '../hooks/useCardSize.ts'
import SwipeGestureFrame from '../components/SwipeGestureFrame.tsx'
import CardSkeleton from '../components/CardSkeleton.tsx'
import SwipeDeck from '../components/SwipeDeck.tsx'
import { SWIPE_PREVENT_ALL } from '../components/swipeGestureConfig.ts'
import { isActionCard } from '../utils/appHelpers.ts'
import { useSwipeOrchestration } from '../hooks/useSwipeOrchestration.ts'
import { useKeyboardSwipe } from '../hooks/useKeyboardSwipe.ts'
import { useTranslation } from '../i18n/index.ts'
import PageLogoHeader from '../components/PageLogoHeader.tsx'
import PageTopControls from '../components/PageTopControls.tsx'
import RefreshIcon from '../components/RefreshIcon.tsx'
import FloatingIconButton from '../components/FloatingIconButton.tsx'
import FinishReportButton from '../components/FinishReportButton.tsx'
import ProgressBar from '../components/ProgressBar.tsx'
import ConfirmDialog from '../components/ConfirmDialog.tsx'
import StageCard from '../components/StageCard.tsx'
import Arch from '../components/Arch.tsx'
import btn from '../components/Button.module.css'
import { useCardLeanSource } from '../hooks/useCardLean.ts'

/* ── ActionCard ──────────────────────────────────────────────────────────── */
// Rendered when card_type === 'action' (backend-emitted when session converges).
// Right swipe or button = view the taste report, left = keep exploring. Without
// `onSwipe` it is the hidden under-card: its buttons leave the tab order.
// Copy comes only from i18n: the backend's action_card_message / _subtitle are
// intentionally ignored (its subtitle repeats the button labels).
function ActionCard({ leanStore, onSwipe }) {
  const { t } = useTranslation()
  const button = (dir, label) => (
    <button
      type="button"
      className={`${btn.cta} pressable`}
      tabIndex={onSwipe ? undefined : -1}
      onClick={() => onSwipe?.(dir)}
    >
      {label}
    </button>
  )
  return (
    <StageCard
      leanStore={leanStore}
      rock={!!onSwipe}
      mood="happy"
      title={t('swipe.actionCard.message')}
      body={t('swipe.actionCard.subtitle')}
      actions={<>
        {button('left', t('swipe.actionCard.keep'))}
        {button('right', t('swipe.actionCard.report'))}
      </>}
    />
  )
}

/* ── ConfidenceBar (swipe progress toward Aha! moment) ──────────────────── */
const TARGET_SWIPES = 15 // Product promise: 10-15 swipes → Aha!

function ConfidenceBar({ phase, progress }: { phase: any; progress: any }) {
  const { t } = useTranslation()
  // Driven purely by swipe count, not confidence. Capped at 95 until converged.
  const swipeCount = progress?.swipe_count ?? 0
  let pct = Math.min(Math.round((swipeCount / TARGET_SWIPES) * 100), 95)
  let stageLabel

  if (phase === 'converged' || phase === 'completed') {
    pct = 100
    stageLabel = t('swipe.stage.found')
  } else if (phase === 'analyzing') {
    stageLabel = t('swipe.stage.tuning')
  } else if (phase === 'exploring') {
    stageLabel = t('swipe.stage.exploring')
  } else {
    // Unknown / loading phase
    stageLabel = t('swipe.stage.calibrating')
  }

  return <ProgressBar label={stageLabel} valueText={`${pct}%`} value={pct} />
}

/* ── Confirm dialogs ─────────────────────────────────────────────────────── */
function ExitConfirmPopup({ onNewProject, onHome, onCancel }) {
  const { t } = useTranslation()
  return (
    <ConfirmDialog
      open
      focusConfirm
      title={t('swipe.exitConfirm.title')}
      body={t('swipe.exitConfirm.body')}
      confirmLabel={t('swipe.exitConfirm.newProject')}
      onConfirm={onNewProject}
      middle={{ label: t('swipe.exitConfirm.home'), onClick: onHome }}
      cancelLabel={t('swipe.exitConfirm.cancel')}
      onCancel={onCancel}
    />
  )
}

function DismissConfirmPopup({ onConfirm, onCancel }) {
  const { t } = useTranslation()
  return (
    <ConfirmDialog
      open
      focusConfirm
      title={t('swipe.dismissConfirm.title')}
      body={t('swipe.dismissConfirm.body')}
      confirmLabel={t('swipe.dismissConfirm.skip')}
      onConfirm={onConfirm}
      cancelLabel={t('swipe.dismissConfirm.cancel')}
      onCancel={onCancel}
    />
  )
}

/* ── SwipePage ───────────────────────────────────────────────────────────── */
export default function SwipePage({
  currentCard, cardResetToken = 0, progress, isCompleted, isLoading, isResultLoading = false,
  keepExploringChosen = false,
  onSwipe, onViewResults,
  onExitToNewProject, onExitToHome,
  nextCard = null,
}) {
  const { t } = useTranslation()
  const { width: CARD_WIDTH } = useCardSize()
  const cardRef = useRef(null)
  const swipedCardId = useRef(null)
  const hasShownDismissTutorial = useRef(!!localStorage.getItem('archithon_dismiss_tutorial_seen'))
  const pendingDismissDir = useRef(null)
  const [localResetTick, setLocalResetTick] = useState(0)
  // Drag lean of the action card (external store: no re-render mid-drag).
  const actionLean = useCardLeanSource()
  const resetActionLean = actionLean.reset
  useEffect(() => { resetActionLean() }, [currentCard?.image_id, cardResetToken, localResetTick, resetActionLean])
  const [showExitConfirm, setShowExitConfirm] = useState(false)
  const [showDismissConfirm, setShowDismissConfirm] = useState(false)
  // FRONT-UX-14-SIMPLIFY — scopes the recovery-remount key suffix to the
  // SPECIFIC card a reset fired on. cardResetToken/localResetTick are
  // monotonic counters that never reset to 0 — if the suffix were applied
  // unconditionally whenever `resetTick` is truthy, every card AFTER the
  // first-ever recovery would carry a stale `-rN` suffix forever, permanently
  // mismatching the under-card's key and defeating the DOM-reuse promotion
  // fix. Captured at render time (not in an effect — an effect fires one
  // render late, after the remount already needed to happen) whenever the
  // token pair changes, tagged with the CURRENT top card's id.
  const resetRef = useRef({ t: cardResetToken, l: localResetTick, id: null })
  if (resetRef.current.t !== cardResetToken || resetRef.current.l !== localResetTick) {
    resetRef.current = { t: cardResetToken, l: localResetTick, id: currentCard?.image_id }
  }

  const phase            = progress?.phase
  const filter_relaxed   = progress?.filter_relaxed || false
  // isAt100: show the top "Finish & View Report" button once the user has
  // PASSED the action card (keepExploringChosen) or the pool is exhausted
  // (isCompleted). Order on a fresh session: converge → action card →
  // left-swipe sets keepExploringChosen → button appears. On resume,
  // keepExploringChosen is restored from backend action_card_shown
  // (App.jsx applySessionResponse) so the button shows immediately.
  // Stranding fix: a dislike-heavy session may never converge (no action card
  // ever shown) and isCompleted never flips — without this clause the user has
  // NO exit to the results page at all. Once swipeCount overshoots the target
  // by 5, surface the button regardless of convergence state (still a button,
  // not auto-navigation — the user must choose to leave).
  const swipeCount = progress?.swipe_count ?? 0
  const targetSwipes = Math.max(1, progress?.target_swipes ?? 10)
  const isAt100 = keepExploringChosen || isCompleted || swipeCount >= targetSwipes + 5

  const { pendingActionRef: pendingAction, onTinderSwipe, onCardLeftScreen } = useSwipeOrchestration({
    likeAction: 'like',
    dismissAction: 'dislike',
    onBeforeSwipe: (dir) => {
      // F4: intercept first-ever left swipe to show dismiss tutorial.
      // Skip for action cards — left-swipe on an action card means "keep exploring",
      // not "skip this building", so the dismiss tutorial is not applicable.
      if (dir === 'left' && !hasShownDismissTutorial.current && !isActionCard(currentCard)) {
        // Restore card to center BEFORE showing popup so cancel path has no flicker
        cardRef.current?.restoreCard()
        pendingDismissDir.current = dir
        swipedCardId.current = null
        setShowDismissConfirm(true)
        return true  // intercepted
      }
      swipedCardId.current = currentCard?.image_id
      return false
    },
    onCommit: (action) => onSwipe(action),
  })

  const isSwipeBlocked = () =>
    !!(isLoading || !cardRef.current || !currentCard || showExitConfirm ||
       showDismissConfirm || pendingAction.current || swipedCardId.current === currentCard?.image_id)

  // Arrow keys and the action card's buttons: the same path as a drag.
  function swipeTopCard(dir: string) {
    if (isSwipeBlocked()) return
    if (dir === 'left' && !hasShownDismissTutorial.current && !isActionCard(currentCard)) {
      pendingDismissDir.current = dir
      setShowDismissConfirm(true)
      return
    }
    swipedCardId.current = currentCard?.image_id
    pendingAction.current = dir === 'right' ? 'like' : 'dislike'
    cardRef.current.swipe(dir)
  }

  useKeyboardSwipe({ onSwipe: swipeTopCard, guardCondition: isSwipeBlocked })

  function handleDismissConfirm() {
    hasShownDismissTutorial.current = true
    localStorage.setItem('archithon_dismiss_tutorial_seen', '1')
    setShowDismissConfirm(false)
    const dir = pendingDismissDir.current
    pendingDismissDir.current = null
    if (dir && cardRef.current) {
      pendingAction.current = 'dislike'
      swipedCardId.current = currentCard?.image_id
      cardRef.current.swipe('left')
    }
  }

  function handleDismissCancel() {
    pendingDismissDir.current = null
    pendingAction.current = null
    swipedCardId.current = null
    setShowDismissConfirm(false)
    // Force TinderCard remount to restore card to center
    setLocalResetTick(n => n + 1)
  }

  // When cardResetToken changes the TinderCard was force-remounted after a
  // locked swipe. Clear the guard refs so the same card can be swiped again.
  useEffect(() => {
    swipedCardId.current = null
    pendingAction.current = null
  }, [cardResetToken]) // eslint-disable-line react-hooks/exhaustive-deps

  if (!isLoading && !currentCard) {
    // Pool exhausted (or is_analysis_completed with no next card).
    // Top "Finish & View Report" button (isAt100) is always visible here.
    // Show a brief inline prompt; no full-screen takeover.
    return (
      <div style={{
        height: 'var(--page-height)',
        overflow: 'hidden',
        background: 'var(--color-bg)',
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        // + 58px: reserves the fixed bottom Finish button (50px + 8px gap)
        padding: '20px 16px calc(var(--tabbar-clearance) + 58px)',
        position: 'relative',
      }}>
        <PageTopControls
          refresh={false}
          leading={
            <FloatingIconButton
              onClick={() => setShowExitConfirm(true)}
              ariaLabel={t('swipe.exitSession')}
            >
              <RefreshIcon />
            </FloatingIconButton>
          }
        />

        {/* Header / confidence bar — Arch|ibe logo (DESIGN.md-mock parity, taste-swipe.html) */}
        <div style={{ textAlign: 'center', width: '100%' }}>
          <PageLogoHeader padding="0 0 6px" marginBottom={16} />
          <div style={{ maxWidth: CARD_WIDTH, margin: '0 auto' }}>
            <ConfidenceBar phase={phase} progress={progress} />
          </div>
        </div>

        {/* Finish button + empty-deck notice */}
        <div style={{
          flex: 1,
          display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center',
          gap: 16, width: '100%',
        }}>
          <div style={{ width: CARD_WIDTH, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 16 }}>
            <Arch size={96} />
            <FinishReportButton
              onClick={onViewResults}
              disabled={isResultLoading}
              loading={isResultLoading}
              pinned
            />
            <p style={{
              color: 'var(--color-text-dim)',
              fontSize: 'var(--fs-body)',
              textAlign: 'center',
              margin: 0,
              lineHeight: 1.5,
            }}>
              {t('swipe.emptyDeck')}
            </p>
          </div>
        </div>

        {showExitConfirm && (
          <ExitConfirmPopup
            onNewProject={() => { setShowExitConfirm(false); onExitToNewProject?.() }}
            onHome={() => { setShowExitConfirm(false); onExitToHome?.() }}
            onCancel={() => setShowExitConfirm(false)}
          />
        )}
      </div>
    )
  }

  return (
    <>
      <PageTopControls
          refresh={false}
          leading={
            <FloatingIconButton
              onClick={() => setShowExitConfirm(true)}
              ariaLabel={t('swipe.exitSession')}
            >
              <RefreshIcon />
            </FloatingIconButton>
          }
        />

      {showExitConfirm && (
        <ExitConfirmPopup
          onNewProject={() => { setShowExitConfirm(false); onExitToNewProject?.() }}
          onHome={() => { setShowExitConfirm(false); onExitToHome?.() }}
          onCancel={() => setShowExitConfirm(false)}
        />
      )}

      {showDismissConfirm && (
        <DismissConfirmPopup
          onConfirm={handleDismissConfirm}
          onCancel={handleDismissCancel}
        />
      )}

      <div style={{
        display: 'flex', flexDirection: 'column', alignItems: 'center',
        justifyContent: 'flex-start', height: 'var(--page-height)', overflow: 'hidden',
        background: 'var(--color-bg)',
        // + 58px once the fixed bottom Finish button shows (50px + 8px gap)
        padding: `20px 16px calc(var(--tabbar-clearance) + ${isAt100 ? 58 : 0}px)`,
        position: 'relative',
      }}>

        {/* Header — Arch|ibe logo (DESIGN.md-mock parity, taste-swipe.html) */}
        <div style={{ textAlign: 'center', width: '100%' }}>
          <PageLogoHeader padding="0 0 6px" marginBottom={16} />
          <div style={{ maxWidth: CARD_WIDTH, margin: '0 auto' }}>
            <ConfidenceBar phase={phase} progress={progress} />
            {filter_relaxed && (
              <p style={{ color: 'var(--color-text-dim)', fontSize: 'var(--fs-caption)', marginTop: 6, textAlign: 'center' }}>
                {t('swipe.filterRelaxed')}
              </p>
            )}
          </div>
        </div>

        {/* Card + finish button — vertically centered in remaining space */}
        <div style={{
          flex: 1,
          display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center',
          gap: 12, width: '100%',
        }}>

        {isAt100 && (
          <FinishReportButton
            onClick={onViewResults}
            disabled={isResultLoading}
            loading={isResultLoading}
            reopen={phase === 'converged' || phase === 'completed'}
          />
        )}

        {/* Card */}
        <SwipeDeck active={!!currentCard} tone={isActionCard(currentCard) ? 'accent' : undefined}>
          {currentCard ? (
            <>
              {/* FRONT-UX-14-SIMPLIFY — full-size under-card stack. Render the
                  top card AND the next real card (guarded off for action-card
                  tops, mirroring the old nextCard={...isActionCard?null}
                  condition) in IDENTICAL wrapper shapes so React reuses the
                  DOM node when a card moves from under-slot to top-slot
                  (key = image_id only — no remount). The under card finishes
                  its LQIP->main image load while hidden (pointerEvents:none,
                  aria-hidden), and promotion is a pure zIndex/prop flip. */}
              {[
                (!isActionCard(currentCard) ? nextCard : null),
                currentCard,
              ].filter(Boolean).map(card => {
                const isTop = card === currentCard
                // Scope the recovery-remount suffix to the exact card the
                // reset fired on (see resetRef comment above) so normal
                // promotion (under -> top) never remounts.
                const resetSuffix = (isTop && resetRef.current.id === card.image_id)
                  ? `-r${cardResetToken}_${localResetTick}`
                  : ''
                return (
                  <div
                    key={card.image_id}
                    style={{
                      position: 'absolute', inset: 0,
                      zIndex: isTop ? 5 : 4,
                      pointerEvents: isTop ? 'auto' : 'none',
                    }}
                    aria-hidden={!isTop}
                  >
                    <SwipeGestureFrame
                      ref={isTop ? cardRef : null}
                      key={`${card.image_id}${resetSuffix}`}
                      onSwipe={isTop ? onTinderSwipe : undefined}
                      onCardLeftScreen={isTop ? onCardLeftScreen : undefined}
                      preventSwipe={isTop ? undefined : SWIPE_PREVENT_ALL}
                      onSwipeRequirementFulfilled={isTop && isActionCard(card) ? actionLean.onFulfilled : undefined}
                      onSwipeRequirementUnfulfilled={isTop && isActionCard(card) ? actionLean.onUnfulfilled : undefined}
                    >
                      {isActionCard(card) ? (
                        <ActionCard
                          leanStore={isTop ? actionLean.store : undefined}
                          onSwipe={isTop ? swipeTopCard : undefined}
                        />
                      ) : (
                        <SwipeCard
                          card={card}
                          onGalleryClose={() => {}}
                        />
                      )}
                    </SwipeGestureFrame>
                  </div>
                )
              })}
              {isLoading && (
                <div style={{
                  position: 'absolute', top: 0, left: 0, width: '100%', height: '100%',
                  display: 'flex', alignItems: 'center', justifyContent: 'center',
                  borderRadius: isActionCard(currentCard) ? 'var(--radius-lg)' : 'var(--radius-md)',
                  background: 'rgba(0,0,0,0.15)', pointerEvents: 'none',
                  zIndex: 6,
                }}>
                  <div style={{
                    width: 32, height: 32, borderRadius: '50%',
                    border: '3px solid rgba(255,255,255,0.2)',
                    borderTopColor: '#fff',
                    animation: 'spin 0.8s linear infinite',
                  }} />
                </div>
              )}
            </>
          ) : isLoading ? (
            <CardSkeleton />
          ) : null}
        </SwipeDeck>

        </div>{/* end center wrapper */}

      </div>
    </>
  )
}
