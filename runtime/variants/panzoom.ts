// Pan and zoom for the canvas viewport: wheel and trackpad, drag and touch pinch. Fit is the layout's (layout.ts).
import { computed, reactive, ref } from 'vue'
import { MAX_ZOOM, boxView, type Box } from '../shared/zoom'

// The least any view may be fit to. What the user can zoom out to is the canvas's own floor (Canvas.vue): the smaller of
// half size and the fit zoom, never under this.
export const MIN_ZOOM = 0.05
// A pointer drag under this many px is a click.
const CLICK = 4

// `getRoom` is the part of the element the person can see (the panel may cover the rest); the element's own size by default.
export function usePanZoom(getEl: () => HTMLElement | null, getMin: () => number = () => MIN_ZOOM, getRoom?: () => { w: number; h: number }) {
  const clamp = (z: number) => Math.min(MAX_ZOOM, Math.max(getMin(), z))
  const view = reactive({ x: 0, y: 0, z: 1 })
  let travel = 0
  // Set once the user pans or zooms, so a late re-fit doesn't undo it.
  const flags = { touched: false }
  // The keys held for a tool (Space pans, Z zooms, Alt flips Z to zoom out), and what the pointer is doing. `used`: this
  // hold of Space panned, so its release must not click a focused button. `marquee`: the Z box, in the element's pixels.
  const tool = reactive({ space: false, z: false, alt: false, panning: false, used: false })
  const marquee = ref<Box | null>(null)
  const cursor = computed(() =>
    tool.panning ? 'grabbing' : tool.z ? (tool.alt ? 'zoom-out' : 'zoom-in') : tool.space ? 'grab' : '',
  )
  const room = () => {
    const el = getEl()
    return getRoom?.() ?? { w: el?.clientWidth ?? 0, h: el?.clientHeight ?? 0 }
  }

  function zoomAt(z: number, cx: number, cy: number) {
    flags.touched = true
    const next = clamp(z)
    const k = next / view.z
    view.x = cx - (cx - view.x) * k
    view.y = cy - (cy - view.y) * k
    view.z = next
  }
  function zoomBy(f: number) {
    const el = getEl()
    if (el) zoomAt(view.z * f, el.clientWidth / 2, el.clientHeight / 2)
  }
  function zoomTo(z: number) {
    const el = getEl()
    if (el) zoomAt(z, el.clientWidth / 2, el.clientHeight / 2)
  }
  // Show `box` (the canvas's own coordinates) with `pad` px around it.
  function fitBox(box: Box, pad: number) {
    flags.touched = true
    Object.assign(view, boxView(box, room(), pad, getMin()))
  }
  function attach(el: HTMLElement) {
    const pts = new Map<number, { x: number; y: number }>()
    let pinch: { d: number; z: number } | null = null
    let dragging = false
    // A Z press: where it began, until it ends as a click or a marquee.
    let zoomFrom: { x: number; y: number } | null = null
    // The click that ends a Space, Z or middle press is the canvas's, never a tile's or the page's.
    let swallow = false
    // A Safari pinch is under way (or ended a moment ago): its ctrl+wheel twin, if any, is not a second zoom.
    let gesture: { z: number } | null = null
    let gestureEnded = 0
    const local = (e: { clientX: number; clientY: number }) => {
      const r = el.getBoundingClientRect()
      return { x: e.clientX - r.left, y: e.clientY - r.top }
    }

    const onWheel = (e: WheelEvent) => {
      // Over a live tile too: the version is lifted out of its page (lift.ts), so there is nothing in it to scroll to.
      const zoom = e.ctrlKey || e.metaKey
      e.preventDefault()
      if (zoom && (gesture || performance.now() - gestureEnded < 150)) return
      flags.touched = true
      if (zoom) {
        const p = local(e)
        zoomAt(view.z * Math.exp(Math.max(-0.3, Math.min(0.3, -e.deltaY * 0.01))), p.x, p.y)
      } else {
        view.x -= e.deltaX
        view.y -= e.deltaY
      }
    }
    // Safari sends a trackpad pinch as gesture events, not ctrl+wheel, and zooms the page unless they are cancelled.
    const gestureAt = (e: Event) => {
      const { clientX, clientY } = e as MouseEvent
      return Number.isFinite(clientX) && Number.isFinite(clientY) ? local({ clientX, clientY }) : { x: el.clientWidth / 2, y: el.clientHeight / 2 }
    }
    const onGestureStart = (e: Event) => {
      e.preventDefault()
      gesture = { z: view.z }
    }
    const onGestureChange = (e: Event) => {
      e.preventDefault()
      if (!gesture) return
      const p = gestureAt(e)
      zoomAt(gesture.z * ((e as unknown as { scale: number }).scale || 1), p.x, p.y)
    }
    const onGestureEnd = (e: Event) => {
      e.preventDefault()
      gesture = null
      gestureEnded = performance.now()
    }
    // The press that Space, Z or the middle button gives the canvas, over a tile or the live one too (capture phase, before
    // either hears it). The pills and buttons (`data-ui`) keep their own presses, except to the middle button.
    const onDownCapture = (e: PointerEvent) => {
      const t = e.target as HTMLElement
      const middle = e.pointerType === 'mouse' && e.button === 1
      const primary = e.button === 0 && e.pointerType !== 'touch'
      const pan = middle || (primary && tool.space)
      const zoom = !pan && primary && tool.z
      if (!pan && !zoom) return
      if (!middle && t.closest('[data-ui]')) return
      e.preventDefault()
      e.stopPropagation()
      travel = 0
      swallow = !middle
      pts.set(e.pointerId, local(e))
      el.setPointerCapture?.(e.pointerId)
      if (pan) {
        dragging = true
        tool.panning = true
        tool.used = tool.used || tool.space
      } else zoomFrom = local(e)
    }
    // The browser's autoscroll circle starts on a middle mousedown, and its Back or paste on the mouseup after.
    const onMouseCapture = (e: MouseEvent) => e.button === 1 && e.preventDefault()
    const onClickCapture = (e: MouseEvent) => {
      if (!swallow) return
      swallow = false
      e.preventDefault()
      e.stopImmediatePropagation()
    }
    const endZoom = (e: PointerEvent, cancelled: boolean) => {
      const from = zoomFrom
      zoomFrom = null
      const box = marquee.value
      marquee.value = null
      if (!from || cancelled) return
      if (box) {
        // The box in the canvas's own coordinates, then the view that fits it exactly.
        flags.touched = true
        Object.assign(view, boxView({ x: (box.x - view.x) / view.z, y: (box.y - view.y) / view.z, w: box.w / view.z, h: box.h / view.z }, room(), 0, getMin()))
      } else zoomAt(view.z * (e.altKey ? 0.5 : 2), from.x, from.y)
    }
    const onDown = (e: PointerEvent) => {
      const t = e.target as HTMLElement
      travel = 0
      swallow = false
      if (t.closest('[data-live]') || t.closest('[data-ui]')) return
      if (t.closest('[data-tile]') && e.pointerType === 'mouse') return
      if (e.pointerType === 'mouse' && e.button !== 0) return
      pts.set(e.pointerId, local(e))
      if (pts.size === 2) {
        const [a, b] = [...pts.values()]
        pinch = { d: Math.hypot(a.x - b.x, a.y - b.y) || 1, z: view.z }
      }
    }
    const onMove = (e: PointerEvent) => {
      const prev = pts.get(e.pointerId)
      if (!prev) return
      const cur = local(e)
      pts.set(e.pointerId, cur)
      if (zoomFrom) {
        travel = Math.max(travel, Math.hypot(cur.x - zoomFrom.x, cur.y - zoomFrom.y))
        if (travel > CLICK) marquee.value = { x: Math.min(zoomFrom.x, cur.x), y: Math.min(zoomFrom.y, cur.y), w: Math.abs(cur.x - zoomFrom.x), h: Math.abs(cur.y - zoomFrom.y) }
        return
      }
      if (pts.size === 2 && pinch) {
        const [a, b] = [...pts.values()]
        zoomAt(pinch.z * (Math.hypot(a.x - b.x, a.y - b.y) / pinch.d), (a.x + b.x) / 2, (a.y + b.y) / 2)
        travel += 10
        return
      }
      travel += Math.abs(cur.x - prev.x) + Math.abs(cur.y - prev.y)
      if (!dragging && travel > CLICK) {
        dragging = true
        el.setPointerCapture?.(e.pointerId)
        el.style.cursor = 'grabbing'
      }
      if (dragging) {
        flags.touched = true
        view.x += cur.x - prev.x
        view.y += cur.y - prev.y
      }
    }
    const onUp = (e: PointerEvent) => {
      if (zoomFrom) endZoom(e, e.type === 'pointercancel')
      pts.delete(e.pointerId)
      if (pts.size < 2) pinch = null
      if (!pts.size) {
        dragging = false
        tool.panning = false
        el.style.cursor = ''
      }
    }
    el.addEventListener('pointerdown', onDownCapture, true)
    el.addEventListener('mousedown', onMouseCapture, true)
    el.addEventListener('auxclick', onMouseCapture, true)
    el.addEventListener('click', onClickCapture, true)
    el.addEventListener('gesturestart', onGestureStart)
    el.addEventListener('gesturechange', onGestureChange)
    el.addEventListener('gestureend', onGestureEnd)
    el.addEventListener('wheel', onWheel, { passive: false })
    el.addEventListener('pointerdown', onDown)
    el.addEventListener('pointermove', onMove)
    el.addEventListener('pointerup', onUp)
    el.addEventListener('pointercancel', onUp)
    return () => {
      el.removeEventListener('pointerdown', onDownCapture, true)
      el.removeEventListener('mousedown', onMouseCapture, true)
      el.removeEventListener('auxclick', onMouseCapture, true)
      el.removeEventListener('click', onClickCapture, true)
      el.removeEventListener('gesturestart', onGestureStart)
      el.removeEventListener('gesturechange', onGestureChange)
      el.removeEventListener('gestureend', onGestureEnd)
      el.removeEventListener('wheel', onWheel)
      el.removeEventListener('pointerdown', onDown)
      el.removeEventListener('pointermove', onMove)
      el.removeEventListener('pointerup', onUp)
      el.removeEventListener('pointercancel', onUp)
    }
  }

  return { view, zoomBy, zoomTo, zoomAt, fitBox, attach, flags, tool, marquee, cursor, moved: () => travel > CLICK }
}
