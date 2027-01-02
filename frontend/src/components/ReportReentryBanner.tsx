import { useTranslation } from '../i18n/index.ts'
import { isAiName, localizeReport } from '../utils/reportText.ts'
import s from './ReportReentryBanner.module.css'
import btn from './Button.module.css'
import AiLabel from './AiLabel.tsx'
import ArchScene from './ArchScene.tsx'

/*
 * ReportReentryBanner — Taste-tab panel shown when a finished, unsaved report
 * exists (FULL-REPORT-UI-1 WP4). The caller places it; this renders the panel only.
 * Thumbnail = a small still arch scene.
 */
interface ReportReentryBannerProps {
  project?: { backendId?: string; finalReport?: Record<string, unknown> | null; personaArch?: unknown; [k: string]: unknown } | null
  onSave?: () => void
  onDelete?: () => void
}

export default function ReportReentryBanner({ project, onSave, onDelete }: ReportReentryBannerProps) {
  const { t, language } = useTranslation()
  const name = localizeReport(project?.finalReport || {}, language)?.persona_type || ''

  return (
    <div className={s.card}>
      <div className={s.top}>
        <div className={s.thumb}>
          <ArchScene still archShare={0.6} arch={project?.personaArch} />
        </div>
        <div className={s.text}>
          <p className={s.title}>{t('modalB3.reportBanner.body')}</p>
          {/* A report without a name must not start with the comma. */}
          <p className={s.sub}>{t('modalB3.reportBanner.sub', { name }).replace(/^, /, '')}{isAiName(project?.finalReport) && <> <AiLabel short /></>}</p>
        </div>
      </div>
      <div className={s.actions}>
        <button type="button" className={`${btn.secondary} ${s.del}`} onClick={onDelete}>
          {t('modalB3.reportBanner.delete')}
        </button>
        <button type="button" className={`${btn.strong} ${s.save}`} onClick={onSave}>
          {t('results.saveAndProfile')}
        </button>
      </div>
    </div>
  )
}
