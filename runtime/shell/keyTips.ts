// What the toolbar remembers, per browser, so its keys can be found without anyone saying so: whether the toolbar was ever
// opened (the launcher is a labelled pill until then), how often each tab was clicked with the mouse, which tools
// the person already uses by key, and which tools already got their one tip ("Next time, press N to add a note").
import type { Mode } from '../shared/protocol'

export const STORE_KEY = 'sketch:annotate-keys'
// The mouse click on one tab that earns its tip.
export const TIP_AT = 3
export const KEYS: Record<Mode, string> = { note: 'N', tweak: 'T', comment: 'C' }

type Saved = { opened: boolean; clicks: Partial<Record<Mode, number>>; keyed: Mode[]; tipped: Mode[] }
type Store = Pick<Storage, 'getItem' | 'setItem'>

const MODES: Mode[] = ['note', 'tweak', 'comment']
const modes = (v: unknown): Mode[] => (Array.isArray(v) ? v.filter((m): m is Mode => MODES.includes(m)) : [])

// The browser may refuse storage (a private window, a policy): then nothing is remembered and nothing breaks.
function browserStore(): Store | null {
	try {
		return window.localStorage
	} catch {
		return null
	}
}

export function createKeyTips(store: Store | null = browserStore()) {
	function read(): Saved {
		let raw: Partial<Saved> = {}
		try {
			const parsed = JSON.parse(store?.getItem(STORE_KEY) ?? '{}')
			if (parsed && typeof parsed === 'object') raw = parsed
		} catch {}
		const clicks: Saved['clicks'] = {}
		for (const m of MODES) {
			const n = (raw.clicks as Record<string, unknown> | undefined)?.[m]
			if (typeof n === 'number' && n > 0) clicks[m] = Math.floor(n)
		}
		return { opened: raw.opened === true, clicks, keyed: modes(raw.keyed), tipped: modes(raw.tipped) }
	}
	function write(next: Saved) {
		try {
			store?.setItem(STORE_KEY, JSON.stringify(next))
		} catch {}
	}
	return {
		opened: () => read().opened,
		markOpened() {
			const s = read()
			if (!s.opened) write({ ...s, opened: true })
		},
		// The tool was started with its key: it never gets a tip.
		usedKey(mode: Mode) {
			const s = read()
			if (!s.keyed.includes(mode)) write({ ...s, keyed: [...s.keyed, mode] })
		},
		// A mouse click on a tab. True when this is the one that earns the tip: the 3rd, once per tool, and never for a
		// tool already used by key.
		clickedTab(mode: Mode): boolean {
			const s = read()
			const n = (s.clicks[mode] ?? 0) + 1
			if (s.tipped.includes(mode) || s.keyed.includes(mode)) return false
			const earned = n >= TIP_AT
			write({ ...s, clicks: { ...s.clicks, [mode]: n }, tipped: earned ? [...s.tipped, mode] : s.tipped })
			return earned
		},
	}
}
