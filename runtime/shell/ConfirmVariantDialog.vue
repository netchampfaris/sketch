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
import { asking, askDelete, type Asking } from './deleting'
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
watch(asking, (a) => a && (shown.value = a))
const now = computed(() => asking.value ?? shown.value)

const plural = (n: number, one: string, many: string) => (n === 1 ? one : many)
const title = computed(() => (now.value ? `${now.value.kind === 'keep' ? 'Keep only' : 'Delete'} “${now.value.label}”?` : ''))
const message = computed(() => {
	const a = now.value
	if (!a) return ''
	const n = a.comments
	const count = `${n} ${plural(n, 'comment', 'comments')}`
	if (a.kind === 'keep') {
		const others = plural(a.others, 'the other option', `the other ${a.others} options`)
		return `This removes ${others} from ${a.setLabel}. You can undo right after.${n ? ` Their ${count} will be marked resolved.` : ''}`
	}
	return `This removes it from ${a.setLabel}. You can undo right after.${n ? ` Its ${count} will be marked resolved.` : ''}`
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
	<Dialog v-model:open="open" :title="title" :message="message" size="sm" :dismissible="!saving" :actions="actions" />
</template>
