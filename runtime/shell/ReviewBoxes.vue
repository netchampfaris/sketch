<script setup lang="ts">
// A review's findings on the page: each a dashed box around its whole area, drawn the way a dragged-box note is, with a
// pin on its top-left corner: the person's own note pin (NotePins.vue), its tip on the corner. At rest the pin holds a
// sparkle, so a review reads apart from the person's notes; it shows its number while it is hovered, focused or open, or
// its row in the list is hovered. The frame measures the boxes live (review.ts); this only draws them. A box on its area
// is solid in tone; one around the nearest container, or on the control that shows the area, is faded, as a pin standing
// in for its element is. A box under the page's open dialog waits, hidden, until it closes. The box never catches the
// pointer, so the page under it still works; its pin opens the finding: on hover (`peek`), held open on a click.
import { computed, nextTick, watch } from 'vue'
import { useWindowSize } from '@vueuse/core'
import { noteNumber, notes, type Note } from './annotate'
import { isHere, isReview, reviewBoxes, reviewFocus } from './review'

const props = defineProps<{ route: string; selected?: string }>()
const emit = defineEmits<{ open: [note: Note, x: number, y: number]; peek: [note: Note, x: number, y: number]; unpeek: [] }>()

const { width: vw } = useWindowSize()
// The note pin: 24px, its 2px ring around it, and its tip 29px below its middle. Pins whose corners meet sit side by
// side, a 4px gap between them, so each stays reachable.
const PIN = 28
const STEP = PIN + 4
const TIP = 29
const EDGE = 4
type Shown = { n: Note; x: number; y: number; w: number; h: number; exact: boolean; cx: number; cy: number }
const shown = computed<Shown[]>(() => {
	const out: Shown[] = []
	const taken: { x: number; y: number }[] = []
	for (const n of notes.value) {
		if (!isReview(n) || n.tile || !isHere(n, props.route)) continue
		const b = reviewBoxes.get(n.id)
		if (!b?.rect || b.kind === 'none' || b.behind) continue
		const r = b.rect
		// The pin's tip is on the corner, the whole pin kept on screen; findings whose corners meet step aside.
		let cx = Math.min(Math.max(r.x, EDGE + PIN / 2), vw.value - EDGE - PIN / 2)
		const cy = Math.max(r.y, EDGE + TIP + 2)
		for (let i = 0; i < 15 && taken.some((t) => Math.abs(t.x - cx) < PIN && Math.abs(t.y - cy) < PIN); i++) cx += STEP
		taken.push({ x: cx, y: cy })
		out.push({ n, x: r.x, y: r.y, w: r.w, h: r.h, exact: b.kind === 'exact', cx, cy })
	}
	return out
})

// Its number shows while the pin or its row is hovered or focused, or its box is open.
const numbered = (n: Note) => reviewFocus.hover === n.id || props.selected === n.id
// The pointer (a mouse; touch has no hover) or the keyboard on a pin deepens its box and opens it after a moment.
function enter(s: Shown, e?: PointerEvent) {
	if (e && e.pointerType !== 'mouse') return
	reviewFocus.hover = s.n.id
	emit('peek', s.n, s.cx, s.cy)
}
function leave(e?: PointerEvent) {
	if (e && e.pointerType !== 'mouse') return
	reviewFocus.hover = ''
	emit('unpeek')
}

// A jump from the list pulses its box once, so the eye finds it.
const boxEls = new Map<string, HTMLElement>()
const keep = (id: string) => (el: unknown) => (el instanceof HTMLElement ? boxEls.set(id, el) : boxEls.delete(id))
watch(
	() => reviewFocus.pulse,
	async (id) => {
		if (!id) return
		await nextTick()
		const el = boxEls.get(id)
		if (el && !matchMedia('(prefers-reduced-motion: reduce)').matches)
			el.animate([{ transform: 'scale(1)' }, { transform: 'scale(1.03)', offset: 0.35 }, { transform: 'scale(1)' }], { duration: 450, easing: 'ease-out' })
	},
)
</script>

<template>
	<template v-for="s in shown" :key="s.n.id">
		<div
			:ref="keep(s.n.id)"
			:data-review-box="s.n.id"
			:data-review-kind="reviewBoxes.get(s.n.id)?.kind"
			class="pointer-events-none fixed z-[2147482994] rounded-5 border-dashed border-annotate transition-[border-width,opacity] duration-100"
			:class="[reviewFocus.hover === s.n.id || selected === s.n.id ? 'border-2' : 'border-[1.5px]', s.exact || reviewFocus.hover === s.n.id ? 'opacity-100' : 'opacity-50']"
			:style="{ left: `${s.x}px`, top: `${s.y}px`, width: `${s.w}px`, height: `${s.h}px` }"
			aria-hidden="true"
		>
			<span class="absolute inset-0 rounded-5 bg-annotate" :class="reviewFocus.hover === s.n.id ? 'opacity-[0.12]' : 'opacity-[0.06]'" />
		</div>
		<!-- The note pin, sparkle at rest, its number when looked at. The label always says both. -->
		<button
			type="button"
			data-review-chip
			:aria-label="`Review finding ${noteNumber(s.n)}: ${s.n.note}`"
			class="pointer-events-auto fixed flex size-6 -translate-x-1/2 -translate-y-[29px] items-center justify-center text-xs font-semibold tabular-nums text-white transition-transform duration-150 ease-out origin-[50%_29px] motion-reduce:transition-none"
			:class="[selected === s.n.id ? 'z-[2147482997] scale-[1.15] motion-reduce:scale-100' : 'z-[2147482996] hover:scale-110 motion-reduce:hover:scale-100', !s.exact && 'opacity-70']"
			:style="{ left: `${s.cx}px`, top: `${s.cy}px` }"
			@mousedown.prevent
			@pointerenter="enter(s, $event)"
			@pointerleave="leave($event)"
			@focus="enter(s)"
			@blur="leave()"
			@click.stop="emit('open', s.n, s.cx, s.cy)"
		>
			<span
				class="absolute inset-0 rotate-45 rounded-full rounded-br-none ring-2 ring-[color:var(--surface-base)] transition duration-150 ease-out"
				:class="[selected === s.n.id ? 'shadow-lg' : 'shadow', s.n.sent ? 'bg-surface-gray-6' : 'bg-annotate']"
				aria-hidden="true"
			/>
			<span v-if="numbered(s.n)" class="relative" aria-hidden="true">{{ noteNumber(s.n) }}</span>
			<span v-else class="lucide-sparkles relative size-3" aria-hidden="true" />
		</button>
	</template>
</template>
