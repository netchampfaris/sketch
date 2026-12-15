<script setup lang="ts">
// A review's findings on the page: each a dashed box around its whole area, drawn the way a dragged-box note is, with its
// number on the top-left corner. The frame measures the boxes live (review.ts); this only draws them. A box on its area
// is solid in tone; one around the nearest container, or on the control that shows the area, is faded, as a pin standing
// in for its element is. A box under the page's open dialog waits, hidden, until it closes. The box never catches the
// pointer, so the page under it still works; its number opens the finding.
import { computed, nextTick, watch } from 'vue'
import { useWindowSize } from '@vueuse/core'
import { noteNumber, notes, type Note } from './annotate'
import { isHere, isReview, reviewBoxes, reviewFocus } from './review'

const props = defineProps<{ route: string; selected?: string }>()
const emit = defineEmits<{ open: [note: Note, x: number, y: number] }>()

const { width: vw } = useWindowSize()
const CHIP = 20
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
		// The number sits on the corner, centred on it, kept on screen; findings whose corners meet step aside.
		let cx = Math.min(Math.max(r.x, EDGE + CHIP / 2), vw.value - EDGE - CHIP / 2)
		const cy = Math.max(r.y, EDGE + CHIP / 2)
		for (let i = 0; i < 15 && taken.some((t) => Math.abs(t.x - cx) < CHIP + 2 && Math.abs(t.y - cy) < CHIP + 2); i++) cx += CHIP + 2
		taken.push({ x: cx, y: cy })
		out.push({ n, x: r.x, y: r.y, w: r.w, h: r.h, exact: b.kind === 'exact', cx, cy })
	}
	return out
})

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
			class="pointer-events-none fixed z-[2147482994] rounded-5 border-dashed border-outline-violet-6 transition-[border-width,opacity] duration-100"
			:class="[reviewFocus.hover === s.n.id || selected === s.n.id ? 'border-2' : 'border-[1.5px]', s.exact || reviewFocus.hover === s.n.id ? 'opacity-100' : 'opacity-50']"
			:style="{ left: `${s.x}px`, top: `${s.y}px`, width: `${s.w}px`, height: `${s.h}px` }"
			aria-hidden="true"
		>
			<span class="absolute inset-0 rounded-5 bg-surface-violet-7" :class="reviewFocus.hover === s.n.id ? 'opacity-[0.12]' : 'opacity-[0.06]'" />
		</div>
		<button
			type="button"
			data-review-chip
			:aria-label="`Review ${noteNumber(s.n)}: ${s.n.note}`"
			class="pointer-events-auto fixed z-[2147482996] flex h-5 min-w-5 -translate-x-1/2 -translate-y-1/2 items-center justify-center gap-0.5 rounded-full px-1 text-xs font-semibold tabular-nums text-white shadow transition-transform duration-150 ease-out motion-reduce:transition-none"
			:class="[s.n.sent ? 'bg-surface-gray-6' : 'bg-surface-violet-7', selected === s.n.id ? 'scale-[1.15] motion-reduce:scale-100' : 'hover:scale-110 motion-reduce:hover:scale-100', !s.exact && 'opacity-70']"
			:style="{ left: `${s.cx}px`, top: `${s.cy}px` }"
			@mouseenter="reviewFocus.hover = s.n.id"
			@mouseleave="reviewFocus.hover = ''"
			@click="emit('open', s.n, s.cx, s.cy)"
		>
			<span class="lucide-sparkles size-2.5" aria-hidden="true" />{{ noteNumber(s.n) }}
		</button>
	</template>
</template>
