/* Geometry and text helpers of the personality pentagon (DESIGN.md §8.14). */

/** Point of axis `i` at radius `r`: axis 0 on top, then clockwise. */
export function axisPoint(i: number, r: number, cx: number, cy: number) {
  const angle = (Math.PI * 2 * i) / 5 - Math.PI / 2
  return { x: cx + r * Math.cos(angle), y: cy + r * Math.sin(angle) }
}

/** SVG points of a pentagon; `values` are -1..+1 per axis (all 1 = outline). */
export function pentagonPoints(values: number[], maxR: number, cx: number, cy: number) {
  return values.map((value, i) => {
    const { x, y } = axisPoint(i, maxR * ((value + 1) / 2), cx, cy)
    return `${+x.toFixed(1)},${+y.toFixed(1)}`
  }).join(' ')
}

export interface Axes { axis_1: number; axis_2: number; axis_3: number; axis_4: number; axis_5: number }

export function personalityVector(p: Axes | null | undefined): number[] | null {
  return p ? [p.axis_1, p.axis_2, p.axis_3, p.axis_4, p.axis_5] : null
}

/**
 * The type names (`personality.types.<code>`) are stored as one string,
 * "name — trait". Title and second line are shown apart, without the dash.
 */
export function splitTypeName(name: string): { title: string; trait: string } {
  const [title, ...rest] = name.split(' — ')
  return { title, trait: rest.join(', ') }
}
