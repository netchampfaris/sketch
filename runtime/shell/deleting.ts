// Delete variant on the canvas: who may delete a tile's option, and the one tile the confirm dialog
// (DeleteVariantDialog.vue) is asking about. The tile menu's item and Delete on the keyboard both only ask; the
// dialog's Delete button is the click that writes (actions.ts deleteVariant).
import { shallowRef } from 'vue'
import { canDelete, isOwner, type Deletable } from './actions'
import { canvas, type ShellTile } from './canvas'
import { isClosed, spotOfThread, threads } from './comments'

// A set's option, while the set has another, and no tool is in hand. The owner may delete any option: a slot of their
// own tag (it names its file and set) or a variant a person added. An invited editor, only a variant they added.
export function mayDelete(t: ShellTile): boolean {
	const { kind, option } = t.spot.tile
	if (kind !== 'set' || !option || t.setCount < 2 || canvas.tool) return false
	if (t.author) return canDelete(option, t.author)
	return isOwner() && !!t.setFile && !!t.setName
}

export type Asking = Deletable & { tileId: string; label: string; setLabel: string; comments: number }
export const asking = shallowRef<Asking | null>(null)

// The option after this one among the set's tiles, else the one before: where the ring lands once it has gone.
function nextOf(t: ShellTile) {
	const same = canvas.tiles.filter((x) => x.spot.route === t.spot.route && x.spot.tile.kind === 'set' && x.spot.tile.groupKey === t.spot.tile.groupKey)
	const i = same.findIndex((x) => x.id === t.id)
	return (same[i + 1] ?? same[i - 1])?.spot.tile.option ?? ''
}

// Open threads on this option's tiles: they count as resolved once it has gone (comments.ts isGone).
function openThreadsOn(t: ShellTile) {
	const { groupKey, option } = t.spot.tile
	return threads.value.filter((th) => {
		const s = spotOfThread(th)
		return !!s && !isClosed(th) && s.tile.kind === 'set' && s.tile.groupKey === groupKey && s.tile.option === option
	}).length
}

// Ask about the tile `tileId`. Nothing happens when the canvas no longer shows it or this person may not delete it.
export function askDelete(tileId: string): boolean {
	const t = canvas.tiles.find((x) => x.id === tileId)
	if (!canvas.open || !t || !mayDelete(t) || asking.value) return false
	const { option, optionLabel, group } = t.spot.tile
	asking.value = {
		tileId,
		option,
		set: t.setName,
		file: t.setFile,
		inline: !t.author,
		next: nextOf(t),
		label: t.label || optionLabel || option,
		setLabel: t.setName || group,
		comments: openThreadsOn(t),
	}
	return true
}
