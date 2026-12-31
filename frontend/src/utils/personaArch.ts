/**
 * utils/personaArch.ts
 * The `persona_arch` value of a board (persona arch, issue #641): validation, scene colors
 * and the one-sentence description. The server decides the parts by rule; a value this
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
    head: has(ARCH_HEAD_RISE, raw.head) ? raw.head as ArchHead : null,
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

/* Korean particle: a final consonant takes the first form. */
const particle = (word: string, closed: string, open: string) =>
  word + ((word.charCodeAt(word.length - 1) - 0xAC00) % 28 > 0 ? closed : open)

export function personaArchSentence(parts: PersonaArch, language: string): string {
  const lang = language === 'en' ? 'en' : 'ko'
  const words = locales[lang].personaArch
  const body = parts.body === 'color' ? words.colorBody[parts.color] : words.body[parts.body]
  let head = parts.head ? words.head[parts.head] : ''
  let side = parts.side ? words.side[parts.side] : ''
  if (lang === 'ko') {
    if (head) head = particle(head, '이', '가')
    if (side) side = particle(side, '을', '를')
  }
  const key = head && side ? 'headAndSide' : head ? 'headOnly' : side ? 'sideOnly' : 'bodyOnly'
  return words.sentence[key].replace('{body}', body).replace('{head}', head).replace('{side}', side)
}

/** Description of a raw `persona_arch` value; '' when there is no persona arch. */
export function describePersonaArch(value: unknown, language: string): string {
  const parts = readPersonaArch(value)
  return parts ? personaArchSentence(parts, language) : ''
}
