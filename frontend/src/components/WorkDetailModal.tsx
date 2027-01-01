/**
 * WorkDetailModal — one uploaded work, in a sheet (DESIGN.md §8.10).
 *
 * Props:
 *   uploadId {string}   — work upload_id to fetch
 *   onClose  {Function} — called when the user closes the sheet
 *
 * The sheet title is the work title; while loading or after an error there is
 * none, so the sheet is named by that state instead.
 */

import { useState, useEffect, useCallback } from 'react'
import { getWork } from '../api/works.ts'
import { useTranslation } from '../i18n/index.ts'
import Modal from './Modal.tsx'
import btn from './Button.module.css'
import w from './Window.module.css'
import type { WorkDetail } from '../types/api.ts'
import styles from './WorkDetailModal.module.css'

// Chevron left icon
function IconChevronLeft() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none"
      stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"
      aria-hidden="true">
      <polyline points="15 18 9 12 15 6" />
    </svg>
  )
}

// Chevron right icon
function IconChevronRight() {
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none"
      stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"
      aria-hidden="true">
      <polyline points="9 18 15 12 9 6" />
    </svg>
  )
}

interface WorkDetailModalProps {
  uploadId?: number | string | null
  onClose: () => void
}

export default function WorkDetailModal({ uploadId, onClose }: WorkDetailModalProps) {
  const { t } = useTranslation()

  const [work, setWork] = useState<WorkDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<boolean | null>(null)
  const [imgIndex, setImgIndex] = useState(0)

  // Fetch on mount
  useEffect(() => {
    if (!uploadId) return
    let cancelled = false
    setLoading(true)
    setError(null)
    setWork(null)
    setImgIndex(0)
    getWork(uploadId)
      .then(data => { if (!cancelled) setWork(data) })
      .catch(() => { if (!cancelled) setError(true) })
      .finally(() => { if (!cancelled) setLoading(false) })
    return () => { cancelled = true }
  }, [uploadId])

  const handlePrev = useCallback(() => {
    setImgIndex(i => Math.max(0, i - 1))
  }, [])

  const handleNext = useCallback((total: number) => {
    setImgIndex(i => Math.min(total - 1, i + 1))
  }, [])

  // Status badge classes
  function badgeClass(status?: string) {
    if (status === 'published')  return styles.badgePublished
    if (status === 'processing') return styles.badgeProcessing
    return styles.badgeRejected
  }

  function statusLabel(status?: string) {
    if (status === 'published')  return t('workDetail.status.published')
    if (status === 'processing') return t('workDetail.status.processing')
    return t('workDetail.status.rejected')
  }

  const galleryUrls = work?.gallery_urls || []
  const hasMultiple = galleryUrls.length > 1

  const shown = !loading && !error ? work : null
  // Program is stored in English; show the app's label where it has one.
  const programKey = `uploadWork.programs.${shown?.program}`
  const program = shown?.program && t(programKey) !== programKey ? t(programKey) : shown?.program
  const metaLine = [program, shown?.location_city, shown?.location_country, shown?.project_year].filter(Boolean).join(', ')

  return (
    <Modal
      open
      portal
      onClose={onClose}
      zIndex={300}
      closeLabel={t('workDetail.close')}
      title={shown?.title}
      ariaLabel={t(loading ? 'workDetail.loading' : 'workDetail.error')}
    >
      {/* Loading state */}
      {loading && (
        <div style={{
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          padding: '60px 24px',
          gap: 16,
        }}>
          <div className={styles.spinner} />
          <span style={{ fontSize: 'var(--fs-body)', color: 'var(--color-text-muted)' }}>
            {t('workDetail.loading')}
          </span>
        </div>
      )}

      {/* Error state */}
      {!loading && error && (
        <div style={{
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          padding: '60px 24px',
          gap: 16,
          textAlign: 'center',
        }}>
          <p style={{ margin: 0, fontSize: 'var(--fs-emphasis)', color: 'var(--color-text)', fontWeight: 600 }}>
            {t('workDetail.error')}
          </p>
          <button type="button" className={btn.secondary} onClick={onClose}>
            {t('workDetail.close')}
          </button>
        </div>
      )}

      {/* Success state */}
      {!loading && !error && work && (
        <>
          {metaLine && <p className={w.text}>{metaLine}</p>}

          <div className={styles.galleryWrap}>
            {galleryUrls.length > 0 ? (
              <img
                key={imgIndex}
                src={galleryUrls[imgIndex]}
                alt={`${work.title} — ${imgIndex + 1}`}
                className={styles.galleryImg}
              />
            ) : work.cover_url ? (
              <img
                src={work.cover_url}
                alt={work.title}
                className={styles.galleryImg}
              />
            ) : (
              <div style={{
                width: '100%',
                height: '100%',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                color: 'var(--color-text-muted)',
                fontSize: 'var(--fs-caption)',
              }} />
            )}

            {/* Left / right arrows — only when multiple images */}
            {hasMultiple && imgIndex > 0 && (
              <button
                type="button"
                className={`${styles.arrowBtn} ${styles.arrowLeft}`}
                onClick={handlePrev}
                aria-label={t('modalB3.workDetail.prevImage')}
              >
                <IconChevronLeft />
              </button>
            )}
            {hasMultiple && imgIndex < galleryUrls.length - 1 && (
              <button
                type="button"
                className={`${styles.arrowBtn} ${styles.arrowRight}`}
                onClick={(e) => { e.stopPropagation(); handleNext(galleryUrls.length) }}
                aria-label={t('modalB3.workDetail.nextImage')}
              >
                <IconChevronRight />
              </button>
            )}

            {/* Index badge */}
            {hasMultiple && (
              <span className={styles.indexBadge}>
                {imgIndex + 1}/{galleryUrls.length}
              </span>
            )}
          </div>

          <span className={`${styles.badge} ${badgeClass(work.status)}`}>
            {statusLabel(work.status)}
          </span>
        </>
      )}
    </Modal>
  )
}
