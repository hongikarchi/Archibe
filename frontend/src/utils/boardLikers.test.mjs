import test from 'node:test'
import assert from 'node:assert/strict'
import { likedBySentence, mergeLikers, followPill } from './boardLikers.ts'

test('likedBySentence: nobody, one, two, many', () => {
  assert.equal(likedBySentence(0), null)
  assert.equal(likedBySentence(undefined), null)
  assert.deepEqual(likedBySentence(1), { key: 'likers.one', n: 0 })
  assert.deepEqual(likedBySentence(2), { key: 'likers.oneOther', n: 1 })
  assert.deepEqual(likedBySentence(12), { key: 'likers.many', n: 11 })
})

test('mergeLikers: appends in order, drops repeats, does not mutate', () => {
  const prev = [{ user_id: 1 }, { user_id: 2 }]
  const out = mergeLikers(prev, [{ user_id: 2 }, { user_id: 3 }, { user_id: 3 }])
  assert.deepEqual(out.map(p => p.user_id), [1, 2, 3])
  assert.equal(prev.length, 2)
  assert.deepEqual(mergeLikers(prev, null), prev)
})

test('followPill: me and closed targets show nothing', () => {
  assert.equal(followPill({ is_me: true, can_follow: true }), null)
  assert.equal(followPill({ is_following: false, can_follow: false }), null)
  assert.equal(followPill({ is_me: true }, 'verify_required'), null)
})

test('followPill: follow, follow back, following, verify gate', () => {
  assert.equal(followPill({ can_follow: true }), 'follow')
  assert.equal(followPill({ can_follow: true, is_followed_by: true }), 'followBack')
  assert.equal(followPill({ is_following: true, can_follow: false }), 'following')
  assert.equal(followPill({ can_follow: false }, 'verify_required'), 'follow')
})
