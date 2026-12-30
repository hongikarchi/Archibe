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

/**
 * Runs the report step for `project`; returns the requests sent and the board afterwards.
 * `board: null` = the board cannot be read; `regenerated: null` = the regeneration fails.
 */
async function finishSession(project, { board, answer, regenerated = answer, allowFirst = true, pendingLike = null }) {
  reportJobs.reset()
  reportImageJobs.reset()
  const sent = []
  const realFetch = globalThis.fetch
  globalThis.fetch = async (url, { method = 'GET', body } = {}) => {
    const path = String(url).replace(/^.*\/api\/v1/, '')
    const parsed = body ? JSON.parse(body) : null
    sent.push({ call: `${method} ${path}`, body: parsed })
    const reply = path === BOARD ? board : parsed?.regenerate ? regenerated : answer
    if ((path === BOARD || path === REPORT) && !reply) return Response.json({ detail: 'no' }, { status: 500 })
    if (path === BOARD || path === REPORT) return Response.json(reply)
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
    hook.pendingLikeRef.current = pendingLike
    await hook.ensureFreshReport(project, { allowFirst })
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

const STORED = { final_report: { persona_type: 'Older' }, axis_scores: null, cached: true }
const regenerations = sent => sent.filter(s => s.body?.regenerate)

test('a stored report that is up to date is kept: the board is read once, nothing is made again', async () => {
  const { calls, project } = await finishSession(fresh, { board: { name: 'New', report_stale: false }, answer: STORED })
  assert.deepEqual(calls, [`POST ${REPORT}`, `GET ${BOARD}`])
  assert.deepEqual(project.finalReport, STORED.final_report)
  assert.equal(project.likesSinceResume, 0)
})

test('a stored report older than the likes is made again once', async () => {
  const { sent, calls, project } = await finishSession(fresh, { board: { name: 'New', report_stale: true }, answer: STORED, regenerated: NEW })
  // The last request is the name, as after every new report.
  assert.deepEqual(calls, [`POST ${REPORT}`, `GET ${BOARD}`, `POST ${REPORT}`, `GET ${BOARD}`])
  assert.deepEqual(regenerations(sent).map(s => s.body), [{ regenerate: true, client_liked_count: 2 }])
  assert.deepEqual(project.finalReport, NEW.final_report)
  assert.equal(project.likesSinceResume, 0)
})

test('a like still saving makes a stored report again although the server calls it up to date', async () => {
  const { sent, project } = await finishSession(fresh, {
    board: { name: 'New', report_stale: false, liked_ids: ['a', 'b', 'c'] }, answer: STORED, regenerated: NEW, pendingLike: { image_id: 'd' },
  })
  assert.deepEqual(regenerations(sent).map(s => s.body), [{ regenerate: true, client_liked_count: 4 }])
  assert.deepEqual(project.finalReport, NEW.final_report)
})

test('a stored report that could not be checked or made again is shown, and the likes stay counted', async () => {
  for (const [replies, count] of [[{ board: null }, 0], [{ board: { report_stale: true }, regenerated: null }, 1]]) {
    const { sent, project } = await finishSession(fresh, { answer: STORED, ...replies })
    assert.equal(sent.filter(s => s.call === `GET ${BOARD}`).length, 1)
    assert.equal(regenerations(sent).length, count)
    assert.deepEqual(project.finalReport, STORED.final_report)
    assert.equal(project.likesSinceResume, 2)
  }
})

test('the Finish button keeps the likes counted while the results page makes the first report', async () => {
  const { calls, project } = await finishSession(fresh, { board: null, answer: NEW, allowFirst: false })
  assert.deepEqual(calls, [])
  assert.equal(project.likesSinceResume, 2)
})
