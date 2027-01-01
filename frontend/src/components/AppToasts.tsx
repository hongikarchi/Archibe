import s from './Toast.module.css'

/** The two bottom toasts of App: swipe error and global message. */
export default function AppToasts({ swipeError, globalToast, pathname }) {
  return (
    <>
      {swipeError && (
        <div className={`${s.toast} ${s.error}`} style={{ zIndex: 9999 }}>
          {swipeError}
        </div>
      )}

      {globalToast && (
        <div
          className={`${s.toast} ${s[globalToast.type] ?? ''}`}
          style={{
            zIndex: 9998,
            ...(pathname === '/search' && { bottom: 'calc(var(--tabbar-clearance) + 76px)' }),
          }}
        >
          {globalToast.message}
        </div>
      )}
    </>
  )
}
