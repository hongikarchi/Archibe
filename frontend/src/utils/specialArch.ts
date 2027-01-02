/**
 * The special arch: one per person, drawn from the personality type code
 * ({C,R}{L,S}{O,D}{N,T}). Without a known type it is the basic arch with the yellow bag.
 */
import { SPECIAL_PALETTES } from '../components/archColors.ts'
import type { SpecialArchColors } from '../components/archColors.ts'
import { TYPE_CODES } from '../constants/personalityTypes.ts'

// Letters 2+3.
const LOOKS = {
  LO: { eyes: 'big', head: 'antenna' },
  LD: { eyes: 'sure', head: 'castle' },
  SO: { eyes: 'smile', head: 'bird' },
  SD: { eyes: 'calm', head: 'chimney' },
} as const

export interface SpecialArch {
  colors: SpecialArchColors // scene null = no type
  eyes: 'open' | typeof LOOKS[keyof typeof LOOKS]['eyes']
  head: typeof LOOKS[keyof typeof LOOKS]['head'] | null // null = no type
}

export function specialArchOf(typeCode: string | null | undefined): SpecialArch {
  if (!typeCode || !TYPE_CODES.includes(typeCode)) return { colors: SPECIAL_PALETTES.basic, eyes: 'open', head: null }
  const colors = SPECIAL_PALETTES[(typeCode[0] + typeCode[3]) as 'CN' | 'CT' | 'RN' | 'RT'] // letters 1+4
  return { colors, ...LOOKS[(typeCode[1] + typeCode[2]) as keyof typeof LOOKS] }
}
