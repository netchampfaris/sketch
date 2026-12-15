<script setup lang="ts">
// The note box that opens beside a clicked element (new) or a pin (edit).
import { computed, nextTick, onMounted, ref } from 'vue'
import { Button, Textarea } from 'frappe-ui'
import ComposerInput from './ComposerInput.vue'

const props = defineProps<{
	x: number
	y: number
	modelValue: string
	component?: string
	extra: number
	editing: boolean
	// The toolbar's box: the popover keeps clear of it when they would overlap sideways.
	avoid: { left: number; right: number; top: number; bottom: number } | null
	// A review's finding: it reads, and the person keeps it (closes) or deletes it. Nothing to type.
	review?: { title: string; fix: string }
	// Opened by hovering its pin: it takes no focus, so typing elsewhere goes on. A click on the pin holds it and focuses it.
	peek?: boolean
	// A review's box: the popover sits beside it (right, else left, below, above: the first side with room), never over it.
	beside?: { x: number; y: number; w: number; h: number } | null
}>()
const emit = defineEmits<{ 'update:modelValue': [text: string]; save: []; cancel: []; delete: [] }>()

const root = ref<HTMLElement | null>(null)
const height = ref(220)
// The comment box's shell: the same width, edge and corners, so switching modes never swaps one for another.
const W = 300
const GAP = 12
const EDGE = 12

// Beside a review's box: the first side with room for the whole popover, clear of the toolbar. Along that side it lines
// up with the box's top (or left) edge, kept on screen. With no side free it takes the roomiest one.
function besideBox(b: { x: number; y: number; w: number; h: number }, vw: number, vh: number) {
	const w = Math.min(W, vw - 2 * EDGE)
	const h = height.value
	const clampX = (v: number) => Math.max(EDGE, Math.min(v, vw - w - EDGE))
	const clampY = (v: number) => Math.max(EDGE, Math.min(v, vh - h - EDGE))
	const sides = [
		{ room: vw - EDGE - (b.x + b.w + GAP), need: w, left: b.x + b.w + GAP, top: clampY(b.y) },
		{ room: b.x - GAP - EDGE, need: w, left: b.x - GAP - w, top: clampY(b.y) },
		{ room: vh - EDGE - (b.y + b.h + GAP), need: h, left: clampX(b.x), top: b.y + b.h + GAP },
		{ room: b.y - GAP - EDGE, need: h, left: clampX(b.x), top: b.y - GAP - h },
	]
	const a = props.avoid
	const clear = (s: (typeof sides)[number]) => !a || s.left >= a.right || s.left + w <= a.left || s.top >= a.bottom || s.top + h <= a.top
	const fit = sides.find((s) => s.room >= s.need && clear(s)) ?? sides.find((s) => s.room >= s.need)
	const s = fit ?? sides.reduce((m, x) => (x.room / x.need > m.room / m.need ? x : m))
	return { left: clampX(s.left), top: clampY(s.top) }
}

// Right and below the point; flips above or left when it would run off the viewport.
const pos = computed(() => {
	const vw = window.innerWidth
	const vh = window.innerHeight
	if (props.beside) {
		const { left, top } = besideBox(props.beside, vw, vh)
		return { left: `${left}px`, top: `${top}px`, transformOrigin: `${props.x - left}px ${props.y - top}px` }
	}
	let left = props.x + GAP
	if (left + W > vw - EDGE) left = props.x - GAP - W
	left = Math.max(EDGE, Math.min(left, vw - W - EDGE))
	let lo = EDGE
	let hi = vh - EDGE - height.value
	const a = props.avoid
	if (a && left < a.right && left + W > a.left) {
		if (a.top > vh / 2) hi = a.top - EDGE - height.value
		else lo = a.bottom + EDGE
	}
	let top = props.y + GAP
	if (top > hi) top = props.y - GAP - height.value
	top = Math.max(lo, Math.min(top, Math.max(lo, hi)))
	// It grows out of the point it was opened from.
	return { left: `${left}px`, top: `${top}px`, transformOrigin: `${props.x - left}px ${props.y - top}px` }
})

onMounted(async () => {
	await nextTick()
	if (root.value) height.value = root.value.offsetHeight
	if (props.peek) return
	const ta = root.value?.querySelector('textarea')
	ta?.focus()
	ta?.setSelectionRange(ta.value.length, ta.value.length)
})

const canSave = computed(() => !!props.modelValue.trim())
// A new note sends from its words box (Enter); an edit keeps ⌘↵, since a bare Enter there would surprise.
function onKey(e: KeyboardEvent) {
	if (props.editing && e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
		e.preventDefault()
		if (canSave.value) emit('save')
	}
}
</script>

<template>
	<div
		ref="root"
		data-note-popover
		role="dialog"
		:aria-label="review ? 'Review note' : 'Note'"
		class="pointer-events-auto fixed z-[2147482995] w-[min(18.75rem,calc(100vw-1.5rem))] rounded-[16px] bg-surface-elevation-2 p-3 shadow-lg ring-1 ring-outline-gray-2"
		:style="pos"
		@keydown="onKey"
	>
		<div class="flex h-6 items-center gap-0.5">
			<p class="flex min-w-0 flex-1 items-baseline gap-2 text-p-sm font-normal text-ink-gray-6">
				<span v-if="review" class="shrink-0 text-ink-gray-5">Review</span>
				<span class="min-w-0 truncate">{{ component }}</span>
				<span v-if="extra" class="shrink-0 tabular-nums text-ink-gray-5">+{{ extra }} more</span>
			</p>
			<!-- Escape cancels; on touch, a way out. -->
			<Button v-if="!editing" class="-mr-[5px] hidden shrink-0 [@media(hover:none)]:inline-flex" size="xs" variant="ghost" icon="lucide-x" aria-label="Cancel" @click="emit('cancel')" />
		</div>
		<template v-if="review">
			<p class="mt-2 text-p-base text-ink-gray-8">{{ review.title }}</p>
			<p class="mt-1 text-p-base text-ink-gray-6">Fix: {{ review.fix }}</p>
			<div class="mt-3 flex items-center gap-2">
				<Button variant="ghost" theme="red" icon="lucide-trash-2" aria-label="Delete note" @click="emit('delete')" />
				<Button class="ml-auto" variant="ghost" label="Close" @click="emit('cancel')" />
			</div>
		</template>
		<ComposerInput
			v-else-if="!editing"
			:model-value="modelValue"
			placeholder="What should change?"
			send-label="Add note"
			:can-send="canSave"
			class="mt-2"
			@update:model-value="emit('update:modelValue', $event)"
			@send="emit('save')"
		/>
		<template v-else>
			<Textarea :model-value="modelValue" :rows="3" placeholder="What should change?" class="mt-2 w-full resize-none text-base" @update:model-value="emit('update:modelValue', $event)" />
			<div class="mt-3 flex items-center gap-2">
				<Button variant="ghost" theme="red" icon="lucide-trash-2" aria-label="Delete note" @click="emit('delete')" />
				<span class="ml-auto flex items-center gap-2">
					<Button variant="ghost" label="Cancel" @click="emit('cancel')" />
					<Button variant="solid" theme="gray" label="Save" :disabled="!canSave" @click="emit('save')" />
				</span>
			</div>
		</template>
	</div>
</template>
