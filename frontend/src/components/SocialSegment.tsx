/**
 * SocialSegment.jsx — Social 탭 안의 [사람] / [공모전] 전환
 *
 * 설계: docs/decisions/2026-09-17-competition-team-design.md §7
 *
 * 새 탭을 만들지 않는다. TabBar 3개(디스커버리 / Taste / 프로필) 구조는
 * 건드리지 않고, Social 탭 루트 안에서만 갈라진다.
 *
 * 큰 세그먼트(DESIGN.md §8.16 Social): 아이콘 + 글자. 두 화면에서 같은 자리에 놓인다.
 * 아이콘은 TabBar 의 social 아이콘(여러 사람)과 겹치지 않도록 1인과 트로피를 쓴다.
 */
import { useNavigate } from 'react-router-dom'
import { useTranslation } from '../i18n/index.ts'
import SegmentedControl from './SegmentedControl.tsx'
import styles from './SocialSegment.module.css'

const ICONS: Record<string, React.ReactElement> = {
  // 1인 — TabBar 의 social(여러 사람)과 구분된다
  people: (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M20 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2" />
      <circle cx="12" cy="7" r="4" />
    </svg>
  ),
  // 트로피 — 공모전
  competitions: (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d="M6 9H4.5a2.5 2.5 0 0 1 0-5H6" />
      <path d="M18 9h1.5a2.5 2.5 0 0 0 0-5H18" />
      <path d="M4 22h16" />
      <path d="M10 14.66V17c0 .55-.47.98-.97 1.21C7.85 18.75 7 20.24 7 22" />
      <path d="M14 14.66V17c0 .55.47.98.97 1.21C16.15 18.75 17 20.24 17 22" />
      <path d="M18 2H6v7a6 6 0 0 0 12 0V2Z" />
    </svg>
  ),
}

const PATHS = { people: '/people', competitions: '/competitions' }

interface SocialSegmentProps {
  active?: string
}

export default function SocialSegment({ active }: SocialSegmentProps) {
  const navigate = useNavigate()
  const { t } = useTranslation()
  const ITEMS = [
    { value: 'people', label: t('socialSegment.people'), path: PATHS.people },
    { value: 'competitions', label: t('socialSegment.competitions'), path: PATHS.competitions },
  ]
  return (
    <div className={styles.wrap}>
      <SegmentedControl
        as="tabs"
        variant="pill"
        fullWidth
        pillHeight={44}
        ariaLabel={t('socialSegment.aria')}
        className={styles.track}
        options={ITEMS}
        value={active}
        onChange={(next) => {
          const item = ITEMS.find((it) => it.value === next)
          if (item) navigate(item.path)
        }}
        optionClassName={(_, isActive) => (isActive ? `${styles.seg} ${styles.segActive}` : styles.seg)}
        highlightClassName={styles.highlight}
        renderOption={(opt) => (
          <>
            {ICONS[opt.value]}
            <span>{opt.label}</span>
          </>
        )}
      />
    </div>
  )
}
