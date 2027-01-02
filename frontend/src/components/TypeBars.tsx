import { AXIS_KEYS } from '../constants/personalityTypes.ts'
import { useTranslation } from '../i18n/index.ts'
import { axisSide, DECISION_SPEED, ROW_ORDER } from '../utils/personality.ts'
import s from './TypeBars.module.css'

/*
 * Four two-ended bars and the four words that make the type (DESIGN.md §8.14).
 * `compare` (values of the viewer) is a ring on each track. Without `vector`:
 * empty tracks. `onAccent` is for the accent card of the result screen.
 */
interface TypeBarsProps {
  vector: number[] | null
  compare?: number[] | null
  onAccent?: boolean
}

export default function TypeBars({ vector, compare = null, onAccent = false }: TypeBarsProps) {
  const { t } = useTranslation()
  const root = onAccent ? `${s.root} ${s.onAccent}` : s.root
  const viewer = vector ? compare : null
  const sideText = (values: number[], i: number) => {
    const { word, percent } = axisSide(values, i)
    return `${t(word)} ${percent}%`
  }
  // The word stands where the placeholder is, emphasised.
  const [noteBefore, noteAfter] = String(t('profilePersonality.decisionNote')).split('{word}')

  const rows = ROW_ORDER.map(i => {
    const axis = AXIS_KEYS[i]
    const side = vector && axisSide(vector, i)
    const label = vector && [
      `${t(`personality.axis.${axis}`)}: ${sideText(vector, i)}`,
      viewer && t('profilePersonality.viewerSide', { value: sideText(viewer, i) }),
    ].filter(Boolean).join(', ')
    return (
      <div key={axis} {...(label ? { role: 'img', 'aria-label': label } : {})}>
        <div className={s.ends}>
          <span className={side && !side.plus ? s.lean : undefined}>
            {t(`personality.pole.${axis}.minus`)}{side && !side.plus && ` ${side.percent}%`}
          </span>
          <span className={side?.plus ? s.lean : undefined}>
            {side?.plus && `${side.percent}% `}{t(`personality.pole.${axis}.plus`)}
          </span>
        </div>
        <div className={s.track}>
          {vector && (
            <span
              className={vector[i] > 0 ? s.fillPlus : s.fillMinus}
              style={{ width: `${Math.abs(vector[i]) * 50}%` }}
            />
          )}
          {viewer && <span className={s.me} style={{ left: `${(viewer[i] + 1) * 50}%` }} />}
        </div>
      </div>
    )
  })

  if (!vector) {
    return (
      <div className={root} role="img" aria-label={t('profilePersonality.notAssessedTitle')}>
        <div className={s.rows}>{rows}</div>
      </div>
    )
  }

  return (
    <div className={root}>
      <div className={s.rows}>{rows}</div>
      {viewer && (
        <p className={s.legend}>
          <span className={s.me} aria-hidden="true" />
          {t('profilePersonality.legend')}
        </p>
      )}
      <div className={s.words}>
        {ROW_ORDER.map((i, row) => (
          // The "+" stays with its pill when the line wraps.
          <span key={i} className={s.word}>
            <span className={s.pill}>{t(axisSide(vector, i).word)}</span>
            {row < ROW_ORDER.length - 1 && '+'}
          </span>
        ))}
      </div>
      <p className={s.note}>{t('profilePersonality.oneOfSixteen')}</p>
      <p className={s.note}>
        {noteBefore}<b className={s.lean}>{t(axisSide(vector, DECISION_SPEED).word)}</b>{noteAfter}
      </p>
    </div>
  )
}
