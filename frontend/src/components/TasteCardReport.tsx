import { useState } from 'react'
import { tagKey } from '../utils/tasteStart.ts'
import ReportSheet from './ReportSheet.tsx'
import btn from './Button.module.css'
import rs from './ReportSheet.module.css'
import fb from './TasteFeedback.module.css'
import type { TasteChipItem, TasteReportForm, TranslateFn } from '../types/api.ts'

// [code, label key, question key, icon path]
const REASONS = [
  ['tag', 'tasteReasonTag', 'tasteReportTagHint', 'M3 3h8l10 10-8 8L3 11zM7.5 7.5h.01'],
  ['photo', 'tasteReasonPhoto', 'tasteReportPhotoHint', 'M4 4h16v16H4zM4 17l5-5 4 4 3-3 4 4M15.5 8.5h.01'],
  ['info', 'tasteReasonInfo', 'tasteReportInfoHint', 'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM12 11v5M12 8h.01'],
  ['etc', 'tasteReasonEtc', 'tasteReportEtcHint', 'M5 11.3a.7.7 0 1 0 0 1.4.7.7 0 0 0 0-1.4zM12 11.3a.7.7 0 1 0 0 1.4.7.7 0 0 0 0-1.4zM19 11.3a.7.7 0 1 0 0 1.4.7.7 0 0 0 0-1.4z'],
]
const SUBS: Record<string, string[][]> = {
  photo: [
    ['other_building', 'tasteSubOtherBuilding'],
    ['drawing_or_logo', 'tasteSubDrawingOrLogo'],
    ['not_visible', 'tasteSubNotVisible'],
  ],
  info: [
    ['country', 'tasteSubCountry'],
    ['city', 'tasteSubCity'],
    ['year', 'tasteSubYear'],
    ['use', 'tasteSubUse'],
    ['unbuilt', 'tasteSubUnbuilt'],
    ['duplicate', 'tasteSubDuplicate'],
  ],
}

export function ReportIcon() {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" aria-hidden="true">
      <line x1="12" y1="6" x2="12" y2="13.5" />
      <line x1="12" y1="18" x2="12.01" y2="18" />
    </svg>
  )
}

/**
 * Wrong-card report sheet (opened from the card's "!" button).
 * `prev` = previously sent form ({reason, sub, tags, text}) or null.
 * `onSubmit(form)` / `onCancelReport()` return a promise<boolean> (true = done).
 */
interface TasteCardReportProps {
  buildingName?: string
  chips: TasteChipItem[]
  prev?: Partial<TasteReportForm> & { tags?: { axis: unknown; value: unknown }[] } | null
  onSubmit: (form: TasteReportForm) => Promise<boolean | void>
  onCancelReport: () => Promise<boolean | void>
  onClose: () => void
  t: TranslateFn
  tagLabel: (tag: TasteChipItem['tag']) => React.ReactNode
}

export default function TasteCardReport({ buildingName, chips, prev, onSubmit, onCancelReport, onClose, t, tagLabel }: TasteCardReportProps) {
  const [reason, setReason] = useState<string | null>(prev?.reason || null)
  const [sub, setSub] = useState<string[]>(() => prev?.sub || [])
  const [tagKeys, setTagKeys] = useState(() => (prev?.tags || []).map(tagKey))
  const [text, setText] = useState(prev?.text || '')
  const [sending, setSending] = useState(false)
  const reported = !!prev

  const toggle = (list: string[], setList: (l: string[]) => void, v: string) => setList(list.includes(v) ? list.filter(x => x !== v) : [...list, v])
  const canSend = (!!reason || text.trim().length > 0) && !sending

  async function run(fn: () => Promise<unknown>) {
    setSending(true)
    try { await fn() } finally { setSending(false) }
  }
  function send() {
    const form = {
      reason,
      sub: reason === 'photo' || reason === 'info' ? sub.filter(s => SUBS[reason].some(([code]) => code === s)) : [],
      tags: reason === 'tag'
        ? chips.filter(({ tag }) => tagKeys.includes(tagKey(tag))).map(({ tag }) => ({ axis: tag.axis, value: tag.value }))
        : [],
      text: text.trim(),
    }
    return run(() => onSubmit(form))
  }

  const question = REASONS.find(([code]) => code === reason)?.[2]
  // No ✓/✕ marks: the row says whether the tag was shown as true for this building.
  const tagRows = [
    ['tasteReportTagsTrue', chips.filter(c => c.matched)],
    ['tasteReportTagsNotTrue', chips.filter(c => !c.matched)],
  ] as const

  return (
    <ReportSheet title={t('search.tasteReportTitle')} sub={buildingName} closeLabel={t('search.tasteReportClose')} onClose={onClose}>
      <div className={fb.reasons}>
        {REASONS.map(([code, key, , icon]) => (
          <button
            key={code} type="button"
            className={`${btn.chip} ${rs.strongPick} ${fb.reason}`}
            aria-pressed={reason === code}
            onClick={() => setReason(reason === code ? null : code)}
          >
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d={icon} />
            </svg>
            {t(`search.${key}`)}
          </button>
        ))}
      </div>

      {question && <p className={rs.question}>{t(`search.${question}`)}</p>}
      {reason === 'tag' && tagRows.map(([key, row]) => row.length > 0 && (
        <div key={key} role="group" aria-label={t(`search.${key}`)} className={fb.tagRow}>
          <div className={fb.tagRowLabel}>{t(`search.${key}`)}</div>
          <div className={rs.chips}>
            {row.map(({ tag }) => {
              const k = tagKey(tag)
              return (
                <button
                  key={k} type="button" aria-pressed={tagKeys.includes(k)}
                  className={btn.chip}
                  onClick={() => toggle(tagKeys, setTagKeys, k)}
                >{tagLabel(tag)}</button>
              )
            })}
          </div>
        </div>
      ))}
      {SUBS[reason] && (
        <div className={rs.chips}>
          {SUBS[reason].map(([code, key]) => (
            <button
              key={code} type="button" aria-pressed={sub.includes(code)}
              className={btn.chip}
              onClick={() => toggle(sub, setSub, code)}
            >{t(`search.${key}`)}</button>
          ))}
        </div>
      )}

      <input
        className={rs.input} value={text} maxLength={500}
        aria-label={t('search.tasteReportComment')}
        placeholder={t('search.tasteReportComment')}
        onChange={e => setText(e.target.value)}
      />
      <div className={rs.actions}>
        {reported ? (
          <button type="button" className={`${btn.secondary} ${rs.side}`} disabled={sending} onClick={() => run(onCancelReport)}>
            {t('search.tasteReportCancel')}
          </button>
        ) : (
          <button type="button" className={`${btn.secondary} ${rs.side}`} onClick={onClose}>
            {t('search.tasteReportClose')}
          </button>
        )}
        <button type="button" className={`${btn.cta} ${rs.main}`} disabled={!canSend} onClick={send}>
          {reported ? t('search.tasteReportEdit') : t('search.tasteReportSubmit')}
        </button>
      </div>
    </ReportSheet>
  )
}
