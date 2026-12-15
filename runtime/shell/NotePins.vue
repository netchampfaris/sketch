<script setup lang="ts">
// Numbered markers on the page, drawn by the shell over the frame from the rects it reports. Each
// follows its element: the frame re-measures it on every scroll, resize, route change and (throttled) DOM change.
// A pin whose element has gone (its popover, section, tab or dialog closed) waits on the deepest control on the way
// to it that is still on the page (frame.ts nearOf), and follows that: alone, as its own faded pin; with others behind
// the same control, as one indigo "N notes" marker, which opens the way so each pin lands on its own element. A pin
// with no way to its element is gone: no pin, and the notes list says so. A review's finding has no pin: it names an
// area, drawn as a box (ReviewBoxes.vue), but keeps its number here. While a dialog is open, a pin or marker
// whose element sits behind it waits, hidden, until it closes. Sent notes turn gray.
import { computed, onBeforeUnmount, reactive } from 'vue'
import { useWindowSize } from '@vueuse/core'
import { notes, type Note } from './annotate'
import { behind, nearRects, rects, targetOf, track, type Target } from './frame'
import { clearHover, pinHover } from './pinHover'
import { isReview } from './review'

const props = defineProps<{ route: string; selected?: string; refs: Map<string, string[]> }>()
// `found`: the pin is on its own element, so the box opens there; else the toolbar finds the element first. `way`: a
// marker of several notes was clicked; the toolbar opens the way to them (the first one's).
// `peek`: the pointer rests on the pin, or the keyboard lands on it; the toolbar opens its box after a moment, and
// `unpeek` lets it close again.
const emit = defineEmits<{ open: [note: Note, x: number, y: number, found: boolean]; way: [note: Note]; peek: [note: Note, x: number, y: number]; unpeek: [] }>()

// Notes on canvas tiles have their pins on the canvas.
const visible = computed(() => notes.value.filter((n) => n.route === props.route && !n.tile))
const idOf = (n: Note) => `note:${n.id}`
const pinned = computed(() => visible.value.filter((n) => !isReview(n)))
onBeforeUnmount(track(() => Object.fromEntries(pinned.value.map((n): [string, Target] => [idOf(n), targetOf(n, props.refs.get(n.id)?.[0])]))))
onBeforeUnmount(clearHover)

// Numbered by position among this page's notes, never stored: deleting one renumbers the rest.
const numberOf = (n: Note) => visible.value.findIndex((x) => x.id === n.id) + 1
type Pos = { x: number; y: number; found: boolean }
type Pile = { x: number; y: number; bottom: number; notes: Note[] }
// A pin appears once the frame has answered for it, so it pops in instead of flashing at 0,0. Notes waiting on the same
// control (the frame reports the same box for it) share one marker on its top-right corner, as a badge, so the
// control's own label stays readable: a lone pin points at the corner, a pile's pill overlaps only the corner.
const { width: vw } = useWindowSize()
const EDGE = 4
const placed = computed(() => {
	const pos: Record<string, Pos> = {}
	const piles = new Map<string, Pile>()
	for (const n of pinned.value) {
		if (behind.has(idOf(n))) continue
		const r = rects[idOf(n)]
		if (r) {
			pos[n.id] = { x: r.x + n.offset.x * r.w, y: r.y + n.offset.y * r.h, found: true }
			continue
		}
		const s = nearRects[idOf(n)]
		if (!s) continue
		const key = `${s.x},${s.y},${s.w},${s.h}`
		const pile = piles.get(key) ?? { x: s.x + s.w, y: s.y, bottom: s.y + s.h, notes: [] }
		piles.set(key, pile)
		pile.notes.push(n)
	}
	for (const p of piles.values())
		if (p.notes.length === 1)
			// Kept inside the window's right edge; up and down it follows the control as the page scrolls.
			pos[p.notes[0].id] = { x: Math.min(p.x, vw.value - 12 - EDGE), y: p.y, found: false }
	return { pos, piles: [...piles.values()].filter((p) => p.notes.length > 1) }
})
const pos = computed(() => placed.value.pos)
const shown = computed(() => visible.value.filter((n) => pos.value[n.id]))
// A pill's box: its bottom-left 8px inside the control's corner. Where that would run off the right of the window, it
// moves left to stay on screen, over the control's label: then it overlaps the control's top edge only by a sliver of
// its padding (its bottom edge when there is no room above), so it never hides the label.
const OVERLAP = 8
const EDGE_OVERLAP = 3
const PILL_H = 24
const widths = reactive<Record<string, number>>({})
const pileKey = (p: Pile) => `pile:${p.notes[0].id}`
const measure = (key: string) => (el: unknown) => {
	const w = el instanceof HTMLElement ? el.offsetWidth : 0
	if (w && widths[key] !== w) widths[key] = w
}
const pillStyle = (p: Pile) => {
	const w = widths[pileKey(p)] ?? 80
	const left = p.x - OVERLAP
	const room = vw.value - w - EDGE
	if (left <= room) return { left: `${left}px`, top: `${p.y + OVERLAP}px` }
	const bottom = p.y + EDGE_OVERLAP >= PILL_H + EDGE ? p.y + EDGE_OVERLAP : p.bottom - EDGE_OVERLAP + PILL_H
	return { left: `${Math.max(EDGE, room)}px`, top: `${bottom}px` }
}

