/**
 * Cover title of the board detail page: the board name, then the persona type
 * of the report, then the localized default name. Blank/whitespace skipped.
 */
export function isNameDirty(draft: unknown, saved: unknown) {
  const d = typeof draft === 'string' ? draft.trim() : ''
  return d !== '' && d !== (typeof saved === 'string' ? saved.trim() : '')
}

/** True when resolveCoverTitle takes the report's persona type (AI-written text). */
export function isTitleFromPersona({ boardName, personaType }: { boardName?: unknown; personaType?: unknown }) {
  const has = (v: unknown) => typeof v === 'string' && !!v.trim()
  return !has(boardName) && has(personaType)
}

export function resolveCoverTitle({ boardName, personaType, defaultName }: { boardName?: unknown; personaType?: unknown; defaultName?: unknown }) {
  for (const v of [boardName, personaType, defaultName]) {
    if (typeof v === 'string' && v.trim()) return v
  }
  return ''
}
