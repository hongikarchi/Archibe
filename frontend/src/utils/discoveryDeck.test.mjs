import test from 'node:test'
import assert from 'node:assert/strict'
import { TRIGGER_CARD_ID, planDeckRefresh, refreshedDeck, withoutCard } from './discoveryDeck.ts'

const card = id => ({ canonical_bld_id: id })
const trigger = { canonical_bld_id: TRIGGER_CARD_ID, __trigger: true }

test('refresh excludes the current cards and keeps an unanswered trigger card', () => {
  const deck = [trigger, card('a'), card('b')]
  assert.deepEqual(planDeckRefresh(deck), { exclude: deck, trigger })
  assert.deepEqual(refreshedDeck([card('c')], trigger), [trigger, card('c')])
})

test('without a trigger card the new feed is the deck', () => {
  assert.equal(planDeckRefresh([card('a')]).trigger, null)
  assert.deepEqual(refreshedDeck([card('c')], null), [card('c')])
})

test('a swipe that lands after a refresh leaves the new cards alone', () => {
  const next = [card('c'), card('d')]
  assert.deepEqual(withoutCard(next, card('a')), next)
  assert.deepEqual(withoutCard(next, card('c')), [card('d')])
})
