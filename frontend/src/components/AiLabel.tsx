import type { CSSProperties } from 'react'
import { useTranslation } from '../i18n/index.ts'

interface AiLabelProps {
  kind?: 'text' | 'image'
  short?: boolean     // "AI" only, for small tiles
  onPhoto?: boolean   // white on a dark veil, for badges over an image
  style?: CSSProperties
}

/** Visible mark on anything generative AI made (text or image). */
export default function AiLabel({ kind = 'text', short = false, onPhoto = false, style }: AiLabelProps) {
  const { t } = useTranslation()
  const full = t(kind === 'image' ? 'ai.imageLabel' : 'ai.textLabel')
  return (
    <span
      role="note"
      aria-label={full}
      title={full}
      style={{
        display: 'inline-block',
        padding: '2px 8px',
        borderRadius: 'var(--radius-sm)',
        background: onPhoto ? 'var(--color-scrim-soft)' : 'var(--color-surface-2)',
        color: onPhoto ? '#fff' : 'var(--color-text-muted)',
        fontSize: 'var(--fs-caption)',
        fontWeight: 600,
        lineHeight: 1.4,
        letterSpacing: 0,
        textTransform: 'none',
        ...style,
      }}
    >
      {short ? t('ai.short') : full}
    </span>
  )
}
