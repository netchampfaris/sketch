// What the toolbar keeps for the canvas: the hands the pins call back into, and the anchor a tile click makes.
// Annotate.vue fills `handlers` in; the pins live in the canvas's own tree, so they cannot emit to it.
import { reactive } from 'vue'
import type { TileAbout, TileSpot } from '../shared/tiles'
import type { TileAt } from './canvas'
import type { Note } from './annotate'
import type { Anchor, Thread } from './comments'

export const handlers = {
	thread: null as ((t: Thread, x: number, y: number) => void) | null,
	note: null as ((n: Note, x: number, y: number) => void) | null,
	draft: null as ((id: string, x: number, y: number) => void) | null,
}
// The note whose box is open, so its pin can wear a ring.
export const canvasUi = reactive({
	noteId: '',
	// The tile spot a new comment or note is being written for, so its pin shows where it was clicked.
	draft: null as ({ spot: TileSpot } & TileAt) | null,
})

// A spot on a tile, as a note or a comment stores it: the page in `route`, the click as a fraction of the tile, and the
// element under it in the tile's drawing (`target`) when there was one, named as a pin on the page names its element
// (`about`: component, file, path and words). `selector` stays empty: it names an element of the live page, and the
// tile's own is the target's. The server checks it again (sketch/comments.py clean_tile_anchor).
export function tileAnchor(spot: TileSpot, at: TileAt & { about?: TileAbout }): Anchor {
	const about = at.target ? at.about : undefined
	return {
		route: spot.route,
		viewport: `${window.innerWidth}x${window.innerHeight}`,
		selector: '',
		component: about?.component ?? '',
		componentChain: about?.chain ?? [],
		file: about?.file ?? '',
		element: about?.element ?? '',
		text: about?.text ?? '',
		...(about?.state ? { state: about.state } : {}),
		offset: { x: at.fx, y: at.fy },
		rect: { x: 0, y: 0, w: 0, h: 0 },
		tile: spot.tile,
		...(at.target ? { target: at.target } : {}),
	}
}
