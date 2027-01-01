/**
 * api/people.js
 * Social board feed endpoints (/people).
 */

import { callApi } from './core.ts'
import type { PeopleDiscoveryResponse } from '../types/api.ts'

/**
 * One page of the public-board feed.
 * filter: absent (all) | 'inspired' | 'opposite' | a 4-letter type code.
 * Resolves { results, has_more, next_cursor }; 403 { detail: 'assessment_required' }
 * is thrown (err.status / err.data) so the page can show its CTA.
 */
export async function getPeopleDiscovery({ filter, cursor, pageSize }: { filter?: string, cursor?: string | null, pageSize?: number } = {}): Promise<PeopleDiscoveryResponse> {
  const qs = new URLSearchParams()
  if (filter && filter !== 'all') qs.set('filter', filter)
  if (cursor) qs.set('cursor', cursor)
  if (pageSize) qs.set('page_size', String(pageSize))
  const query = qs.toString() ? `?${qs.toString()}` : ''
  return await callApi('GET', `/people/${query}`)
}
