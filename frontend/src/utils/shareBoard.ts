/**
 * utils/shareBoard.js
 * Share the current board link: native share sheet when available, clipboard
 * copy otherwise (same behaviour as BoardDetailPage's handleShare).
 *   onCopied / onCopyFailed  () => void   toast hooks for the clipboard path
 */
/**
 * Share sheet title and text. Pass `aiMark` when the persona name is AI-written: whatever carries it says so.
 * `archSentence` describes the persona arch; it is made by rule, so it has no AI mark.
 */
export function shareContent({ name, defaultName, personaType, aiMark, archSentence }: {
  name?: string | null; defaultName: string; personaType?: string; aiMark?: string; archSentence?: string
}) {
  const mark = aiMark ? ` (${aiMark})` : ''
  const title = (name || defaultName) + (personaType ? ` · ${personaType}${mark}` : '')
  const body = name?.trim() || personaType || ''
  // A board auto-named after the persona carries the same AI-written words.
  const named = body && body === personaType ? `${body}${mark}` : body
  const text = [named, archSentence].filter(Boolean).join('\n')
  return { title, text }
}

export async function shareBoardLink({ title, text, url = window.location.href, onCopied, onCopyFailed }: { title?: string; text?: string; url?: string; onCopied?: () => void; onCopyFailed?: () => void }) {
  const shareData = { title, text, url }
  if (navigator.share && navigator.canShare?.(shareData)) {
    try { await navigator.share(shareData) } catch { /* user cancelled */ }
    return
  }
  try {
    await navigator.clipboard.writeText(url)
    onCopied?.()
  } catch {
    onCopyFailed?.()
  }
}
