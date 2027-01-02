import { useEffect, useId, useState } from 'react'
import Modal from '../Modal.tsx'
import BusinessCard from './BusinessCard.tsx'
import { useRoleText } from '../../hooks/useRoleText.ts'
import { useTranslation } from '../../i18n/index.ts'
import { typeTitle } from '../../utils/profileText.ts'
import { userHandle } from '../../utils/userIdentity.ts'
import type { ProfileUser } from '../../types/api.ts'
import btn from '../Button.module.css'
import s from './BusinessCardSheet.module.css'

/*
 * BusinessCardSheet — "내 명함" (DESIGN.md §8.17): the card, then "링크 복사" and
 * "공유하기" (the share button only where the browser can share).
 */
interface BusinessCardSheetProps {
  user: ProfileUser & { handle?: string; display_name?: string; personality?: { type_code?: string } | null }
  onClose: () => void
}

export default function BusinessCardSheet({ user, onClose }: BusinessCardSheetProps) {
  const { t } = useTranslation()
  const role = useRoleText(user)
  const hintId = useId()
  const [flipped, setFlipped] = useState(false)
  const [copy, setCopy] = useState<'idle' | 'copied' | 'copyFailed'>('idle')

  useEffect(() => {
    if (copy === 'idle') return undefined
    const timer = setTimeout(() => setCopy('idle'), 2000)
    return () => clearTimeout(timer)
  }, [copy])

  const name = userHandle(user)
  const url = `${window.location.origin}/user/${user.user_id}`
  const canShare = typeof navigator.share === 'function'

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(url)
      setCopy('copied')
    } catch {
      setCopy('copyFailed')
    }
  }

  function share() {
    const title = name ? t('share.nativeTitle', { name }) : t('share.nativeTitleFallback')
    navigator.share({ title, url }).catch(() => { /* closed by the user */ })
  }

  return (
    <Modal open portal zIndex={400} onClose={onClose} title={t('share.title')} closeLabel={t('share.close')} className={s.sheet}>
      <BusinessCard
        userId={user.user_id}
        name={name}
        role={[role, user.affiliation].filter(Boolean).join(', ')}
        typeName={typeTitle(user.personality?.type_code, t)}
        typeCode={user.personality?.type_code}
        hintId={hintId}
        flipped={flipped}
        onFlip={() => setFlipped(f => !f)}
      />
      <p id={hintId} className={s.hint}>{t(flipped ? 'share.flipToFront' : 'share.flipToBack')}</p>
      <div className={s.actions}>
        <button type="button" className={btn.secondary} onClick={copyLink}>
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d="M10 14a4.5 4.5 0 0 0 6.4 0l3-3a4.5 4.5 0 0 0-6.4-6.4l-1.2 1.2" />
            <path d="M14 10a4.5 4.5 0 0 0-6.4 0l-3 3A4.5 4.5 0 0 0 11 19.4l1.2-1.2" />
          </svg>
          <span aria-live="polite">{t(copy === 'idle' ? 'share.copyLink' : `share.${copy}`)}</span>
        </button>
        {canShare && (
          <button type="button" className={btn.cta} onClick={share}>
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M12 15V3.5M7.5 8 12 3.5 16.5 8" />
              <path d="M5 12.5V18a2.5 2.5 0 0 0 2.5 2.5h9A2.5 2.5 0 0 0 19 18v-5.5" />
            </svg>
            {t('share.share')}
          </button>
        )}
      </div>
    </Modal>
  )
}
