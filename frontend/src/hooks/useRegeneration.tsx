import { useCallback, useEffect, useRef, useState } from 'react'
import { reportJobs } from './useReportJobs.ts'
import { isLegacyAxisScores } from '../utils/axisScores.ts'
import { useTranslation } from '../i18n/index.ts'
import ConfirmDialog from '../components/ConfirmDialog.tsx'
import Toast from '../components/Toast.tsx'

const TOAST_MS = 2000

/**
 * useRegeneration — owner-only persona REPORT regeneration (FULL-REPORT-UI-1 WP2).
 *
 *   const regen = useRegeneration({ projectId, enabled: isOwner, axisScores, onReportRegenerated })
 *   regen.reportProps.onRegenerateReport
 *   {regen.overlay}                                  // confirm dialog + toast
 *
 * Options
 *   projectId             project UUID
 *   enabled               owner gate. false -> no handler is returned (controls stay hidden)
 *                         and nothing can POST; viewers must pass false.
 *   axisScores            current axis_scores (selects the legacy confirm copy)
 *   onReportRegenerated   ({ final_report, axis_scores }) => void, called on report success
 *                         (parent replaces its state; scroll position is untouched)
 *
 * Returns
 *   reportProps { onRegenerateReport, regenerating, regenMessage }
 *   overlay     React node: the confirm dialog + toast; render once anywhere in the screen
 *   showToast   (text) => void  one at a time, 2 s
 */
export function useRegeneration({ projectId, enabled = false, axisScores = null, onReportRegenerated }: { projectId: any; enabled?: boolean; axisScores?: any; onReportRegenerated?: any }) { // TODO(ts)
  const { t } = useTranslation()
  const [confirm, setConfirm] = useState(false)
  const [toast, setToast] = useState(null)
  const [reportBusy, setReportBusy] = useState(false)
  const [reportFailed, setReportFailed] = useState(false)
  const timerRef = useRef(null)
  const aliveRef = useRef(true)
  const busyRef = useRef(false)
  const onDoneRef = useRef(onReportRegenerated)
  useEffect(() => { onDoneRef.current = onReportRegenerated })
  useEffect(() => {
    aliveRef.current = true
    return () => { aliveRef.current = false; clearTimeout(timerRef.current) }
  }, [])

  const showToast = useCallback(text => {
    setToast({ text, key: Date.now() })
    clearTimeout(timerRef.current)
    timerRef.current = setTimeout(() => setToast(null), TOAST_MS)
  }, [])

  const onRegenerateReport = useCallback(() => {
    if (!busyRef.current) setConfirm(true)
  }, [])

  const cancel = useCallback(() => setConfirm(false), [])

  const confirmReport = useCallback(async () => {
    setConfirm(false)
    if (!enabled || !projectId || busyRef.current) return
    busyRef.current = true
    setReportBusy(true)
    setReportFailed(false)
    try {
      const data = await reportJobs.regenerate(projectId)
      if (!data?.final_report) throw new Error('empty report')
      if (!aliveRef.current) return
      onDoneRef.current?.(data)
      showToast(t('persona.reportRegenDone'))
    } catch (err) {
      console.error(`[reportPath:useRegeneration.confirmReport] project=${projectId}`, err)
      if (aliveRef.current) setReportFailed(true)
    } finally {
      busyRef.current = false
      if (aliveRef.current) setReportBusy(false)
    }
  }, [enabled, projectId, showToast, t])

  const legacy = isLegacyAxisScores(axisScores)
  const overlay = enabled ? (
    <>
      <ConfirmDialog
        open={confirm}
        title={t('persona.reportRegenTitle')}
        body={t(legacy ? 'persona.reportRegenBodyLegacy' : 'persona.reportRegenBody')}
        confirmLabel={t('persona.regenOk')}
        cancelLabel={t('persona.regenCancel')}
        onConfirm={confirmReport}
        onCancel={cancel}
      />
      <Toast message={toast} />
    </>
  ) : null

  return {
    reportProps: {
      onRegenerateReport: enabled ? onRegenerateReport : undefined,
      regenerating: reportBusy,
      regenMessage: reportFailed ? t('persona.regenFail') : '',
    },
    overlay,
    showToast,
  }
}
