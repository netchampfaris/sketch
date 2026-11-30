<script setup lang="ts">
// "Delete “Compact”?": asked before an option of a set goes, from the tile menu's Delete variant or Delete (or
// Backspace) on the live tile. Cancel has the focus; Escape and a click outside cancel. Delete saves, and the toast
// offers Undo (actions.ts).
//
// The key is heard in the frame while it has the focus (runtime/variants/Canvas.vue sends `tile:delete`) and here
// while the shell has it. Never while the person types, holds a modifier, or has a menu, dialog or popover open.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useEventListener } from '@vueuse/core'
import { Dialog, toast } from 'frappe-ui'
import { typing } from '../shared/dom'
import { deleteFailure, deleteVariant } from './actions'
import { canvas } from './canvas'
import { asking, askDelete } from './deleting'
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
const title = computed(() => `Delete “${(asking.value ?? shown.value)?.label ?? ''}”?`)
const message = computed(() => {
	const a = asking.value ?? shown.value
	if (!a) return ''
	const n = a.comments
	const comments = n ? ` Its ${n} ${n === 1 ? 'comment' : 'comments'} will be marked resolved.` : ''
	return `This removes it from ${a.setLabel}. You can undo right after.${comments}`
})

async function remove() {
	const a = asking.value
	if (!a || saving.value) return
	saving.value = true
	try {
		await deleteVariant(a, a.tileId)
	} catch (e) {
		toast.error(deleteFailure(e as Error))
	} finally {
		saving.value = false
		asking.value = null
	}
}
// Fixed, so the Dialog keeps the Delete button's loading state while it saves (it remakes its buttons when these change).
const actions = [
	{ label: 'Cancel', autofocus: true, onClick: ({ close }: { close: () => void }) => close() },
	{ label: 'Delete', variant: 'solid', theme: 'red', onClick: remove },
]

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
