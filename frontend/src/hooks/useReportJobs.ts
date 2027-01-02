import { useSyncExternalStore } from 'react'
import { generateReport } from '../api/projects.ts'
import { countStep } from '../api/visits.ts'
import { createReportJobs } from '../utils/reportJobs.ts'

// App-wide in-flight store for report generation + regeneration (see utils/reportJobs.ts).
export const reportJobs = createReportJobs(async (id, opts) => {
  const data = await generateReport(id, opts)
  if (data?.final_report) countStep('report')
  return data
})

/** Subscribe to one board's regeneration outcome: { failed }. */
export function useReportRegenState(projectId: string | undefined) {
  const failed = useSyncExternalStore(reportJobs.subscribe, () => reportJobs.regenFailed(projectId))
  return { failed }
}
