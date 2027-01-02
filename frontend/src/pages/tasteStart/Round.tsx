import { useMemo } from 'react'
import btn from '../../components/Button.module.css'
import { buildChips, tagKey, keptCards } from '../../utils/tasteStart.ts'
import CardStack from './CardStack.tsx'
import { LoadingBlock, UserBubble } from './RoundBlocks.tsx'
import { tagLabel } from './shared.ts'
import ps from '../TasteStartPage.module.css'

function TagChip({ tag, matched, language, t }) {
  const state = matched ? t('search.tasteTagMatched') : t('search.tasteTagMissed')
  return (
    <span title={state} className={ps.tag} style={{ opacity: matched ? 1 : 0.5 }}>
      {tagLabel(tag, language)}
      <span className={ps.srOnly}>{` (${state})`}</span>
    </span>
  )
}

export default function Round({ round, isLatest, language, t, busy, starting, onStep, onFindAgain, onStart, onCardReport, onCardCancel, onQuerySheet, sheetOpen }) {
  const front = round.cards[round.index] || round.cards[0]
  const chips = useMemo(() => buildChips(round.tags, front?.matched_keys), [round.tags, front])
  const excluded = round.tags.filter(tg => tg.polarity === 'exclude')
  const n = round.cards.length
  const reports = round.reports || {}
  const kept = keptCards(round.cards, reports).length
  // One arch per view: only the latest round gets it.
  const say = isLatest && n > 0 ? t(`search.tastePicked${Math.min(n, 3)}`) : null
  return (
    <div id={`taste-round-${round.id}`} style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      <UserBubble text={round.text} />

      <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-start', gap: 6 }}>
        {(chips.length > 0 || excluded.length > 0) && (
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6 }}>
            {chips.map(({ tag, matched }) => (
              <TagChip key={tagKey(tag)} tag={tag} matched={matched} language={language} t={t} />
            ))}
            {excluded.map(tg => (
              <span key={`exclude:${tagKey(tg)}`} className={`${ps.tag} ${ps.tagExcluded}`}>
                {t('search.tasteTagExcluded', { label: tagLabel(tg, language) })}
              </span>
            ))}
          </div>
        )}
        {round.source === 'dictionary' && (
          <div style={{ fontSize: 'var(--fs-caption)', color: 'var(--color-text-muted)', wordBreak: 'keep-all' }}>
            {t('search.tasteWordsOnly')}
          </div>
        )}
        {round.tags.length > 0 && (
          <button type="button" className={ps.queryLink} onClick={() => onQuerySheet(round.id)}>
            {round.queryReport ? t('search.tasteQueryLinkSent') : t('search.tasteQueryLink')}
          </button>
        )}
      </div>

      {n === 0 ? (
        <div style={{ fontSize: 'var(--fs-body)', color: 'var(--color-text-muted)', textAlign: 'center', padding: '16px 0' }}>
          {t('search.tasteNoCards')}
        </div>
      ) : busy ? (
        <LoadingBlock label={t('search.tasteRoundLoading')} arch={isLatest} />
      ) : (
        <>
          <CardStack
            round={round} index={round.index}
            onStep={dir => onStep(round.id, dir)}
            rankLabel={k => t('search.tasteRankLabel', { n: k })}
            t={t} language={language} sheetOpen={sheetOpen} say={say}
            onSubmitReport={(j, form) => onCardReport(round.id, j, form)}
            onCancelReport={j => onCardCancel(round.id, j)}
          />
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12, fontSize: 'var(--fs-body)', color: 'var(--color-text-muted)', fontWeight: 500 }}>
            <span>{front && front.total > 0 && t('search.tasteTagsMatch', { n: front.total, m: front.hit })}</span>
            <span className={ps.srOnly}>{t('search.tasteCardPosition', { k: round.index + 1, n })}</span>
            <span style={{ display: 'flex', gap: 14, padding: '0 6px' }} aria-hidden="true">
              {round.cards.map((_, j) => (
                <span key={j} style={{
                  width: 9, height: 9, borderRadius: '50%',
                  background: 'var(--accent-1)', opacity: j === round.index ? 1 : 0.3,
                  outline: reports[round.cards[j].card.image_id] ? '2px solid var(--color-destructive)' : 'none',
                }} />
              ))}
            </span>
          </div>
        </>
      )}

      {isLatest && (
        <div>
          <div className={ps.actions}>
            <button type="button" data-taste-cta="" className={`${btn.strong} ${ps.start}`} disabled={kept === 0 || busy || starting} onClick={() => onStart(round)} aria-busy={starting}>
              {starting ? t('search.tasteStarting') : kept === n ? t('search.tasteStartSwiping') : t('search.tasteStartSwipingN', { n: kept })}
            </button>
            <button type="button" className={`${btn.secondary} ${ps.again}`} disabled={busy || starting || round.exhausted} onClick={() => onFindAgain(round.id)}>
              {t('search.tasteFindAgain')}
            </button>
          </div>
          {round.exhausted && (
            <div style={{ fontSize: 'var(--fs-caption)', color: 'var(--color-text-dim)', textAlign: 'center', marginTop: 8 }}>
              {t('search.tasteNoMoreCards')}
            </div>
          )}
        </div>
      )}
    </div>
  )
}
