import { useState } from 'react'
import type { KeyboardEvent } from 'react'
import Arch from '../Arch.tsx'
import ArchScene from '../ArchScene.tsx'
import scene from '../ArchScene.module.css'
import ProfileQr from './ProfileQr.tsx'
import { ARCH_HEAD_RISE } from '../archColors.ts'
import { useTranslation } from '../../i18n/index.ts'
import { specialArchOf } from '../../utils/specialArch.ts'
import s from './BusinessCard.module.css'

/*
 * BusinessCard — the two-sided card of "내 명함" (DESIGN.md §8.17). One button
 * that turns over on tap. Front: the arch scene with a white plate. Back: accent
 * fill with the QR code of the profile address. The side turned away is hidden
 * from screen readers too.
 */
interface BusinessCardProps {
  userId?: number | string
  name: string
  role: string    // "role, affiliation"; '' = no line
  typeName: string // '' = no line
  typeCode?: string | null // picks the special arch
  hintId?: string
  flipped: boolean
  onFlip: () => void
}

// Names longer than this take the smaller title size.
const LONG_NAME = 10

export default function BusinessCard({ userId, name, role, typeName, typeCode, hintId, flipped, onFlip }: BusinessCardProps) {
  const { t } = useTranslation()
  const [host] = useState(() => window.location.host)
  const long = name.length > LONG_NAME
  const special = specialArchOf(typeCode)
  // A tall head takes a smaller perched arch, so it never reaches the sentence above.
  const rise = special.head ? ARCH_HEAD_RISE[special.head] : 1

  function onKeyDown(e: KeyboardEvent) {
    if (e.key !== 'Enter' && e.key !== ' ') return
    e.preventDefault()
    onFlip()
  }

  return (
    <div className={s.slot}>
      <div
        className={`${s.card} ${flipped ? s.flipped : ''}`}
        role="button"
        tabIndex={0}
        aria-describedby={hintId}
        onClick={onFlip}
        onKeyDown={onKeyDown}
      >
        <div className={`${s.face} ${scene.palette} ${flipped ? s.away : ''}`}>
          <ArchScene still special={special} archShare={0.56} groundShare={0.37} className={s.scene}>
            <div className={s.plate}>
              <span className={`${s.name} ${long ? s.nameLong : ''}`}>{name}</span>
              {role && <span className={s.role}>{role}</span>}
              {typeName && <span className={s.type}>{typeName}</span>}
            </div>
          </ArchScene>
          <span className={s.wordmark}>Archibe</span>
        </div>

        <div className={`${s.face} ${s.back} ${flipped ? '' : s.away}`}>
          <span className={s.call}>{t('share.scanQr')}</span>
          <span className={s.perch}>
            <Arch size="auto" still special={special} className={s.perched} style={{ width: 'auto', height: `min(${100 / rise}%, ${90 / rise}px)` }} />
          </span>
          <span className={s.qr}>
            <ProfileQr userId={userId} size={196} />
          </span>
          <span className={`${s.backName} ${long ? s.backNameLong : ''}`}>{name}</span>
          <span className={s.host}>{host}</span>
        </div>
      </div>
    </div>
  )
}
