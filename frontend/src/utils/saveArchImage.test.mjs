import test from 'node:test'
import assert from 'node:assert/strict'
import { archFileName, squareLayout } from './saveArchImage.ts'

test('the file is named after the persona, with a fallback', () => {
  assert.equal(archFileName('Quiet Concrete!'), 'archibe-quiet-concrete.png')
  assert.equal(archFileName('컨템포러리 미니멀리스트'), 'archibe-컨템포러리-미니멀리스트.png')
  assert.equal(archFileName('  '), 'archibe-persona-arch.png')
  assert.equal(archFileName(undefined), 'archibe-persona-arch.png')
})

test('the basic arch stands in the middle, its drawing box at the computed place', () => {
  const { size, width, centre, bottom, viewBox } = squareLayout(null)
  assert.equal(size, 1080)
  assert.equal(centre, 540)
  const [x, y, w, h] = viewBox
  const unit = size / w
  assert.equal(w, h)
  assert.ok(Math.abs((4 - x) * unit - (centre - width / 2)) < 1e-6)
  assert.ok(Math.abs((3.9 + 16.2 - y) * unit - bottom) < 1e-6)
})

test('a side object moves the arch left; a shown head part leaves its size', () => {
  const parts = { v: 1, body: 'wood', head: 'little', side: 'bench' }
  const layout = squareLayout(parts)
  assert.ok(layout.centre < 540)
  assert.equal(layout.width, squareLayout(null).width)
})
