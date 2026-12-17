<script setup lang="ts">
// The canvas's zoom menu, drawn by the shell so it opens over the panel and the pins, as it did in the frame. The frame's
// % (runtime/variants/Canvas.vue) only says where it is (`zoom:menu`); the menu opens there with the items it had, and a
// pick goes back as `canvas:zoom`. A pick only zooms the frame's own canvas, which the frame could do itself, so unlike
// the tile menu no item waits for a press of its own.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useWindowSize } from '@vueuse/core'
import { Dropdown, KeyboardShortcut } from 'frappe-ui'
import type { Rect, ZoomTo } from '../shared/protocol'
import { onFrame, onGone, post } from './frame'
import { canvas } from './canvas'
import { menuBind } from '../shared/menus'
import FrameAnchor from './FrameAnchor.vue'
import { useCanvasKeys } from './canvasKeys'

useCanvasKeys()
// Under 640px there is no keyboard to hint at: no chips, as on the toolbar's tabs.
const { width } = useWindowSize()
const phone = computed(() => width.value < 640)
const at = ref<Rect | null>(null)
// The menu opens in the shell's own layer, under the toolbar and over the pins and the panel, as it did in the frame.
const host = ref<HTMLElement | null>(null)
const bind = computed(() => menuBind('zoom'))
const open = computed({
	get: () => !!at.value && bind.value.open,
	set: (o: boolean) => {
		bind.value['onUpdate:open'](o)
		if (!o) at.value = null
	},
})
onBeforeUnmount(
	onFrame('zoom:menu', (d) => {
		if (!canvas.open) return
		// Opened by a pointer, the menu takes the focus itself and lights no item, as it did in the frame: the shell's
		// menus read the last input they heard, and a press in the frame is not heard here.
		if (!d.keyboard) window.dispatchEvent(new PointerEvent('pointermove'))
		at.value = d.rect
		bind.value['onUpdate:open'](true)
	}),
)
onBeforeUnmount(onGone(() => (open.value = false)))
// The frame's % holds its pressed look while the menu is open, as a menu's trigger does.
watch(open, (o) => post('display', { zoomMenu: o }))
watch(() => canvas.open, (o) => !o && (open.value = false))

const zoom = (to: ZoomTo) => () => post('canvas:zoom', { to })
// Zoom to selection needs the live (ringed) tile. A combo is what the row's shortcut shows, aligned right.
const items = computed(() => [
	{
		group: 'Zoom',
		hideLabel: true,
		options: [
			{ label: 'Zoom in', combo: 'Mod+=', onClick: zoom('in') },
			{ label: 'Zoom out', combo: 'Mod+-', onClick: zoom('out') },
			{ label: 'Zoom to fit', combo: 'Shift+1', onClick: zoom('fit') },
			{ label: 'Zoom to selection', combo: 'Shift+2', disabled: !canvas.live, onClick: zoom('selection') },
		],
	},
	{
		group: 'Size',
		hideLabel: true,
		options: [
			{ label: '50%', onClick: zoom('0.5') },
			{ label: '100%', combo: 'Shift+0', onClick: zoom('1') },
			{ label: '200%', onClick: zoom('2') },
		],
	},
])
</script>

<template>
	<div ref="host" class="pointer-events-auto fixed left-0 top-0 z-[100] size-0" />
	<Dropdown v-model:open="open" :portal-to="host" :options="items" :align="phone ? 'end' : undefined">
		<template #trigger>
			<!-- Where the frame's % is: the menu hangs from it. -->
			<FrameAnchor :rect="at" />
		</template>
		<template #item-suffix="{ item }">
			<KeyboardShortcut v-if="item.combo && !phone" class="ml-auto pl-6" :class="item.disabled && 'opacity-50'" :combo="item.combo" />
		</template>
	</Dropdown>
</template>
