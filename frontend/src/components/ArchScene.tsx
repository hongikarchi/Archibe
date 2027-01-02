import type { CSSProperties, ReactNode } from 'react'
import Arch from './Arch.tsx'
import s from './ArchScene.module.css'
import { readPersonaArch, sceneOf } from '../utils/personaArch.ts'
import { ARCH_HEAD_RISE } from './archColors.ts'
import type { SpecialArch } from '../utils/specialArch.ts'

/*
 * ArchScene — the arch standing on the ground under the sky (DESIGN.md §8.15).
 * Fills its parent, which must be positioned and have a size; it takes the
 * parent's corner radius. `children` sit on the ground, below the arch.
 */
interface ArchSceneProps {
  archShare?: number   // arch width / scene width (capped by the sky height)
  groundShare?: number // ground height / scene height (content may raise it)
  floorMin?: number    // px; keeps one horizon across cards with a label plate
  still?: boolean
  arch?: unknown       // raw persona_arch of the board; anything unknown = basic arch
  mood?: 'open' | 'happy' | 'flat'
  special?: SpecialArch | null // a person's own arch; `arch` is then ignored
  className?: string
  style?: CSSProperties
  children?: ReactNode
}

export default function ArchScene({
  archShare = 0.36, groundShare = 0.25, floorMin, still = false, arch, mood = 'open', special = null, className, style, children,
}: ArchSceneProps) {
  const parts = special ? null : readPersonaArch(arch)
  const [sky, ground, shadow] = special?.colors.scene ?? []
  const colors = sky ? { sky, ground, shadow } : parts && sceneOf(parts)
  const head = (special ?? parts)?.head
  return (
    <div
      className={[s.scene, children ? s.labelled : '', parts?.side ? s.beside : '', className].filter(Boolean).join(' ')}
      style={{
        '--arch': `${archShare * 100}cqw`,
        '--ground': groundShare,
        '--floor-min': floorMin ? `${floorMin}px` : undefined,
        ...(colors && { '--scene-sky': colors.sky, '--scene-ground': colors.ground, '--scene-shadow': colors.shadow }),
        ...(head && { '--head-rise': ARCH_HEAD_RISE[head] }),
        ...style,
      } as CSSProperties}
    >
      <div className={s.stage} aria-hidden="true">
        <div className={s.stand}>
          <span className={s.shadow} />
          <Arch size="100%" mood={mood} still={still} parts={parts} special={special} className={s.arch} />
        </div>
      </div>
      <div className={s.floor}>{children}</div>
    </div>
  )
}
