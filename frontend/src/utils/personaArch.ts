/**
 * utils/personaArch.ts
 * The `persona_arch` value of a board (persona arch, issue #641): validation, scene colors
 * and the short description. The server decides the parts by rule; a value this
 * file does not understand draws the basic arch.
 */
import { ARCH_BODIES, ARCH_HEAD_RISE, ARCH_PALETTES } from '../components/archColors.ts'
import { locales } from '../i18n/locales.ts'

export type ArchBody = keyof typeof ARCH_BODIES | 'color'
export type ArchColor = keyof typeof ARCH_PALETTES
export type ArchHead = keyof typeof ARCH_HEAD_RISE
export const ARCH_SIDES = ['mailbox', 'easel', 'suitcase', 'books', 'lamp', 'bench', 'ball', 'bell', 'cone', 'plant', 'streetlamp'] as const
export type ArchSide = typeof ARCH_SIDES[number]

export interface PersonaArch {
  body: ArchBody
  color: ArchColor | null // only with body 'color'
  head: ArchHead | null
  side: ArchSide | null
}

const has = (table: object, key: unknown): boolean =>
  typeof key === 'string' && Object.prototype.hasOwnProperty.call(table, key)

// Only these heads are drawn. Put roof, chimney, antenna, castle, pinwheel and bird back
// here to return to v1 (their drawings stay in archParts.tsx).
const SHOWN_HEADS: readonly unknown[] = ['vine', 'little']

/** The parts of a raw `persona_arch` value, or null (= basic arch, no description). */
export function readPersonaArch(value: unknown): PersonaArch | null {
  if (!value || typeof value !== 'object') return null
  const raw = value as Record<string, unknown>
  if (raw.v !== undefined && raw.v !== 1) return null
  const body = raw.body
  if (body !== 'color' && !has(ARCH_BODIES, body)) return null
  if (body === 'color' && !has(ARCH_PALETTES, raw.color)) return null
  return {
    body: body as ArchBody,
    color: body === 'color' ? raw.color as ArchColor : null,
    head: SHOWN_HEADS.includes(raw.head) ? raw.head as ArchHead : null,
    side: (ARCH_SIDES as readonly unknown[]).includes(raw.side) ? raw.side as ArchSide : null,
  }
}

/** Body, window, eye and scene colors of the parts. */
export function archColorsOf(parts: PersonaArch) {
  return parts.body === 'color' ? ARCH_PALETTES[parts.color] : ARCH_BODIES[parts.body]
}

export function sceneOf(parts: PersonaArch): { sky: string; ground: string; shadow: string } {
  const [sky, ground, shadow] = archColorsOf(parts).scene
  return { sky, ground, shadow }
}

/** Why the arch looks as it does: a body text, then a garden (head) text and a side text. */
export function personaArchSentence(parts: PersonaArch, language: string): string {
  if (parts.body === 'basic') return ''
  const words = locales[language === 'en' ? 'en' : 'ko'].personaArch
  const body = parts.body === 'color' ? words.colorBody[parts.color] : words.body[parts.body]
  const garden = parts.head && (words.garden as Partial<Record<ArchHead, string>>)[parts.head]
  return [body, garden, parts.side && words.side[parts.side]].filter(Boolean).join(' ')
}

/** Description of a raw `persona_arch` value; '' for the basic arch. */
export function describePersonaArch(value: unknown, language: string): string {
  const parts = readPersonaArch(value)
  return parts ? personaArchSentence(parts, language) : ''
}
