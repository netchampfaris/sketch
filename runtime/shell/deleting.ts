// Delete variant and Keep only this on the canvas: who may do each to a tile's option, and the one tile the confirm
// dialog (ConfirmVariantDialog.vue) is asking about. The tile menu's items and Delete on the keyboard only ask; the
// dialog's red button is the click that writes (actions.ts deleteVariant, keepOnly).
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

// The owner's, on an option of a set of theirs with another, and no tool in hand.
export function mayKeep(t: ShellTile): boolean {
	const { kind, option } = t.spot.tile
	return kind === 'set' && !!option && !!t.setFile && !!t.setName && t.setCount > 1 && isOwner() && !canvas.tool
}

type Asked = { tileId: string; option: string; set: string; file: string; label: string; setLabel: string; comments: number }
// `comments` counts the open threads that would be marked resolved: on the option for a delete, on every other
// option for a keep. `others` is how many options a keep removes.
export type Asking = (Asked & Deletable & { kind: 'delete' }) | (Asked & { kind: 'keep'; others: number })
export const asking = shallowRef<Asking | null>(null)

const sameSet = (t: ShellTile) => (x: ShellTile) => x.spot.route === t.spot.route && x.spot.tile.kind === 'set' && x.spot.tile.groupKey === t.spot.tile.groupKey

// The option after this one among the set's tiles, else the one before: where the ring lands once it has gone.
function nextOf(t: ShellTile) {
	const same = canvas.tiles.filter(sameSet(t))
	const i = same.findIndex((x) => x.id === t.id)
	return (same[i + 1] ?? same[i - 1])?.spot.tile.option ?? ''
}

// Open threads on the set's tiles whose option passes `which`: they count as resolved once it has gone (comments.ts isGone).
function openThreads(t: ShellTile, which: (option: string) => boolean) {
	const { groupKey } = t.spot.tile
	return threads.value.filter((th) => {
		const s = spotOfThread(th)
		return !!s && !isClosed(th) && s.tile.kind === 'set' && s.tile.groupKey === groupKey && which(s.tile.option)
	}).length
}

// The tile `tileId` while the canvas shows it and nothing is being asked yet.
function askable(tileId: string) {
	const t = canvas.tiles.find((x) => x.id === tileId)
	return canvas.open && t && !asking.value ? t : null
}

function asked(t: ShellTile): Asked {
	const { option, optionLabel, group } = t.spot.tile
	return { tileId: t.id, option, set: t.setName, file: t.setFile, label: t.label || optionLabel || option, setLabel: t.setName || group, comments: 0 }
}

// Ask about deleting the tile `tileId`. Nothing happens when the canvas no longer shows it or this person may not.
export function askDelete(tileId: string): boolean {
	const t = askable(tileId)
	if (!t || !mayDelete(t)) return false
	const option = t.spot.tile.option
	asking.value = { ...asked(t), kind: 'delete', inline: !t.author, next: nextOf(t), comments: openThreads(t, (o) => o === option) }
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
