// The canvas's zoom keys, for when the shell page has the focus rather than the canvas's frame (a click on the panel or the
// toolbar leaves it there). The frame hears its own keys (runtime/variants/Canvas.vue); this forwards the same ones, so the
// canvas answers whichever document has the focus. Only while the canvas is open.
import { useEventListener } from '@vueuse/core'
import { typing } from '../shared/dom'
import { canvas } from './canvas'
import { post } from './frame'
import { zoomOfKey } from '../shared/zoom'

// A menu or dialog of the shell's own is open: its keys are its own.
const layerOpen = () => !!document.querySelector('[role="menu"][data-state="open"], [role="dialog"]:not([data-sketch-ui])')
// A focused control takes Space itself.
const takesSpace = (t: EventTarget | null) => t instanceof Element && !!t.closest('button, a[href], summary, [role="button"], [role="menuitem"], [role="option"], [role="tab"], [role="checkbox"], [role="switch"]')

export function useCanvasKeys() {
	const held = { space: false, z: false, alt: false }
	const send = (next: Partial<typeof held>) => {
		const was = JSON.stringify(held)
		Object.assign(held, next)
		if (JSON.stringify(held) !== was) post('canvas:held', { ...held })
	}
	const free = (e: KeyboardEvent) => canvas.open && !e.isComposing && !e.metaKey && !e.ctrlKey && !typing(e.target) && !layerOpen()

	useEventListener(
		document,
		'keydown',
		(e: KeyboardEvent) => {
			if (!canvas.open || e.isComposing) return
			// ⌘ or Ctrl with = or − never zooms the page over the canvas, even in a field.
			const to = zoomOfKey(e)
			if ((e.metaKey || e.ctrlKey) && to) {
				e.preventDefault()
				return post('canvas:zoom', { to })
			}
			send({ alt: e.altKey })
			if (!free(e)) return
			if (e.code === 'Space' && !takesSpace(e.target)) {
				e.preventDefault()
				send({ space: true })
			} else if (e.code === 'KeyZ' && !e.shiftKey) send({ z: true })
			else if (to && !e.defaultPrevented && !(to === 'selection' && !canvas.live)) post('canvas:zoom', { to })
		},
		{ capture: true },
	)
	useEventListener(document, 'keyup', (e: KeyboardEvent) => {
		send({ alt: e.altKey, ...(e.code === 'Space' ? { space: false } : {}), ...(e.code === 'KeyZ' ? { z: false } : {}) })
	})
	useEventListener(window, 'blur', () => send({ space: false, z: false, alt: false }))
	// Safari zooms the page on a trackpad pinch over the shell's own chrome (the panel, the toolbar) unless it is cancelled.
	for (const type of ['gesturestart', 'gesturechange'])
		useEventListener(document, type, (e: Event) => canvas.open && e.preventDefault(), { passive: false })
}
