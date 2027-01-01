import { useEffect, useRef, useState } from 'react'
import scene from '../../components/ArchScene.module.css'
import ps from '../TasteStartPage.module.css'

function SendIcon() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <line x1="12" y1="19" x2="12" y2="5" />
      <polyline points="5 12 12 5 19 12" />
    </svg>
  )
}

/* `accent` is the first-screen input; without it the composer under a chat. */
export default function Composer({ value, onChange, onSubmit, disabled, placeholder, accent, sendLabel }) {
  const canSend = !disabled && value.trim().length > 0
  const fieldRef = useRef(null)
  const [multi, setMulti] = useState(false)

  // A pill only while the text fits one line.
  useEffect(() => {
    const el = fieldRef.current
    if (!el || typeof ResizeObserver === 'undefined') return undefined
    const ro = new ResizeObserver(() => setMulti(el.offsetHeight > 44))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])

  return (
    <div className={`${ps.composer} ${accent ? ps.composerAccent : ''} ${multi ? ps.composerMulti : ''}`}>
      {/* data-mirror sizes the textarea to its text (or its wrapped placeholder). */}
      <div ref={fieldRef} className={ps.field} data-mirror={value || placeholder}>
        <textarea
          className={ps.textarea}
          value={value}
          rows={1}
          maxLength={500}
          placeholder={placeholder}
          aria-label={placeholder}
          disabled={disabled}
          onChange={e => onChange(e.target.value)}
          onKeyDown={e => {
            if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
              e.preventDefault()
              if (canSend) onSubmit()
            }
          }}
        />
      </div>
      <button type="button" className={`${scene.palette} ${ps.sendBtn}`} disabled={!canSend} onClick={onSubmit} aria-label={sendLabel}>
        <SendIcon />
      </button>
    </div>
  )
}
