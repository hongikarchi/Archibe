/**
 * Avatar — small reusable avatar circle: image if avatar_url present, else an
 * initial-letter fallback (first character of name, uppercased).
 *
 * Purely presentational, no :hover/:focus/:active state -> inline styles only
 * per DESIGN.md §4/§10.4 (extracted here because NOTIF-INAPP-1 needs it in
 * NotificationInboxScreen rows; ProfileHero.jsx keeps its own inline
 * AvatarCircle unchanged — not touched by this change).
 */
interface AvatarProps {
  src?: string | null
  name?: string | null
  size?: number
  tint?: number | null // user id: picks a fixed color for the initial's circle
}

// White initials read on all of these; the same in every theme (DESIGN.md §8.16, Messages).
const TINTS = ['#1B6FE8', '#2F7D4F', '#8A5A3C', '#46505E']

export default function Avatar({ src, name, size = 40, tint = null }: AvatarProps) {
  const initial = (name || '?').trim().charAt(0).toUpperCase() || '?'

  if (src) {
    return (
      <img
        src={src}
        alt=""
        aria-hidden="true"
        style={{
          width: size,
          height: size,
          borderRadius: '50%',
          objectFit: 'cover',
          background: 'var(--color-surface-2)',
          border: '1px solid var(--color-border-soft)',
          flexShrink: 0,
          display: 'block',
        }}
      />
    )
  }

  return (
    <div
      aria-hidden="true"
      style={{
        width: size,
        height: size,
        borderRadius: '50%',
        background: tint == null ? 'var(--color-surface-2)' : TINTS[tint % TINTS.length],
        border: tint == null ? '1px solid var(--color-border-soft)' : 0,
        boxSizing: 'border-box',
        display: 'flex',
        alignItems: 'center',
        justifyContent: 'center',
        flexShrink: 0,
        color: tint == null ? 'var(--color-text-muted)' : '#FFFFFF',
        fontSize: Math.round(size * 0.42),
        fontWeight: 600,
      }}
    >
      {initial}
    </div>
  )
}
