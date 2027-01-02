import { InfoRow } from './SwipeCard.tsx'
import scene from './ArchScene.module.css'
import fb from './TasteFeedback.module.css'
import type { TasteStartCard, TranslateFn } from '../types/api.ts'

/**
 * Front-face layers of a taste-start card: the white name plate (closed), and,
 * when open, the dark gradient with the SwipeCard-style detail panel and the
 * gallery button. No text sits on the photo while closed.
 */
interface TasteCardDetailProps {
  card: TasteStartCard
  expanded?: boolean
  interactive?: boolean
  onOpenGallery?: React.MouseEventHandler<HTMLButtonElement>
  t: TranslateFn
}

export default function TasteCardDetail({ card, expanded, interactive, onOpenGallery, t }: TasteCardDetailProps) {
  const m = card.metadata || {}
  const country = m.axis_country
  const use = m.axis_typology
  const materialList = Array.isArray(m.axis_material_visual) ? m.axis_material_visual.slice(0, 3) : []
  const material = materialList.length ? materialList.join(', ') : null
  const galleryCount = (card.gallery || []).length
  const meta = [country, use].filter(Boolean).map(String).join(', ')

  return (
    <>
      <div style={{
        position: 'absolute', bottom: 0, left: 0, right: 0,
        height: expanded ? '100%' : 0,
        background: 'linear-gradient(to top, rgba(0,0,0,0.93) 0%, rgba(0,0,0,0.6) 38%, rgba(0,0,0,0.12) 72%, transparent 100%)',
        transition: 'height 0.42s cubic-bezier(0.32, 0, 0.18, 1)',
        pointerEvents: 'none',
      }} />

      {/* The scene palette keeps the plate white with ink text in every theme. */}
      <div className={`${scene.palette} ${fb.plate} ${expanded ? fb.plateHidden : ''}`}>
        <div className={fb.plateTitle}>{card.image_title}</div>
        <div className={fb.plateMeta}>{meta && `${meta}. `}{t('swipe.detail.tapForDetails')}</div>
      </div>

      <div style={{
        position: 'absolute', left: 0, right: 0, bottom: 0, maxHeight: '100%',
        display: 'flex', flexDirection: 'column', justifyContent: 'flex-end',
        padding: '16px 18px 20px', overflow: 'hidden', color: '#fff',
        transform: expanded ? 'translateY(0)' : 'translateY(100%)',
        // Collapsed panel is non-interactive; visibility flips after slide-out.
        visibility: expanded ? 'visible' : 'hidden',
        transition: expanded
          ? 'transform 0.42s cubic-bezier(0.32, 0, 0.18, 1), visibility 0s'
          : 'transform 0.42s cubic-bezier(0.32, 0, 0.18, 1), visibility 0s linear 0.42s',
      }}>
        <h2 style={{
          color: '#fff', fontSize: 'var(--fs-heading)', fontWeight: 700, lineHeight: 1.3, margin: '0 0 3px', flexShrink: 0,
          overflow: 'hidden', textOverflow: 'ellipsis',
          display: '-webkit-box', WebkitLineClamp: 2, WebkitBoxOrient: 'vertical',
        }}>{card.image_title}</h2>
        {m.axis_architects && (
          <p style={{ color: 'rgba(255,255,255,0.55)', fontSize: 'var(--fs-caption)', margin: '0 0 8px', fontStyle: 'italic', flexShrink: 0, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
            {m.axis_architects}
          </p>
        )}
        <div style={{ height: 1, background: 'rgba(255,255,255,0.1)', marginBottom: 8, flexShrink: 0 }} />
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '5px 16px', flex: '0 1 auto', minHeight: 0 }}>
          <InfoRow label={t('swipe.detail.labels.type')}       value={use} />
          <InfoRow label={t('swipe.detail.labels.country')}    value={country} />
          <InfoRow label={t('swipe.detail.labels.city')}       value={m.axis_city} />
          <InfoRow label={t('swipe.detail.labels.year')}       value={m.axis_year} />
          <InfoRow label={t('swipe.detail.labels.style')}      value={m.axis_style} />
          <InfoRow label={t('swipe.detail.labels.atmosphere')} value={m.axis_atmosphere} />
          <InfoRow label={t('swipe.detail.labels.material')}   value={material} />
        </div>
        {interactive && expanded && galleryCount > 0 && (
          <button type="button" className={fb.galBtn} style={{ marginTop: 10 }} data-nodrag="" onClick={onOpenGallery}>
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <rect x="3" y="3" width="18" height="18" rx="2" />
              <circle cx="8.5" cy="8.5" r="1.5" />
              <polyline points="21 15 16 10 5 21" />
            </svg>
            {t('swipe.detail.viewGallery', { n: galleryCount })}
          </button>
        )}
      </div>
    </>
  )
}
