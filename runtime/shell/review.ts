// A review's findings on the live page (sketch/mcp/tools.py add_notes). They are notes (annotate.ts), so their list
// rows, prompt lines and saving are the notes'. What is theirs alone: each names an area, not a point, so it is drawn as
// a box (ReviewBoxes.vue) that the frame keeps around what it finds, live (runtime/agent/review.ts), never as a pin; how
// that went is saved on the note for the agent to read back; and the notes list opens on a review the first time the
// page shows it.
import { reactive, watch, type Ref } from 'vue'
import { notes, type Note } from './annotate'
import { demo } from './demo'
import { onFrame, onGone, page, post } from './frame'
import type { ReviewBox, ReviewItem, RevealStep } from '../shared/protocol'

export const isReview = (n: Note) => n.source === 'review'
// A finding is on the page the frame shows when their routes agree. The agent names a page by its path: the query the
// page adds for its Demo state (`?s=…`) does not take the finding off it, since the finding says its own state (`show`).
export const isHere = (n: Note, key: string) => n.route === key || (!n.route.includes('?') && key.split('?')[0] === n.route)

// The boxes of this page's findings, by note id, as the frame last measured them.
export const reviewBoxes = reactive(new Map<string, ReviewBox>())
// The finding whose row is hovered or focused, and the one just jumped to (its box pulses once).
export const reviewFocus = reactive({ hover: '', pulse: '' })

// ---- What has to be on screen first ---------------------------------------------------------
// A finding may live in a Demo state or a `<Variants>` option the page is not on: matched by the name and value the
// agent read in the source (useDemoState's name and value; the option's value or label).
const same = (a: string, b: string) => a.trim().toLowerCase() === b.trim().toLowerCase()
type Choice = { id: string; value: string; on: boolean; say: string }
function stateOf(n: Note): Choice | null {
	const want = n.show?.demo_state
	const s = want && demo.states.find((x) => same(x.label, want.name) || same(x.id, want.name))
	const value = want && s?.options.find((o) => same(o, want.value))
	return s && value ? { id: s.id, value, on: s.value === value, say: `When ${s.label} is “${value}”` } : null
}
function optionOf(n: Note): Choice | null {
	const want = n.show?.option
	const s = want && demo.sets.find((x) => same(x.name, want.set) || same(x.label, want.set) || same(x.key, want.set))
	const o = want && s?.options.find((x) => same(x.value, want.option) || same(x.label, want.option))
	return s && o ? { id: s.id, value: o.value, on: s.value === o.value, say: `In the “${o.label || o.value}” option` } : null
}
// The Demo choices the finding needs that the page is not on now.
export const offChoices = (n: Note) => [stateOf(n), optionOf(n)].filter((c): c is Choice => !!c && !c.on)
// Until the frame has said which Demo states and options it has, a finding that needs one cannot tell whether the page
// shows it: it is not looked for yet, so what the page drew first is never taken for its area.
const told = reactive({ demo: false })
onFrame('model', () => (told.demo = true))
onGone(() => (told.demo = false))
const unsure = (n: Note) => !told.demo && !!(n.show?.demo_state || n.show?.option)

// ---- The row's word on where its box is -----------------------------------------------------
// '' when the box is on the area itself, or the row cannot tell yet (another page). Else where the area lives.
export function reviewWhere(n: Note): string {
	if (!isHere(n, page.key)) return n.placed === false && !n.around_on && n.reason !== 'behind a click' && n.reason !== 'in another state' ? 'Not placed' : ''
	const b = reviewBoxes.get(n.id)
	if (b?.kind === 'exact') return ''
	const off = offChoices(n)
	if (off.length) return off[0].say
	if (!b) return ''
	if (b.kind === 'trigger') {
		// Named by where it is: the dialog's title, as the page read it when it was open, else as the agent named it. Only
		// a container with no name is named by the control that opens it.
		const dialog = n.inside || n.show?.dialog
		if (dialog) return `Inside “${dialog}” dialog`
		return b.way[b.way.length - 1]?.kind === 'tab' ? `In the “${b.text}” tab` : `Opens from “${b.text}”`
	}
	return b.kind === 'around' ? 'Around here' : 'Not placed'
}
// A row that can bring its area into view: one on another page or in another Demo state, or with a box now.
export const canGo = (n: Note) => !isHere(n, page.key) || offChoices(n).length > 0 || ['exact', 'trigger', 'around'].includes(reviewBoxes.get(n.id)?.kind ?? '')