// A mouse only: touch has no hover, a tap opens the box as a click.
function enter(n: Note, e?: PointerEvent) {
	if (e && e.pointerType !== 'mouse') return
	// A dragged-box note redraws its box instead of outlining the container.
	pinHover.value = rects[idOf(n)] ? { id: idOf(n), box: n.box } : null
	const p = pos.value[n.id]
	if (p) emit('peek', n, p.x, p.y)
}
function leave(e?: PointerEvent) {
	if (e && e.pointerType !== 'mouse') return
	clearHover()
	emit('unpeek')
}
function click(n: Note, e: MouseEvent) {
	const p = pos.value[n.id]
	emit('open', n, p?.x ?? e.clientX, p?.y ?? e.clientY, !!p?.found)
}
</script>

<template>
	<TransitionGroup
		enter-from-class="opacity-0 scale-[0.6] motion-reduce:scale-100"
		enter-active-class="transition duration-[160ms] ease-[cubic-bezier(0.34,1.56,0.64,1)] motion-reduce:transition-opacity"
	>
		<button
			v-for="n in shown"
			:key="n.id"
			data-annotate-pin
			type="button"
			:aria-label="`Note ${numberOf(n)}: ${n.note}`"
			class="pointer-events-auto fixed flex size-6 -translate-x-1/2 -translate-y-[29px] items-center justify-center text-xs font-semibold tabular-nums text-white transition-transform duration-150 ease-out origin-[50%_29px] motion-reduce:transition-none"
			:class="[selected === n.id ? 'z-[2147482997] scale-[1.15] motion-reduce:scale-100' : 'z-[2147482995] hover:scale-110 motion-reduce:hover:scale-100', pos[n.id]?.found === false && 'opacity-50']"
			:style="{ left: `${pos[n.id].x}px`, top: `${pos[n.id].y}px` }"
			@mousedown.prevent
			@pointerenter="enter(n, $event)"
			@pointerleave="leave($event)"
			@focus="enter(n)"
			@blur="leave()"
			@click.stop="click(n, $event)"
		>
			<!-- A map pin: a square rounded on three corners, turned so the sharp one points at the spot. The pin being
			     edited is the same pin lifted: scaled from its tip, with a deeper shadow. -->
			<span
				class="absolute inset-0 rotate-45 rounded-full rounded-br-none ring-2 ring-[color:var(--surface-base)] transition duration-150 ease-out"
				:class="[selected === n.id ? 'shadow-lg' : 'shadow', n.sent ? 'bg-surface-gray-6' : 'bg-annotate']"
				aria-hidden="true"
			/>
			<span class="relative">{{ numberOf(n) }}</span>
		</button>
		<!-- Several notes behind one closed control: one marker, its count in words, the same indigo as their pins, gray
		     once every one of them is sent. -->
		<button
			v-for="p in placed.piles"
			:key="pileKey(p)"
			:ref="measure(pileKey(p))"
			data-annotate-pin
			data-annotate-pile
			type="button"
			:class="p.notes.every((n) => n.sent) ? 'bg-surface-gray-6' : 'bg-annotate'"
			class="pointer-events-auto fixed z-[2147482995] flex h-6 -translate-y-full items-center whitespace-nowrap rounded-full px-2 text-xs font-semibold tabular-nums text-white shadow ring-2 ring-[color:var(--surface-base)] transition-transform duration-150 ease-out origin-bottom-left hover:scale-105 motion-reduce:transition-none motion-reduce:hover:scale-100"
			:style="pillStyle(p)"
			@mousedown.prevent
			@click.stop="emit('way', p.notes[0])"
		>
			{{ p.notes.length }} notes
		</button>
	</TransitionGroup>
</template>
