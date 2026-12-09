<script setup lang="ts">
// Asked before options of a set go (deleting.ts):
// - "Delete “Compact”?" from the tile menu's Delete variant, or Delete (or Backspace) on the live tile. An option the
//   canvas draws with branches says where they go, on a line of its own.
// - "Keep only “Compact”?" from the tile menu's Keep only this. No key asks it.
// Cancel has the focus; Escape and a click outside cancel, except while it saves. The red button saves, and the toast
// offers Undo (actions.ts). The Delete key's listeners live with the asking (deleting.ts listenForDelete).
import { computed, ref, watch } from 'vue'
import { Dialog, toast } from 'frappe-ui'
import { DialogDescription } from 'reka-ui'
import { deleteFailure, deleteVariant, keepFailure, keepOnly } from './actions'
import { asking, listenForDelete, type Asking, type Commented } from './deleting'

const saving = ref(false)
const open = computed({
	get: () => !!asking.value,
	set: (o: boolean) => {
		if (!o && !saving.value) asking.value = null
	},
})
// The words the dialog was opened with, so they hold still while it closes.
const shown = ref(asking.value)
watch(asking, (a) => {
	if (!a) return
	shown.value = a
	cut.value = false
})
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
const branchLine = computed(() => {
	const n = now.value?.kind === 'delete' ? now.value.branches : 0
	if (!n) return ''
	return n === 1 ? 'Its branch stays and moves up a level.' : `Its ${n} branches stay and move up a level.`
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

listenForDelete()
</script>

<template>
	<Dialog v-model:open="open" :title="title" :message="message" size="sm" :dismissible="!saving" :actions="actions">
		<template #title>
			<!-- Contained inline size: a long name must not widen the header, so it truncates instead. No whitespace
			     between the parts, so a short title reads exactly as one string. -->
			<h3 class="flex pr-3 text-2xl-semibold leading-6 text-ink-gray-8" style="contain: inline-size"><span class="shrink-0 whitespace-pre">{{ lead }}</span><span data-title-name class="min-w-0 truncate" :title="cut ? now?.label : undefined" @pointerenter="measure">{{ now?.label }}</span><span class="shrink-0">”?</span></h3>
		</template>
		<!-- Filling the slot drops the Dialog's own DialogDescription, so both lines keep it here: a screen reader reads them. -->
		<template v-if="branchLine" #default>
			<DialogDescription as-child>
				<div class="flex flex-col gap-2">
					<p class="text-p-base text-ink-gray-7">{{ message }}</p>
					<p data-branch-line class="text-p-base text-ink-gray-7">{{ branchLine }}</p>
				</div>
			</DialogDescription>
		</template>
	</Dialog>
</template>
