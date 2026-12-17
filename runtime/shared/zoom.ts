// The arithmetic of the canvas's zoom, apart from the page: where a box lands, and which key asks for which zoom.
import type { ZoomTo } from './protocol'

export const MAX_ZOOM = 2

export type Box = { x: number; y: number; w: number; h: number }

// The view that shows `box` (in the canvas's own coordinates) in a room `pad` px short of every edge, centred, at the largest
// zoom that fits it, held between `min` and `max`.
export function boxView(box: Box, room: { w: number; h: number }, pad: number, min: number, max = MAX_ZOOM) {
  const fit = Math.min((room.w - 2 * pad) / Math.max(box.w, 1), (room.h - 2 * pad) / Math.max(box.h, 1))
  const z = Math.min(max, Math.max(min, fit))
  return { z, x: room.w / 2 - (box.x + box.w / 2) * z, y: room.h / 2 - (box.y + box.h / 2) * z }
}

// The zoom a key asks for, or null. `mod` is ⌘ or Ctrl.
export function zoomOfKey(e: Pick<KeyboardEvent, 'key' | 'code' | 'shiftKey' | 'altKey' | 'metaKey' | 'ctrlKey'>): ZoomTo | null {
  const plus = e.key === '+' || e.key === '=' || e.code === 'NumpadAdd'
  const minus = e.key === '-' || e.key === '_' || e.code === 'NumpadSubtract'
  if ((e.metaKey || e.ctrlKey) && !e.altKey) return plus ? 'in' : minus ? 'out' : null
  if (e.metaKey || e.ctrlKey || e.altKey) return null
  if (plus) return 'in'
  if (minus) return 'out'
  if (e.shiftKey && e.code === 'Digit1') return 'fit'
  if (e.shiftKey && e.code === 'Digit0') return '1'
  if (e.shiftKey && e.code === 'Digit2') return 'selection'
  return null
}
