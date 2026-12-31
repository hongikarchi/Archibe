import { test } from 'node:test'
import assert from 'node:assert/strict'
import { safeReturnPath, rememberReturn, takeReturn, clearReturn } from './loginReturn.ts'

const store = new Map()
globalThis.sessionStorage = {
  getItem: k => (store.has(k) ? store.get(k) : null),
  setItem: (k, v) => store.set(k, String(v)),
  removeItem: k => store.delete(k),
}

const BOARD = '/board/0f8fad5b-d9cb-469f-a165-70867728950e'

test('only a numeric profile or a board uuid is accepted', () => {
  assert.equal(safeReturnPath('/user/12'), '/user/12')
  assert.equal(safeReturnPath(BOARD), BOARD)
  for (const bad of [
    '//evil', '//evil.example/user/1', '/user/1?x', '/user/1#x', '/user/1/', '/user/1/x', '/user/me',
    'https://evil.example/user/1', 'javascript:alert(1)', '/board/1', `${BOARD}/report`, '/user/1\n',
    ' /user/1', '', null, undefined, 7,
  ]) {
    assert.equal(safeReturnPath(bad), null, String(bad))
  }
})

test('a remembered path is used once', () => {
  rememberReturn('/user/5')
  assert.equal(takeReturn(), '/user/5')
  assert.equal(takeReturn(), null)
})

test('a bad path is neither written nor read back', () => {
  rememberReturn('//evil')
  assert.equal(store.size, 0)
  store.set('archithon_login_return', 'https://evil.example')
  assert.equal(takeReturn(), null)
  assert.equal(store.size, 0)
})

test('clearing forgets the path', () => {
  rememberReturn(BOARD)
  clearReturn()
  assert.equal(takeReturn(), null)
})
