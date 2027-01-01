import type { CSSProperties, ReactNode } from 'react'
import styles from './EmptyState.module.css'
import btn from './Button.module.css'

/**
 * EmptyState — shared "no data at all" pattern (DESIGN.md §8.9 tier 1: Empty
 * component — friendly illustration + one-line description + Primary CTA).
 *
 * `icon`: an optional node (an SVG, `<BuildingIconEmpty/>`, etc).
 * `title`: `--fs-emphasis` (16) / `--fw-semibold`.
 * `body`: `--fs-body` (14), dim (`--color-text-dim`).
 * `actionLabel` + `onAction`: renders the shared primary button
 * (Button.module.css `.cta`).
 *
 * `neutral`: persona-report variant — icon in a surface-2 circle, `hint` line,
 * pill CTA and an optional text button (`secondaryLabel` + `onSecondary`).
 * `onIconAction` + `iconLabel` turn that circle into a button (retry).
 */
interface EmptyStateProps {
  icon?: ReactNode
  title?: ReactNode
  body?: ReactNode
  actionLabel?: string
  onAction?: () => void
  style?: CSSProperties
  neutral?: boolean
  hint?: ReactNode
  secondaryLabel?: string
  onSecondary?: () => void
  onIconAction?: () => void
  iconLabel?: string
}

export default function EmptyState({
  icon, title, body, actionLabel, onAction, style,
  neutral = false, hint, secondaryLabel, onSecondary, onIconAction, iconLabel,
}: EmptyStateProps) {
  if (neutral) {
    // Neutral variant (persona report states, DESIGN.md §8.9): icon circle on
    // surface-2, pill CTA, optional hint + text button. No red.
    return (
      <div className={styles.neutral} style={style}>
        {icon && (onIconAction
          ? (
            <button type="button" className={`${styles.iconCircle} ${styles.iconButton}`} onClick={onIconAction} aria-label={iconLabel} title={iconLabel}>
              {icon}
            </button>
          )
          : <div className={styles.iconCircle} aria-hidden="true">{icon}</div>
        )}
        {title && <h2 className={styles.title}>{title}</h2>}
        {body && <p className={styles.body}>{body}</p>}
        {hint && <p className={styles.hint}>{hint}</p>}
        {actionLabel && onAction && (
          <button type="button" className={styles.pill} onClick={onAction}>{actionLabel}</button>
        )}
        {secondaryLabel && onSecondary && (
          <button type="button" className={styles.textBtn} onClick={onSecondary}>{secondaryLabel}</button>
        )}
      </div>
    )
  }
  return (
    <div
      style={{
        display: 'flex',
        flexDirection: 'column',
        alignItems: 'center',
        justifyContent: 'center',
        padding: '80px 20px',
        gap: 16,
        textAlign: 'center',
        ...style,
      }}
    >
      {icon}
      {title && (
        <p
          style={{
            margin: 0,
            color: 'var(--color-text)',
            fontSize: 'var(--fs-emphasis)',
            fontWeight: 'var(--fw-semibold)',
          }}
        >
          {title}
        </p>
      )}
      {body && (
        <p
          style={{
            margin: 0,
            color: 'var(--color-text-dim)',
            fontSize: 'var(--fs-body)',
          }}
        >
          {body}
        </p>
      )}
      {actionLabel && onAction && (
        <button type="button" className={btn.cta} onClick={onAction} style={{ marginTop: 4 }}>
          {actionLabel}
        </button>
      )}
    </div>
  )
}
