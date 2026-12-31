import { useState } from 'react'
import ReportSheet from '../../components/ReportSheet.tsx'
import btn from '../../components/Button.module.css'
import rs from '../../components/ReportSheet.module.css'
import { tagKey } from '../../utils/tasteStart.ts'
import { tagLabel } from './shared.ts'

export default function QueryReportSheet({ round, language, t, onClose, onSubmit, onCancel }) {
  const prev = round.queryReport || null
  const [picked, setPicked] = useState(() => (prev?.tags || []).map(tagKey))
  const [text, setText] = useState(prev?.text || '')
  const [sending, setSending] = useState(false)
  const allTags = round.tags
  const canSend = (picked.length > 0 || text.trim().length > 0) && !sending

  async function run(fn) {
    setSending(true)
    try { await fn() } finally { setSending(false) }
  }
  function send() {
    return run(() => onSubmit({
      tags: allTags.filter(tg => picked.includes(tagKey(tg))).map(tg => ({ axis: tg.axis, value: tg.value })),
      text: text.trim(),
    }))
  }

  return (
    <ReportSheet
      title={t('search.tasteQueryTitle')}
      sub={prev ? t('search.tasteQuerySubPrev') : t('search.tasteQuerySub')}
      closeLabel={t('search.tasteReportClose')}
      onClose={onClose}
    >
      <div className={rs.chips}>
        {allTags.map(tg => {
          const k = tagKey(tg)
          const on = picked.includes(k)
          return (
            <button
              key={k} type="button" aria-pressed={on}
              className={`${btn.chip} ${rs.strongPick}`}
              onClick={() => setPicked(on ? picked.filter(x => x !== k) : [...picked, k])}
            >
              <span style={{ textDecoration: on ? 'line-through' : 'none' }}>
                {tg.polarity === 'exclude' ? '− ' : ''}{tagLabel(tg, language)}
              </span>
              <span aria-hidden="true">×</span>
            </button>
          )
        })}
      </div>
      <input
        className={rs.input} value={text} maxLength={500}
        aria-label={t('search.tasteQueryPlaceholder')}
        placeholder={t('search.tasteQueryPlaceholder')}
        onChange={e => setText(e.target.value)}
      />
      <div className={rs.actions}>
        {prev && (
          <button type="button" className={`${btn.secondary} ${rs.side}`} disabled={sending} onClick={() => run(onCancel)}>
            {t('search.tasteReportCancel')}
          </button>
        )}
        <button type="button" className={`${btn.cta} ${rs.main}`} disabled={!canSend} onClick={send}>
          {prev ? t('search.tasteReportEdit') : t('search.tasteQuerySend')}
        </button>
      </div>
    </ReportSheet>
  )
}
