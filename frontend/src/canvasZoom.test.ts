// Run with `yarn test` (Node's own runner; Node 22.6+ strips the types).
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { MAX_ZOOM, boxView, zoomOfKey } from '../../runtime/shared/zoom.ts'

const key = (k: string, mods: Partial<{ code: string; shiftKey: boolean; altKey: boolean; metaKey: boolean; ctrlKey: boolean }> = {}) => ({
  key: k,
  code: '',
  shiftKey: false,
  altKey: false,
  metaKey: false,
  ctrlKey: false,
  ...mods,
})

test('zoom to selection leaves the padding on the side that limits it, and centres the other', () => {
  // A 872 by 81 tile in a 968 by 800 room: the width limits, so 48px stand on the left and right.
  const v = boxView({ x: 0, y: 0, w: 872, h: 81 }, { w: 968, h: 800 }, 48, 0.1)
  assert.ok(Math.abs(v.z - (968 - 96) / 872) < 1e-9)
  assert.ok(Math.abs(v.x - 48) < 1e-9)
  assert.ok(Math.abs(v.y - (400 - (81 / 2) * v.z)) < 1e-9)
})

test('a small box stops at the largest zoom and stays centred', () => {
  const v = boxView({ x: 100, y: 100, w: 20, h: 20 }, { w: 1000, h: 800 }, 48, 0.1)
  assert.equal(v.z, MAX_ZOOM)
  assert.equal(v.x, 500 - 110 * MAX_ZOOM)
  assert.equal(v.y, 400 - 110 * MAX_ZOOM)
})

test('a box too big for the floor stops at the floor', () => {
  assert.equal(boxView({ x: 0, y: 0, w: 100_000, h: 100_000 }, { w: 1000, h: 800 }, 0, 0.5).z, 0.5)
})

test('an empty box does not divide by zero', () => {
  assert.equal(boxView({ x: 5, y: 5, w: 0, h: 0 }, { w: 1000, h: 800 }, 48, 0.1).z, MAX_ZOOM)
})

test('⌘ or Ctrl with = and − step the canvas; the numpad keys too', () => {
  assert.equal(zoomOfKey(key('=', { metaKey: true })), 'in')
  assert.equal(zoomOfKey(key('+', { ctrlKey: true, shiftKey: true })), 'in')
  assert.equal(zoomOfKey(key('-', { metaKey: true })), 'out')
  assert.equal(zoomOfKey(key('', { code: 'NumpadSubtract', ctrlKey: true })), 'out')
  assert.equal(zoomOfKey(key('0', { metaKey: true })), null)
  assert.equal(zoomOfKey(key('=', { metaKey: true, altKey: true })), null)
})

test('the plain zoom keys', () => {
  assert.equal(zoomOfKey(key('=')), 'in')
  assert.equal(zoomOfKey(key('-')), 'out')
  assert.equal(zoomOfKey(key('!', { code: 'Digit1', shiftKey: true })), 'fit')
  assert.equal(zoomOfKey(key(')', { code: 'Digit0', shiftKey: true })), '1')
  assert.equal(zoomOfKey(key('@', { code: 'Digit2', shiftKey: true })), 'selection')
  // The digits alone, or with ⌘, are not the canvas's.
  assert.equal(zoomOfKey(key('1', { code: 'Digit1' })), null)
  assert.equal(zoomOfKey(key('1', { code: 'Digit1', shiftKey: true, metaKey: true })), null)
})
