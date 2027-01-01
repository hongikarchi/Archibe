import { pentagonPoints } from '../utils/pentagon.ts'

/*
 * Stand-in for "not assessed yet": a grey dashed pentagon, nothing inside.
 * Provisional (user decision) — replace this component to change the look.
 */
export default function EmptyPentagon() {
  return (
    <svg viewBox="0 0 148 148" width="100%" height="100%" aria-hidden="true" style={{ display: 'block' }}>
      <polygon
        points={pentagonPoints([1, 1, 1, 1, 1], 56, 74, 79)}
        fill="none"
        stroke="var(--color-text-dim)"
        strokeWidth="2"
        strokeDasharray="7 6"
        strokeLinejoin="round"
      />
    </svg>
  )
}
