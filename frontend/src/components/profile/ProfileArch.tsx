import ArchScene from '../ArchScene.tsx'
import { specialArchOf } from '../../utils/specialArch.ts'
import s from './ProfileArch.module.css'

/* The person's special arch above their profile photo. Decoration only. */
export default function ProfileArch({ typeCode }: { typeCode?: string | null }) {
  return (
    <div className={s.band} aria-hidden="true">
      <ArchScene still special={specialArchOf(typeCode)} />
    </div>
  )
}
