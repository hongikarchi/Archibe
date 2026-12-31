import type { CSSProperties, ReactNode } from 'react'
import Arch from './Arch.tsx'
import s from './ArchScene.module.css'
import archStyles from './Arch.module.css'
import type { SampleArch } from '../utils/sampleArches.ts'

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
  sample?: SampleArch  // development only: an example picture with its own scene colors
  mood?: 'open' | 'happy' | 'flat'
  className?: string
  style?: CSSProperties
  children?: ReactNode
}

export default function ArchScene({
  archShare = 0.36, groundShare = 0.25, floorMin, still = false, sample, mood = 'open', className, style, children,
}: ArchSceneProps) {
  return (
    <div
      className={[s.scene, children ? s.labelled : '', className].filter(Boolean).join(' ')}
      style={{
        '--arch': `${archShare * 100}cqw`,
        '--ground': groundShare,
        '--floor-min': floorMin ? `${floorMin}px` : undefined,
        ...(sample && { '--scene-sky': sample.sky, '--scene-ground': sample.ground, '--scene-shadow': sample.shadow }),
        ...style,
      } as CSSProperties}
    >
      <div className={s.stage} aria-hidden="true">
        <div className={s.stand}>
          <span className={s.shadow} />
          {sample
            ? <img src={sample.src} alt="" draggable={false} className={`${s.sample} ${still ? '' : archStyles.walker}`} />
            : <Arch size="100%" mood={mood} still={still} className={s.arch} />}
        </div>
      </div>
      <div className={s.floor}>{children}</div>
    </div>
  )
}
