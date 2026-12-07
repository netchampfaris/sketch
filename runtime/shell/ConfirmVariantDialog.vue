<script setup lang="ts">
// Asked before options of a set go (deleting.ts):
// - "Delete “Compact”?" from the tile menu's Delete variant, or Delete (or Backspace) on the live tile.
// - "Keep only “Compact”?" from the tile menu's Keep only this. No key asks it.
// Cancel has the focus; Escape and a click outside cancel, except while it saves. The red button saves, and the toast
// offers Undo (actions.ts).
//
// The Delete key is heard in the frame while it has the focus (runtime/variants/Canvas.vue sends `tile:delete`) and
// here while the shell has it. Never while the person types, holds a modifier, or has a menu, dialog or popover open.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useEventListener } from '@vueuse/core'
import { Dialog, toast } from 'frappe-ui'
import { typing } from '../shared/dom'
import { deleteFailure, deleteVariant, keepFailure, keepOnly } from './actions'
import { canvas } from './canvas'
import { asking, askDelete, type Asking, type Commented } from './deleting'
import { onFrame, page } from './frame'

const saving = ref(false)
const open = computed({
	get: () => !!asking.value,
	set: (o: boolean) => {
		if (!o && !saving.value) asking.value = null
	},
})
// The words the dialog was opened with, so they hold still while it closes.
const shown = ref(asking.value)
watch(asking, (a) => a && ((shown.value = a), (cut.value = false)))
const now = computed(() => asking.value ?? shown.value)

const plural = (n: number, one: string, many: string) => (n === 1 ? one : many)
const lead = computed(() => `${now.value?.kind === 'keep' ? 'Keep only' : 'Delete'} “`)
const title = computed(() => (now.value ? `${lead.value}${now.value.label}”?` : ''))
// The title is one line: only the option's name truncates, so the verb and the closing ”? stay in sight. The full
// name stays in the title's text, so the dialog's accessible name is never cut; a truncated name also shows it as a
// tooltip, checked when the pointer comes to it.
const cut = ref(false)
const measure = (e: PointerEvent) => {
	const el = e.currentTarget as HTMLElement
	cut.value = el.scrollWidth > el.clientWidth
}
// "1 comment on Bars", "3 comments on Bars and Totals", "5 comments on the removed options": where they are, so the
// person knows what they lose.
function resolving(on: Commented[]) {
	const n = on.reduce((sum, c) => sum + c.n, 0)
	if (!n) return ''
	const where = on.length === 1 ? on[0].label : on.length === 2 ? `${on[0].label} and ${on[1].label}` : 'the removed options'
	return ` ${n} ${plural(n, 'comment', 'comments')} on ${where} will be marked resolved.`
}
const message = computed(() => {
	const a = now.value
	if (!a) return ''
	if (a.kind === 'keep') {
		const others = plural(a.others, 'the other option', `the other ${a.others} options`)
		return `This removes ${others} from ${a.setLabel}. You can undo right after.${resolving(a.comments)}`
	}
	return `This removes it from ${a.setLabel}. You can undo right after.${resolving(a.comments)}`
})

const run = (a: Asking) => (a.kind === 'keep' ? keepOnly({ name: a.set, file: a.file }, a.option, a.tileId) : deleteVariant(a, a.tileId))
const failure = (a: Asking, e: Error) => (a.kind === 'keep' ? keepFailure(e) : deleteFailure(e))

async function confirm() {
	const a = asking.value
	if (!a || saving.value) return
	saving.value = true
	try {
		await run(a)
	} catch (e) {
		toast.error(failure(a, e as Error))
	} finally {
		saving.value = false
		asking.value = null
	}
}
// Fixed per kind, so the Dialog keeps the red button's loading state while it saves (it remakes its buttons when these change).
const cancel = { label: 'Cancel', autofocus: true, onClick: ({ close }: { close: () => void }) => close() }
const DELETE = [cancel, { label: 'Delete', variant: 'solid', theme: 'red', onClick: confirm }]
const KEEP = [cancel, { label: 'Keep only this', variant: 'solid', theme: 'red', onClick: confirm }]
const actions = computed(() => (now.value?.kind === 'keep' ? KEEP : DELETE))

// Something of the shell's or the page's is open over the canvas: a menu, a dialog, a popover, the comment box.
const layerOpen = () =>
	page.dialogOpen || page.pageLayerOpen || !!document.querySelector('[role="dialog"], [role="menu"], [role="listbox"], [data-dismissable-layer], [data-comment-popover]')
const ask = (tileId: string) => !layerOpen() && askDelete(tileId)

onBeforeUnmount(onFrame('tile:delete', ({ tileId }) => void ask(tileId)))
useEventListener(document, 'keydown', (e: KeyboardEvent) => {
	if (e.key !== 'Delete' && e.key !== 'Backspace') return
	if (!canvas.open || !canvas.live || e.defaultPrevented || e.repeat || e.isComposing || typing(e.target)) return
	if (e.metaKey || e.ctrlKey || e.altKey || e.shiftKey) return
	if (ask(canvas.live)) e.preventDefault()
})
</script>

<template>
	<Dialog v-model:open="open" :title="title" :message="message" size="sm" :dismissible="!saving" :actions="actions">
		<template #title>
			<!-- Contained inline size: a long name must not widen the header, so it truncates instead. No whitespace
			     between the parts, so a short title reads exactly as one string. -->
			<h3 class="flex pr-3 text-2xl-semibold leading-6 text-ink-gray-8" style="contain: inline-size"><span class="shrink-0 whitespace-pre">{{ lead }}</span><span data-title-name class="min-w-0 truncate" :title="cut ? now?.label : undefined" @pointerenter="measure">{{ now?.label }}</span><span class="shrink-0">”?</span></h3>
		</template>
	</Dialog>
</template>
