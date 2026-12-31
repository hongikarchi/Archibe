import btn from './Button.module.css'

/*
 * The two buttons of a Discovery stage card. Each does what the swipe to its
 * side does; without `onSwipe` (hidden under-card) they leave the tab order.
 * A fragment on purpose: StageCard styles its action row's direct children.
 */
interface SwipeChoiceButtonsProps {
  left: string
  right: string
  onSwipe?: (dir: 'left' | 'right') => void
}

export default function SwipeChoiceButtons({ left, right, onSwipe }: SwipeChoiceButtonsProps) {
  const button = (dir: 'left' | 'right', label: string) => (
    <button
      type="button"
      className={`${btn.cta} pressable`}
      tabIndex={onSwipe ? undefined : -1}
      onClick={() => onSwipe?.(dir)}
    >
      {label}
    </button>
  )
  return (
    <>
      {button('left', left)}
      {button('right', right)}
    </>
  )
}