// ---- Tracking and the write-back -------------------------------------------------------------
// What the agent reads back in `placed` only gets better: a box on the area beats one around its container, which beats
// one on the control that shows it (or a Demo state the page is not on), which beats none. A dialog closing again does
// not undo what it showed.
const RANK = { none: 0, trigger: 1, around: 2, exact: 3 }
const LATER = ['behind a click', 'in another state']
const savedRank = (n: Note) => (n.placed ? 3 : n.around_on ? 2 : LATER.includes(n.reason ?? '') ? 1 : n.placed === false ? 0 : -1)

// `key` is the route the page is on; `way` turns an area's way back into what a note keeps (Toolbar.vue savedWay,
// which also waits on a dialog's opener being confirmed).
export function startReview(key: Ref<string>, way: (id: string, reveal: RevealStep[]) => RevealStep[] | undefined) {
	const items = (): ReviewItem[] =>
		notes.value
			// One in another Demo state is not looked for: what the page draws now is not its area.
			.filter((n) => isReview(n) && !n.tile && isHere(n, key.value) && !unsure(n) && !offChoices(n).length)
			.map((n) => ({
				id: n.id,
				selectors: n.find?.selectors ?? [],
				texts: n.find?.texts ?? [],
				file: n.file ?? '',
				...(n.show?.click ? { click: { selector: n.show.click.selector ?? '', text: n.show.click.text ?? '' } } : {}),
				way: n.reveal ?? [],
			}))
	const stopWatch = watch(
		() => page.ready && JSON.stringify(items()),
		(json) => {
			if (json === false) return
			const list = JSON.parse(json) as ReviewItem[]
			for (const id of [...reviewBoxes.keys()]) if (!list.some((i) => i.id === id)) reviewBoxes.delete(id)
			post('review:track', { items: list })
			// The agent hears which ones wait on a Demo state, until a visit there says more.
			const off = notes.value.filter((n) => isReview(n) && !n.tile && isHere(n, key.value) && offChoices(n).length && savedRank(n) < 1)
			if (off.length) notes.value = notes.value.map((n) => (off.includes(n) ? { ...withoutPlace(n), placed: false, reason: 'in another state' } : n))
		},
		{ immediate: true },
	)
	const stopBoxes = onFrame('review:boxes', ({ boxes }) => {
		reviewBoxes.clear()
		for (const b of boxes) reviewBoxes.set(b.id, b)
		let changed = false
		const next = notes.value.map((n) => {
			const b = reviewBoxes.get(n.id)
			const m = b && isReview(n) && isHere(n, key.value) ? measured(n, b, way) : n
			changed ||= m !== n
			return m
		})
		if (changed) notes.value = next
	})
	const stopGone = onGone(() => reviewBoxes.clear())
	return () => {
		stopWatch()
		stopBoxes()
		stopGone()
		reviewBoxes.clear()
	}
}

// The note with what this box says, when it says more than the note does.
function withoutPlace(n: Note): Note {
	const { placed_on: _p, around_on: _a, reason: _r, ...rest } = n
	return rest
}
function measured(n: Note, b: ReviewBox, way: (id: string, reveal: RevealStep[]) => RevealStep[] | undefined): Note {
	if (RANK[b.kind] <= savedRank(n)) return n
	const rest = withoutPlace(n)
	const on = { tag: b.tag, text: b.text }
	if (b.kind === 'exact') return { ...rest, placed: true, placed_on: on, ...(b.inside ? { inside: b.inside } : {}), reveal: way(n.id, b.way) ?? n.reveal }
	if (b.kind === 'trigger') return { ...rest, placed: false, reason: 'behind a click' }
	if (b.kind === 'around') return { ...rest, placed: false, reason: b.miss || 'no match', around_on: on }
	return { ...rest, placed: false, reason: b.miss || 'no match' }
}

// The review notes the list has not opened on yet. Marking them shown saves, so a reload does not open it again.
export const unseen = () => notes.value.filter((n) => isReview(n) && !n.shown)
export function markShown() {
	notes.value = notes.value.map((n) => (isReview(n) && !n.shown ? { ...n, shown: true } : n))
}
