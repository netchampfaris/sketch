// Delete variant and Keep only this on the canvas: who may do each to a tile's option, and the one tile the confirm
// dialog (ConfirmVariantDialog.vue) is asking about. The tile menu's items and Delete on the keyboard only ask; the
// dialog's red button is the click that writes (actions.ts deleteVariant, keepOnly).
import { onBeforeUnmount, shallowRef } from 'vue'
import { useEventListener } from '@vueuse/core'
import { typing } from '../shared/dom'
import { canDelete, isOwner, type Deletable } from './actions'
import { canvas, type ShellTile } from './canvas'
import { isClosed, spotOfThread, threads } from './comments'
import { onFrame, page } from './frame'

// A set's option, while the set has another, and no tool is in hand.
function setOption(t: ShellTile) {
	const { kind, option } = t.spot.tile
	return kind === 'set' && !!option && t.setCount > 1 && !canvas.tool
}

// The owner's, on an option of a set of theirs (it names its file and set).
export const mayKeep = (t: ShellTile) => setOption(t) && isOwner() && !!t.setFile && !!t.setName

// The owner may delete any option: a slot of their own tag, as for Keep only this, or a variant a person added. An
// invited editor, only a variant they added.
export const mayDelete = (t: ShellTile) => setOption(t) && (t.author ? canDelete(t.spot.tile.option, t.author) : mayKeep(t))

// Open threads on one option, by the option's label.
export type Commented = { label: string; n: number }
type Asked = { tileId: string; option: string; set: string; file: string; label: string; setLabel: string; comments: Commented[] }
// `comments` holds the options with open threads that would be marked resolved, in canvas order: the option for a
// delete, every other option for a keep. `others` is how many options a keep removes.
// `branches` is how many options the canvas draws as the deleted one's branches: they stay, and move up a level.
export type Asking = (Asked & Deletable & { kind: 'delete'; branches: number }) | (Asked & { kind: 'keep'; others: number })
export const asking = shallowRef<Asking | null>(null)

const sameSet = (t: ShellTile) => (x: ShellTile) => x.spot.route === t.spot.route && x.spot.tile.kind === 'set' && x.spot.tile.groupKey === t.spot.tile.groupKey

// The option after this one among the set's tiles, else the one before: where the ring lands once it has gone.
function nextOf(t: ShellTile) {
	const same = canvas.tiles.filter(sameSet(t))
	const i = same.findIndex((x) => x.id === t.id)
	return (same[i + 1] ?? same[i - 1])?.spot.tile.option ?? ''
}

// The set's options that pass `which` and have open threads, in the order the canvas shows them: they count as
// resolved once the option has gone (comments.ts isGone). An option the canvas does not show comes last.
function openThreads(t: ShellTile, which: (option: string) => boolean): Commented[] {
	const { groupKey } = t.spot.tile
	const by = new Map<string, Commented>()
	for (const th of threads.value) {
		const s = spotOfThread(th)
		if (!s || isClosed(th) || s.tile.kind !== 'set' || s.tile.groupKey !== groupKey || !which(s.tile.option)) continue
		const at = by.get(s.tile.option) ?? { label: s.tile.optionLabel || s.tile.option, n: 0 }
		at.n++
		by.set(s.tile.option, at)
	}
	const order = canvas.tiles.filter(sameSet(t))
	const rank = (option: string) => {
		const i = order.findIndex((x) => x.spot.tile.option === option)
		return i < 0 ? order.length : i
	}
	return [...by.entries()]
		.sort(([a], [b]) => rank(a) - rank(b))
		.map(([option, c]) => ({ ...c, label: order.find((x) => x.spot.tile.option === option)?.label || c.label }))
}

// The tile `tileId` while the canvas shows it and nothing is being asked yet.
function askable(tileId: string) {
	const t = canvas.tiles.find((x) => x.id === tileId)
	return canvas.open && t && !asking.value ? t : null
}

function asked(t: ShellTile): Asked {
	const { option, optionLabel, group } = t.spot.tile
	return { tileId: t.id, option, set: t.setName, file: t.setFile, label: t.label || optionLabel || option, setLabel: t.setName || group, comments: [] }
}

// Ask about deleting the tile `tileId`. Nothing happens when the canvas no longer shows it or this person may not.
export function askDelete(tileId: string): boolean {
	const t = askable(tileId)
	if (!t || !mayDelete(t)) return false
	const option = t.spot.tile.option
	asking.value = { ...asked(t), kind: 'delete', inline: !t.author, next: nextOf(t), branches: t.branches, comments: openThreads(t, (o) => o === option) }
	return true
}

// Ask about keeping only the tile `tileId`'s option.
export function askKeep(tileId: string): boolean {
	const t = askable(tileId)
	if (!t || !mayKeep(t)) return false
	const option = t.spot.tile.option
	asking.value = { ...asked(t), kind: 'keep', others: t.setCount - 1, comments: openThreads(t, (o) => o !== option) }
	return true
}

// Something of the shell's or the page's is open over the canvas: a menu, a dialog, a popover, the comment box.
const layerOpen = () =>
	page.dialogOpen || page.pageLayerOpen || !!document.querySelector('[role="dialog"], [role="menu"], [role="listbox"], [data-dismissable-layer], [data-comment-popover]')
const ask = (tileId: string) => !layerOpen() && askDelete(tileId)

// Delete (or Backspace) on the live tile asks, heard in the frame while it has the focus (runtime/variants/Canvas.vue
// sends `tile:delete`) and in the shell while it has it. Never while the person types, holds a modifier, or has a menu,
// dialog or popover open. Called in a component's setup: its listeners go when the component does.
export function listenForDelete() {
	onBeforeUnmount(onFrame('tile:delete', ({ tileId }) => void ask(tileId)))
	useEventListener(document, 'keydown', (e: KeyboardEvent) => {
		if (e.key !== 'Delete' && e.key !== 'Backspace') return
		if (!canvas.open || !canvas.live || e.defaultPrevented || e.repeat || e.isComposing || typing(e.target)) return
		if (e.metaKey || e.ctrlKey || e.altKey || e.shiftKey) return
		if (ask(canvas.live)) e.preventDefault()
	})
}
