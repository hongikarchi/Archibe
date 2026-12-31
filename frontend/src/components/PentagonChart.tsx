import styles from './PentagonChart.module.css'
import { AXIS_KEYS } from '../constants/personalityTypes.ts'
import { useTranslation } from '../i18n/index.ts'
import { axisPoint, pentagonPoints } from '../utils/pentagon.ts'

/*
 * The flat personality pentagon (DESIGN.md §8.14), always drawn on an accent
 * ground: darker shade = the frame, white = the person's shape.
 *  - `small`: inside the photo circle, no labels.
 *  - `large`: sheet and result screen, with axis labels.
 * `compare` (values of the viewer) is drawn over it as a dashed outline.
 */
const SIZES = {
  small: { w: 148, h: 148, cx: 74, cy: 80, r: 58, frame: 10, shape: 7 },
  large: { w: 346, h: 282, cx: 173, cy: 154, r: 99, frame: 18, shape: 12 },
}
const FULL = [1, 1, 1, 1, 1]

interface PentagonChartProps {
  vector: number[]
  compare?: number[] | null
  size?: keyof typeof SIZES
}

export default function PentagonChart({ vector, compare = null, size = 'large' }: PentagonChartProps) {
  const { t } = useTranslation()
  const { w, h, cx, cy, r, frame, shape } = SIZES[size]
  const large = size === 'large'
  const person = pentagonPoints(vector, r, cx, cy)
  const mine = compare && pentagonPoints(compare, r, cx, cy)

  return (
    <svg
      viewBox={`0 0 ${w} ${h}`}
      width={w}
      height={h}
      className={styles.root}
      role={large ? 'img' : undefined}
      aria-label={large ? t('personCard.axisAria') : undefined}
      aria-hidden={large ? undefined : true}
    >
      <polygon className={styles.frame} points={pentagonPoints(FULL, r, cx, cy)} strokeWidth={frame} />
      {FULL.map((_, i) => {
        const end = axisPoint(i, r + frame / 2, cx, cy)
        return <line key={i} className={styles.axis} x1={cx} y1={cy} x2={end.x} y2={end.y} />
      })}
      <polygon className={styles.shape} points={person} strokeWidth={shape} />
      {mine && (
        <>
          <polygon className={styles.compareHalo} points={mine} />
          <polygon className={styles.compare} points={mine} />
        </>
      )}
      {large && AXIS_KEYS.map((key, i) => {
        const at = axisPoint(i, r * 1.33, cx, cy)
        // The side labels stand above their corners, clear of the frame and of the edge.
        if (i === 1 || i === 4) {
          at.x = cx + (i === 1 ? 1 : -1) * r * 1.16
          at.y -= 24
        }
        return (
          <text key={key} className={styles.label} x={at.x} y={at.y} textAnchor="middle" dominantBaseline="middle">
            {t(`personality.axis.${key}`)}
          </text>
        )
      })}
    </svg>
  )
}
