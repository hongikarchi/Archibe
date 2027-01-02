import { useCallback, useEffect, useState } from 'react'
import { Navigate, useNavigate, useParams } from 'react-router-dom'
import Arch from '../components/Arch.tsx'
import BoardCard from '../components/profile/BoardCard.tsx'
import EmptyState from '../components/EmptyState.tsx'
import PageLogoHeader from '../components/PageLogoHeader.tsx'
import ProfileArch from '../components/profile/ProfileArch.tsx'
import Skeleton from '../components/Skeleton.tsx'
import { getPublicUserProfile } from '../api/profiles.ts'
import { useRoleText } from '../hooks/useRoleText.ts'
import { useTranslation } from '../i18n/index.ts'
import { typeTitle } from '../utils/profileText.ts'
import { userHandle } from '../utils/userIdentity.ts'
import { clearReturn, rememberReturn } from '../utils/loginReturn.ts'
import type { ProfileBoard } from '../types/api.ts'
import btn from '../components/Button.module.css'
import s from './PublicProfilePage.module.css'

/*
 * PublicProfilePage — /user/:userId for someone who is not logged in: what the
 * QR code of a business card opens (DESIGN.md §8.16, "Profile, logged out").
 * No tab bar, counts or links. Outside MainLayout; every request is anonymous.
 */
const PAGE_SIZE = 12

export default function PublicProfilePage() {
  const { userId = '' } = useParams()
  if (!/^\d+$/.test(userId)) return <Navigate to="/login" replace />
  // Keyed: another profile starts from a clean state.
  return <PublicProfile key={userId} userId={userId} />
}

const toBoards = (items: any[] = []): ProfileBoard[] => items.map(b => ({ ...b, board_id: b.project_id }))

function PublicProfile({ userId }: { userId: string }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [user, setUser] = useState<any>(null)
  const [boards, setBoards] = useState<ProfileBoard[]>([])
  const [page, setPage] = useState(1)
  const [hasMore, setHasMore] = useState(false)
  const [error, setError] = useState<'notFound' | 'load' | null>(null)
  const [moreState, setMoreState] = useState<'idle' | 'loading' | 'error'>('idle')
  const [retryKey, setRetryKey] = useState(0)
  const [photoFailed, setPhotoFailed] = useState(false)
  const role = useRoleText(user)

  // Search engines must not list a person's page.
  useEffect(() => {
    const meta = document.createElement('meta')
    meta.name = 'robots'
    meta.content = 'noindex'
    document.head.appendChild(meta)
    return () => meta.remove()
  }, [])

  useEffect(() => {
    let cancelled = false
    setError(null)
    getPublicUserProfile(userId, { boardsPage: 1, boardsPageSize: PAGE_SIZE })
      .then(data => {
        if (cancelled) return
        setUser(data)
        setBoards(toBoards(data.boards?.items))
        setPage(1)
        setHasMore(!!data.boards?.has_more)
      })
      .catch(err => {
        if (!cancelled) setError(err?.status === 404 ? 'notFound' : 'load')
      })
    return () => { cancelled = true }
  }, [userId, retryKey])

  async function loadMore() {
    setMoreState('loading')
    try {
      const data = await getPublicUserProfile(userId, { boardsPage: page + 1, boardsPageSize: PAGE_SIZE })
      const next = toBoards(data.boards?.items)
      setBoards(prev => [...prev, ...next.filter(b => !prev.some(p => p.board_id === b.board_id))])
      setPage(page + 1)
      setHasMore(!!data.boards?.has_more)
      setMoreState('idle')
    } catch {
      setMoreState('error')
    }
  }

  function logIn(returnTo: string) {
    rememberReturn(returnTo)
    navigate('/login', { state: { keepReturn: true } })
  }

  const openBoard = useCallback((boardId: string) => {
    rememberReturn(`/board/${boardId}`)
    navigate('/login', { state: { keepReturn: true } })
  }, [navigate])

  function findMyTaste() {
    clearReturn()
    navigate('/login')
  }

  const typeName = typeTitle(user?.personality?.type_code, t)
  const roleLine = [role, user?.affiliation].filter(Boolean).join(', ')

  return (
    <div className={s.page}>
      <div className={s.scroll}>
        <div className={s.column}>
          <header className={s.header}>
            <PageLogoHeader padding="24px 0 0" />
            <button type="button" className={`${btn.secondary} ${s.login}`} onClick={() => logIn(`/user/${userId}`)}>
              {t('publicProfile.login')}
            </button>
          </header>

          {error ? (
            error === 'load'
              ? <EmptyState title={t('profile.loadError')} actionLabel={t('profile.retry')} onAction={() => setRetryKey(k => k + 1)} />
              : <p className={s.message}>{t('profileB3.profileNotFound')}</p>
          ) : !user ? (
            <div role="status" aria-label={t('profileB3.loadingProfile')}>
              <Skeleton radius="var(--radius-lg)" style={{ height: 200, marginBottom: 16 }} />
              <div className={s.identity}>
                <Skeleton radius="50%" style={{ width: 120, height: 120 }} />
                <Skeleton style={{ width: 140, height: 28, marginTop: 12 }} />
                <Skeleton style={{ width: 100, marginTop: 8 }} />
              </div>
              <div className={s.grid}>
                {[0, 1].map(i => <Skeleton key={i} radius="var(--radius-md)" style={{ height: 'auto', aspectRatio: '2 / 3' }} />)}
              </div>
            </div>
          ) : (
            <main>
              <ProfileArch typeCode={user.personality?.type_code} />
              <div className={s.identity}>
                {user.avatar_url && !photoFailed ? (
                  <img src={user.avatar_url} alt={t('profile.avatarAlt')} className={s.photo} onError={() => setPhotoFailed(true)} />
                ) : (
                  <div className={s.photo} aria-hidden="true">
                    <svg width="44" height="44" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round">
                      <circle cx="12" cy="8" r="4" />
                      <path d="M4 20c0-4 3.6-7 8-7s8 3 8 7" />
                    </svg>
                  </div>
                )}
                <h1 className={s.name}>{userHandle(user)}</h1>
                {roleLine && <p className={s.role}>{roleLine}</p>}
                {typeName && <p className={s.type}>{typeName}</p>}
              </div>

              {boards.length > 0 ? (
                <>
                  <h2 className={s.heading}>{t('publicProfile.boards')}</h2>
                  <div className={s.grid}>
                    {boards.map(board => (
                      <BoardCard key={board.board_id} board={board} onOpen={openBoard} hideVisibility />
                    ))}
                  </div>
                </>
              ) : (
                <p className={s.message}>{t('publicProfile.noBoards')}</p>
              )}

              {hasMore && (
                <div className={s.more}>
                  {moreState === 'error' && <p role="alert">{t('profile.loadError')}</p>}
                  <button type="button" className={btn.secondary} onClick={loadMore} disabled={moreState === 'loading'}>
                    {t('publicProfile.more')}
                  </button>
                </div>
              )}
            </main>
          )}
        </div>
      </div>

      <section className={s.panel} aria-labelledby="public-cta">
        <div className={s.panelInner}>
          <div className={s.pitch}>
            <Arch size={64} white still className={s.panelArch} />
            <div>
              <h2 id="public-cta" className={s.pitchTitle}>{t('publicProfile.ctaTitle')}</h2>
              <p className={s.pitchBody}>{t('publicProfile.ctaBody')}</p>
            </div>
          </div>
          <button type="button" className={s.cta} onClick={findMyTaste}>{t('publicProfile.cta')}</button>
        </div>
      </section>
    </div>
  )
}
