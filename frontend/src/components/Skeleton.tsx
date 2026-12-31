/**
 * Skeleton — shared static loading placeholder block.
 *
 * DESIGN.md §8.8: static (no shimmer) accent-tint block, `--radius-xs` default
 * for lines — pass `radius` for a card-shaped skeleton (e.g.
 * `var(--radius-md)` to match a PhotoTile).
 */
interface SkeletonProps {
  width?: number | string
  height?: number | string
  radius?: number | string
  circle?: boolean
  style?: React.CSSProperties
  className?: string
}

export default function Skeleton({ width = '100%', height = 16, radius = 'var(--radius-xs)', circle = false, style, className }: SkeletonProps) {
  return (
    <div
      aria-hidden="true"
      className={className}
      style={{
        width: circle ? height : width,
        height,
        borderRadius: circle ? '50%' : radius,
        background: 'var(--accent-tint)',
        flexShrink: 0,
        ...style,
      }}
    />
  )
}
