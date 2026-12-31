/*
 * Fixed colors of the persona arch and its scene, ported from the approved drawing
 * (issue #641). Not themed (DESIGN.md §1.5). Pure data: utils/personaArch.ts reads the
 * part names from these keys, so it must stay importable by node's test runner.
 */
export interface ArchBodyColors {
  base: string
  edge: string
  win: string
  eye: string
  scene: readonly [sky: string, ground: string, shadow: string]
}

/* 'basic' is the arch of Arch.module.css: its colors stay CSS variables. */
export const ARCH_BODIES = {
  basic: { base: 'var(--arch-body)', edge: 'var(--arch-body)', win: 'var(--arch-window)', eye: 'var(--arch-eyes)', scene: ['#9CC6FF', '#6FB583', '#4C9464'] },
  wood: { base: '#B87440', edge: '#6E3D1D', win: '#CFEFF2', eye: '#0B0C0E', scene: ['#9CC6FF', '#6FB583', '#4C9464'] },
  stone: { base: '#D9CCB4', edge: '#85755A', win: '#3F6E5A', eye: '#FFFFFF', scene: ['#CFE6D9', '#A8C9A0', '#7FA77A'] },
  brick: { base: '#C4613F', edge: '#74301C', win: '#FFE3A6', eye: '#0B0C0E', scene: ['#FFD8B5', '#DFA377', '#BE8357'] },
  earth: { base: '#CF9A5B', edge: '#7D5122', win: '#5A3A22', eye: '#FFFFFF', scene: ['#FBE3BE', '#D8B27C', '#B48E58'] },
  concrete: { base: '#B9BFC6', edge: '#626B76', win: '#26384C', eye: '#FFFFFF', scene: ['#DDE7F1', '#A9B6C3', '#8B99A8'] },
  glass: { base: '#BCE4F1', edge: '#3F7F9B', win: '#1B6FE8', eye: '#FFFFFF', scene: ['#7FB0F7', '#2B62B8', '#1D4C97'] },
  metal: { base: '#566170', edge: '#262D36', win: '#FFC24B', eye: '#0B0C0E', scene: ['#F6DDB0', '#8D8478', '#6F675D'] },
  plaster: { base: '#FBF6EA', edge: '#A3967B', win: '#F28C6A', eye: '#0B0C0E', scene: ['#8FD0D6', '#E9D9B8', '#CDBB95'] },
} as const satisfies Record<string, ArchBodyColors>

/* The one-color bodies of body 'color'. */
export const ARCH_PALETTES = {
  sunny: { base: '#FFC83D', edge: '#A05A00', win: '#1B6FE8', eye: '#FFFFFF', scene: ['#FFE9B0', '#F4AE5E', '#D28D3E'] },
  coral: { base: '#FF7F6B', edge: '#A3281C', win: '#8E1F3F', eye: '#FFFFFF', scene: ['#FFE0DC', '#F2B49E', '#D5917A'] },
  mint: { base: '#5CC9B0', edge: '#1C6F5F', win: '#174E4B', eye: '#FFFFFF', scene: ['#D8F2EA', '#9CD3BF', '#74B29C'] },
  violet: { base: '#A78BF0', edge: '#4F349C', win: '#3A2380', eye: '#FFFFFF', scene: ['#E6E0FA', '#BCA9E6', '#9985C6'] },
} as const satisfies Record<string, ArchBodyColors>

/*
 * Head parts: how far each reaches above the feet, in arch widths (viewBox units / 16,
 * the plain crown being 0.99). A scene shrinks a tall one so it stays under the sky.
 */
export const ARCH_HEAD_RISE = {
  vine: 1.06,
  little: 1.15,
  roof: 1.07,
  chimney: 1.19,
  antenna: 1.28,
  castle: 1.27,
  pinwheel: 1.41,
  bird: 1.25,
} as const
