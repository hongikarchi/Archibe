/* What a pointer movement on the profile photo circle means. */

/** Below this a press is still a tap (opens upload or the sheet). */
export const TAP_SLOP = 8
/** A sideways move of at least this turns the circle. */
export const FLIP_DISTANCE = 32

export type DragAxis = 'horizontal' | 'vertical' | null

export function dragAxis(dx: number, dy: number): DragAxis {
  if (Math.max(Math.abs(dx), Math.abs(dy)) < TAP_SLOP) return null
  return Math.abs(dx) > Math.abs(dy) ? 'horizontal' : 'vertical'
}

/** Turn direction of a released drag: -1 left, 1 right, 0 stays. */
export function flipDirection(axis: DragAxis, dx: number): -1 | 0 | 1 {
  if (axis !== 'horizontal' || Math.abs(dx) < FLIP_DISTANCE) return 0
  return dx < 0 ? -1 : 1
}
