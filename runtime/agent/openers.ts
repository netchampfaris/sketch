// Which control opened a floating layer that nothing on the page ties to one: a dialog a button opens by setting
// state, with no aria-controls or aria-expanded on it. The control pressed just before the layer appeared is taken
// as its opener while it is open (revealOf then walks on from it), and the shell is told when it closes whether focus
// went back to that control, which a dialog does for the control that opened it. Only then is it kept. Safari never
// focuses a button it clicks, so the press focuses it, as Chrome does: otherwise the dialog has nothing to hand back.
//
// No opener: a layer already open when the page loaded, one that appeared with no press just before it (a timer), one
// a link opened, or one whose control is gone. A press while a tool picks is a pick, which the page never sees.
import { LAYER, focusPressed, isOurs, setOpeners } from './dom'
import type { FromFrame } from '../shared/protocol'

type Post = <K extends keyof FromFrame>(type: K, data: FromFrame[K]) => void

// What may open a layer: a control, never a link (a link goes somewhere; what opens there opened by itself).
const CONTROL = 'button, summary, input[type="button"], input[type="submit"], [role="button"], [role="tab"], [role="menuitem"]'
// How long after a press a layer may still appear and be its: a click, Vue's next tick, an enter transition.
const SOON = 800
// How long after a layer goes focus may take to come back: a dialog hands it back when its focus scope unmounts.
const FOCUS_BACK = [0, 60, 200, 500]

export function watchOpeners(post: Post, quiet: () => boolean) {
	let last: { el: Element; at: number } | null = null
	// Every layer seen to appear while this page is up: its opener and the name the shell knows it by, or null.
	const layers = new Map<Element, { el: Element; id: string } | null>()
	let next = 0
	const LOAD = Math.random().toString(36).slice(2, 6)

	// The press's pointerdown and mousedown: by the click, they say whether the page prevented them.
	let downs: Event[] = []
	function pressed(e: Event) {
		if (e.type !== 'click') downs = e.type === 'pointerdown' ? [e] : [...downs, e]
		if (quiet() || e.type === 'mousedown') return
		const c = e.target instanceof Element ? e.target.closest(CONTROL) : null
		if (!c || isOurs(c)) return
		last = { el: c, at: performance.now() }
		// Before the page's own click handler opens anything, so the dialog it opens takes this control as its trigger.
		if (e.type === 'click') focusPressed(c, downs)
	}
	window.addEventListener('pointerdown', pressed, true)
	window.addEventListener('mousedown', pressed, true)
	window.addEventListener('click', pressed, true)

	function appeared(layer: Element) {
		if (layers.has(layer) || isOurs(layer)) return
		const p = last && performance.now() - last.at < SOON && last.el.isConnected && !layer.contains(last.el) ? last.el : null
		layers.set(layer, p && { el: p, id: `${LOAD}l${++next}` })
	}
	function closed(layer: Element, o: { el: Element; id: string } | null) {
		layers.delete(layer)
		if (!o) return
		let told = false
		const tell = (ok: boolean) => {
			if (told) return
			told = true
			post('opener', { layer: o.id, ok })
		}
		for (const [i, ms] of FOCUS_BACK.entries())
			setTimeout(() => {
				const f = document.activeElement
				if (f && o.el.isConnected && (f === o.el || o.el.contains(f))) tell(true)
				else if (i === FOCUS_BACK.length - 1) tell(false)
			}, ms)
	}

	new MutationObserver((list) => {
		for (const m of list)
			for (const n of m.addedNodes) {
				if (!(n instanceof Element)) continue
				if (n.matches(LAYER)) appeared(n)
				for (const l of n.querySelectorAll(LAYER)) appeared(l)
			}
		for (const [layer, o] of layers) if (!layer.isConnected) closed(layer, o)
	}).observe(document.body, { childList: true, subtree: true })

	setOpeners((layer) => {
		const o = layers.get(layer)
		return o && o.el.isConnected ? { el: o.el, layer: o.id } : null
	})
}
