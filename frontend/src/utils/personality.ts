/* Logic of the personality bars and type text (DESIGN.md §8.14). */

import { AXIS_KEYS } from '../constants/personalityTypes.ts'

export interface Axes { axis_1: number; axis_2: number; axis_3: number; axis_4: number; axis_5: number }

export function personalityVector(p: Axes | null | undefined): number[] | null {
  return p ? [p.axis_1, p.axis_2, p.axis_3, p.axis_4, p.axis_5] : null
}

/** Bar rows in the order of the words in a type name (vector indexes). */
export const ROW_ORDER = [0, 2, 1, 3]
/** Not part of the type code; shown in a sentence of its own. */
export const DECISION_SPEED = 4

/**
 * Where a value (-1..+1) of axis `i` leans. Exactly 0 counts as minus, like the
 * backend type code. `word` is the i18n key of the leaning pole.
 */
export function axisSide(vector: number[], i: number) {
  const value = vector[i]
  const plus = value > 0
  return {
    plus,
    percent: Math.round((Math.abs(value) + 1) * 50),
    word: `personality.pole.${AXIS_KEYS[i]}.${plus ? 'plus' : 'minus'}`,
  }
}

/**
 * The type names (`personality.types.<code>`) are stored as one string,
 * "name — trait". Title and second line are shown apart, without the dash.
 */
export function splitTypeName(name: string): { title: string; trait: string } {
  const [title, ...rest] = name.split(' — ')
  return { title, trait: rest.join(', ') }
}
