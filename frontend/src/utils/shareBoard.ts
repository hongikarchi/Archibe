/**
 * utils/shareBoard.js
 * Share the current board link: native share sheet when available, clipboard
 * copy otherwise (same behaviour as BoardDetailPage's handleShare).
 *   onCopied / onCopyFailed  () => void   toast hooks for the clipboard path
 */
/** Share sheet title and text; text from a report says that AI wrote it. */
export function shareContent({ name, defaultName, personaType, oneLiner, aiMark }: {
  name?: string | null; defaultName: string; personaType?: string; oneLiner?: string; aiMark: string
}) {
  const title = (name || defaultName) + (personaType ? ` · ${personaType}` : '')
  const body = oneLiner || name || ''
  const text = oneLiner || personaType ? `${body} (${aiMark})`.trim() : body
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
