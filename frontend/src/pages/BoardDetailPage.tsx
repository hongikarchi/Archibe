import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { useBoard, useBoardSessionResult } from '../hooks/useBoard.ts'
import { useBoardEdit } from '../hooks/useBoardEdit.ts'
import { useBoardReaction } from '../hooks/useBoardReaction.ts'
import BuildingTile from './boardDetail/BuildingTile.tsx'
import tileStyles from './boardDetail/BuildingTile.module.css'
import BoardCover from './boardDetail/BoardCover.tsx'
import EditActionBar from './boardDetail/EditActionBar.tsx'
import { useGoBack } from '../hooks/useGoBack.ts'
import { useTranslation } from '../i18n/index.ts'
import { isAiName, localizeReport } from '../utils/reportText.ts'
import { resolveCoverTitle, isNameDirty, isTitleFromPersona } from '../utils/boardCoverTitle.ts'
import s from './BoardDetailPage.module.css'
import {
  OwnerMeta, ViewerMeta, OwnerTools, ViewerTools, TitleEdit, EditGrid, DeleteFooter,
} from './boardReport/BoardReportParts.tsx'
import {
  ReportScope, ReportSection, ReportHero, ReportHeading, RecommendationsSection, ArchitectsSection,
} from '../components/PersonaReportPage.tsx'
import Toast from '../components/Toast.tsx'
import BoardLikers from '../components/BoardLikers.tsx'
import { shareBoardLink, shareContent } from '../utils/shareBoard.ts'
import { describePersonaArch } from '../utils/personaArch.ts'
import PageShell from '../components/PageShell.tsx'
import PageBackButton from '../components/PageBackButton.tsx'
import PageTopControls from '../components/PageTopControls.tsx'
import PageLogoHeader from '../components/PageLogoHeader.tsx'
import EmptyState from '../components/EmptyState.tsx'
import Skeleton from '../components/Skeleton.tsx'

const TOAST_MS = 2000
const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i

