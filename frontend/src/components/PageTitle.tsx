import type { CSSProperties, ElementType, ReactNode } from 'react'

/**
 * PageTitle — shared page-level heading (h1).
 *
 * DESIGN.md §2.2: page title = `--fs-display` in the title font (Jua has one
 * weight, so never bold).
 *
 * NOTE: `PageLogoHeader` (the "Arch|ibe" wordmark shown above this on most
 * pages) also renders an `<h1>`, so pages using both end up with two `<h1>`s.
 * That pre-existing structure is out of this component's scope to fix
 * (PageLogoHeader is a separate, unrelated shared component) — flagged for
 * phase 3 / a future a11y pass rather than silently changed here.
 *
 * `as` lets a caller downgrade the tag (e.g. to `h2`) if a page ever nests
 * this under another `<h1>` and heading order matters more than the visual
 * style — the visual style stays identical either way.
 */
interface PageTitleProps {
  as?: ElementType
  children?: ReactNode
  style?: CSSProperties
  className?: string
}

export default function PageTitle({ as, children, style, className }: PageTitleProps) {
  const Tag = as || 'h1'
  return (
    <Tag
      className={className}
      style={{
        fontFamily: 'var(--font-family-title)',
        fontSize: 'var(--fs-display)',
        fontWeight: 400,
        lineHeight: 1.25,
        margin: '0 0 14px',
        color: 'var(--color-text)',
        letterSpacing: 0,
        ...style,
      }}
    >
      {children}
    </Tag>
  )
}
