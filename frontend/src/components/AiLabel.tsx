import type { CSSProperties } from 'react'
import { useTranslation } from '../i18n/index.ts'

interface AiLabelProps {
  short?: boolean     // "AI" only, for small tiles
  style?: CSSProperties
}

/** Visible mark on text that generative AI wrote. */
export default function AiLabel({ short = false, style }: AiLabelProps) {
  const { t } = useTranslation()
  const full = t('ai.textLabel')
  return (
    <span
      role="note"
      aria-label={full}
      title={full}
      style={{
        display: 'inline-block',
        padding: '2px 8px',
        borderRadius: 'var(--radius-xs)',
        background: 'var(--color-surface-2)',
        color: 'var(--color-text-muted)',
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