// `boardData` (optional): the useBoard() result already loaded by BoardRoute
// (with fetchResult:false); when given, this page skips its own board fetch and
// loads only the owner-only session result. Standalone use still works.
export default function BoardDetailPage({ boardData, onResume }) {
  const navigate = useNavigate()
  const goBack = useGoBack('/')
  const { t, language } = useTranslation()
  const rawBoardId = useParams().boardId
  const boardId = UUID_RE.test(String(rawBoardId || '')) ? rawBoardId : null
  const own = useBoard(boardId, { enabled: !boardData })
  const injected = useBoardSessionResult(boardData?.board, !!boardData)
  const { board, recommendedArchitects, loading, error } = boardData || own
  const hookRecommended = boardData ? injected.recommended : own.recommended
  const resultLoading = boardData ? injected.resultLoading : own.resultLoading

  const viewerId = sessionStorage.getItem('archithon_user')
  const boardOwnerId = board?.user?.user_id ?? board?.owner?.user_id
  const isOwner = !!viewerId && String(boardOwnerId) === String(viewerId)
  const [toast, setToast] = useState(null)
  const toastTimer = useRef(null)
  useEffect(() => () => clearTimeout(toastTimer.current), [])
  const showToast = useCallback(text => {
    setToast({ text, key: Date.now() })
    clearTimeout(toastTimer.current)
    toastTimer.current = setTimeout(() => setToast(null), TOAST_MS)
  }, [])

  const {
    isReacted, reactionCount, isPending: isReactionPending, error: reactionError, toggle: handleToggleReaction,
  } = useBoardReaction(board)
  // Owner edit state + handlers (shared with the merged report page).
  const {
    localName, nameDraft, setNameDraft, isEditMode, selectedIds, busy, lastMsgOn, visibilityPending,
    localBuildings, visibility,
    enterEditMode, exitEditMode, saveEdits,
    handleToggleBuildingSelect, handleToggleVisibility, handleDeleteBoard,
  } = useBoardEdit({
    boardId, board, isOwner,
    getFallbackTitle: () => coverTitle,
    showToast,
  })

  function handleNavigateToOwner() {
    if (!board?.user?.user_id) return
    navigate(`/user/${board.user.user_id}`)
  }

  function handleShare() {
    const report = localizeReport(board?.final_report, language)
    shareBoardLink({
      ...shareContent({
        name: localName || board?.name, defaultName: t('board.defaultName'),
        personaType: report?.persona_type, aiMark: isAiName(report) ? t('ai.shareMark') : undefined,
        archSentence: describePersonaArch(board?.persona_arch, language),
      }),
      onCopied: () => showToast(t('board.linkCopied')),
      onCopyFailed: () => showToast(t('board.copyFailed')),
    })
  }

  const isPublic = !board || visibility === 'public'
  const buildings = localBuildings ?? board?.buildings ?? []
  // Recommendations: predicted likes, capped at 20 (owner only; viewers get none).
  const recommended = isOwner ? hookRecommended.slice(0, 20) : []
  const finalReport = board?.final_report || null
  // Notice: deleting buildings makes the persona report need regeneration.
  const showRegenNotice = selectedIds.size > 0 && !!board?.final_report
  const showBuildingsSkeleton = loading && buildings.length === 0
  const boardName = localName || board?.name || ''
  // Header needs the real board to decide owner vs viewer — without this gate
  // the viewer rows flash briefly before `board` arrives.
  const headerLoading = loading && !board
  const report = finalReport ? localizeReport(finalReport, language) : null
  const coverTitle = resolveCoverTitle({
    boardName,
    personaType: report?.persona_type,
    defaultName: t('board.defaultName'),
  })
  const canSaveName = isOwner && isEditMode && isNameDirty(nameDraft, localName || coverTitle)
  const likers = boardId && board ? (
    <BoardLikers projectId={boardId} reactionCount={reactionCount} reacted={isReacted} pending={isReactionPending} showCount={isOwner} />
  ) : null

  return (
    <PageShell
      width="medium"
      className={s.scroll}
      // The report column owns its gutter (28px) via --rp-gutter inside ReportScope.
      contentStyle={{ padding: 0 }}
      chrome={
        <>
          <PageTopControls
            leading={<PageBackButton inline onClick={goBack} label={t('board.back')} />}
            confirmRefresh={canSaveName || (isEditMode && selectedIds.size > 0)}
            refreshDisabled={!!busy || visibilityPending}
          />
          <PageLogoHeader />
        </>
      }
    >
      <ReportScope>
        {/* Cover card: image + title only (meta / owner controls live in the rows below). */}
        <div style={{ padding: '20px var(--rp-gutter) 0' }}>
          {headerLoading ? (
            <Skeleton radius="var(--radius-md)" style={{ height: 'auto', aspectRatio: '4 / 3' }} />
          ) : (
            <BoardCover
              arch={board?.persona_arch}
              aiTitle={isAiName(report) && isTitleFromPersona({ boardName, personaType: report?.persona_type })}
              title={coverTitle}
            />
          )}
        </div>

        <ReportHero afterCover>
          {headerLoading ? (
            <Skeleton width="80%" height={20} radius="var(--radius-xs)" />
          ) : isOwner ? (
            <>
              <OwnerMeta
                isPublic={isPublic}
                buildingCount={buildings.length}
                reactionCount={reactionCount}
                onToggleVisibility={next => {
                  handleToggleVisibility(next)
                  showToast(t(next === 'public' ? 'board.nowPublic' : 'board.nowPrivate'))
                }}
                disabled={!board}
              />
              {isEditMode && (
                <TitleEdit
                  value={nameDraft}
                  onChange={setNameDraft}
                  onCommit={() => saveEdits({ deleting: false })}
                  onCancel={exitEditMode}
                  canSave={canSaveName}
                  busy={busy}
                />
              )}
              <OwnerTools
                onResume={onResume ? () => onResume(board?.board_id) : null}
                resumeDisabled={!board || isEditMode}
                isEditMode={isEditMode}
                editDisabled={!board || !!busy}
                onToggleEdit={isEditMode ? exitEditMode : enterEditMode}
                onShare={handleShare}
              />
              {likers}
            </>
          ) : (
            <>
              <ViewerMeta
                owner={board?.user}
                isPublic={isPublic}
                buildingCount={buildings.length}
                onOpenOwner={handleNavigateToOwner}
              />
              <ViewerTools
                isReacted={isReacted}
                reactionCount={reactionCount}
                pending={isReactionPending || !board}
                error={reactionError}
                onToggleReaction={handleToggleReaction}
                onShare={handleShare}
              />
              {likers}
            </>
          )}
        </ReportHero>

        {/* Liked buildings — existing BuildingTile grid. */}
        {isOwner && isEditMode && buildings.length > 0 ? (
          <EditGrid buildings={buildings} selectedIds={selectedIds} onToggleSelect={handleToggleBuildingSelect} />
        ) : (
          <ReportSection>
            <ReportHeading count={buildings.length > 0 ? buildings.length : null}>{t('board.buildingsTitle')}</ReportHeading>
            {showBuildingsSkeleton ? (
              <div className={tileStyles.grid}>
                {[1, 2, 3, 4].map(i => (
                  <Skeleton key={i} radius="var(--radius-md)" style={{ height: 'auto', aspectRatio: '3 / 4' }} />
                ))}
              </div>
            ) : buildings.length === 0 ? (
              <EmptyState
                icon={
                  <svg width="48" height="48" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round" style={{ opacity: 0.5, color: 'var(--color-text-muted)' }}>
                    <rect x="3" y="3" width="18" height="18" rx="2" ry="2"></rect>
                    <circle cx="8.5" cy="8.5" r="1.5"></circle>
                    <polyline points="21 15 16 10 5 21"></polyline>
                  </svg>
                }
                title={error?.message || t('board.emptyBoard')}
              />
            ) : (
              <div className={tileStyles.grid}>
                {buildings.map(building => {
                  const bid = building.image_id || building.canonical_bld_id || building.building_id || building.id
                  return (
                    <BuildingTile
                      key={bid}
                      building={building}
                      isEditMode={false}
                      isSelected={false}
                      onToggleSelect={handleToggleBuildingSelect}
                    />
                  )
                })}
              </div>
            )}
          </ReportSection>
        )}

        {/* Recommendations + recommended architects: owner only, same sections as the persona report. */}
        {isOwner && resultLoading && recommended.length === 0 && (
          <ReportSection>
            <ReportHeading>{t('results.recTitle')}</ReportHeading>
            <div className={tileStyles.grid}>
              {[1, 2].map(i => (
                <Skeleton key={i} radius="var(--radius-md)" style={{ height: 'auto', aspectRatio: '3 / 4' }} />
              ))}
            </div>
          </ReportSection>
        )}
        <RecommendationsSection
          recommendations={recommended}
          onOpenBuilding={card => navigate('/buildings/' + card.image_id)}
        />
        {isOwner && (
          <ArchitectsSection
            architects={recommendedArchitects || []}
            onOpenArchitect={id => navigate('/architects/' + id)}
          />
        )}

        {isOwner && board && <DeleteFooter onDelete={handleDeleteBoard} />}
      </ReportScope>

      <Toast message={toast} />

      {/* Edit mode floating action bar (persona-report mock `editBar`). */}
      {isEditMode && (
        <EditActionBar
          lastMsgOn={lastMsgOn}
          regenNotice={showRegenNotice ? t('board.deleteRegenNotice') : null}
          selectedCount={selectedIds.size}
          busy={busy}
          onCancel={exitEditMode}
          onDelete={() => saveEdits({ deleting: true })}
        />
      )}
    </PageShell>
  )
}
