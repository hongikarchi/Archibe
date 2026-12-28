/**
 * hooks/useSessionReport.test.mjs
 * Which requests the end of a swipe session sends (issue #447). The hook runs
 * once in a server render; its functions are then called as the app calls them.
 */
import test from 'node:test'
import assert from 'node:assert/strict'
import { createElement } from 'react'
import { renderToString } from 'react-dom/server'

globalThis.window ??= { location: { origin: 'https://app.example' }, dispatchEvent() {} }
globalThis.localStorage ??= { getItem: () => null, setItem() {}, removeItem() {} }

const { useSessionReport } = await import('./useSessionReport.ts')
const { reportJobs } = await import('./useReportJobs.ts')
const { reportImageJobs } = await import('./useReportImageJob.ts')

const BOARD = '/projects/b1/'
const REPORT = '/projects/b1/report/generate/'

/** Runs the report step for `project`; returns the requests sent and the board afterwards. */
async function finishSession(project, { board, answer }) {
  reportJobs.reset()
  reportImageJobs.reset()
  const sent = []
  const realFetch = globalThis.fetch
  globalThis.fetch = async (url, { method = 'GET', body } = {}) => {
    const path = String(url).replace(/^.*\/api\/v1/, '')
    sent.push({ call: `${method} ${path}`, body: body ? JSON.parse(body) : null })
    if (path === BOARD) return Response.json(board)
    if (path === REPORT) return Response.json(answer)
    return Response.json({ image_data: 'IMG', mime_type: 'image/png' })
  }
  try {
    let projects = [project]
    let hook
    const Host = () => {
      hook = useSessionReport({
        navigate() {}, onTempReportReady() {}, setProjects: update => { projects = update(projects) },
      })
      return null
    }
    renderToString(createElement(Host))
    await hook.ensureFreshReport(project, { allowFirst: true })
    await new Promise(r => setTimeout(r, 20))   // the name request is not awaited
    return { sent, calls: sent.map(s => s.call).filter(c => !c.includes('generate-image')), project: projects[0] }
  } finally {
    globalThis.fetch = realFetch
  }
}

const cards = n => Array.from({ length: n }, (_, i) => ({ image_id: `bld_${i}` }))
const fresh = { id: 'proj_1', backendId: 'b1', isTemp: true, projectName: 'Old', likedBuildings: cards(2), likesSinceResume: 2 }
const NEW = { final_report: { persona_type: 'New' }, axis_scores: null }

test('a fresh temp board asks for its first report without reading the board first', async () => {
  const { calls, project } = await finishSession(fresh, { board: { name: 'New' }, answer: NEW })
  assert.deepEqual(calls, [`POST ${REPORT}`, `GET ${BOARD}`])
  assert.equal(project.projectName, 'New')
})

test('a resumed temp board reads the server board before its report', async () => {
  const resumed = { ...fresh, id: 'b1', likedBuildings: cards(1), likesSinceResume: 1 }
  const board = { name: 'New', report_stale: true, final_report: { persona_type: 'Older', source_signature: 's' } }
  const { sent, calls } = await finishSession(resumed, { board, answer: NEW })
  assert.equal(calls[0], `GET ${BOARD}`)
  // The older report is replaced, not handed back as it is.
  assert.equal(sent.find(s => s.call === `POST ${REPORT}`).body.regenerate, true)
})

test('a stored report handed back by the server does not ask for the name', async () => {
  const { calls, project } = await finishSession(fresh, { board: { name: 'New' }, answer: { ...NEW, cached: true } })
  assert.deepEqual(calls, [`POST ${REPORT}`])
  assert.deepEqual(project.finalReport, NEW.final_report)
})
