// An offscreen render waits for its page to settle before its picture is taken. A Prototype often fakes loading: a page
// shows a skeleton and swaps in its content after a timeout, or a resource fetches before it fills a list. Taken two
// frames after mounting, the picture would hold the skeleton, and the sets inside the content would not be drawn at all.
//
// The page has settled when, all at once:
// - every timeout it set while it rendered (of CAP or less) and every fetch it started has finished,
// - nothing in it says it is loading (`aria-busy`, a frappe-ui Skeleton),
// - and its DOM did not change during the last frame, if it had to wait at all.
// Never longer than CAP from the start of the render: one stuck page cannot stall the canvas.
//
// Offscreen renders run one at a time (Canvas.vue runJob), so what a render starts is what started while it was the one
// rendering (`track`). A live tile that sets a timeout meanwhile only makes a render wait a little longer.

const CAP = 1000
const BUSY = '[aria-busy="true"], .fui-skeleton'

// What one render has set off and not yet seen finish.
type Pending = { timers: Set<number>; fetching: number; since: number }
// The render being drawn now. A timeout or fetch counts toward the render that was current when it started, so one that
// finishes after its render ended never touches the next render's count.
let current: Pending | null = null

// Wraps the window's timeouts and fetch once, so a render's own can be counted.
let wrapped = false
function wrap() {
  if (wrapped) return
  wrapped = true
  const set = window.setTimeout.bind(window)
  const clear = window.clearTimeout.bind(window)
  const fetch = window.fetch?.bind(window)
  window.setTimeout = ((fn: TimerHandler, ms?: number, ...args: unknown[]) => {
    const r = current
    if (!r || typeof fn !== 'function' || (ms ?? 0) > CAP) return set(fn, ms, ...args)
    const id: number = set(() => {
      r.timers.delete(id)
      ;(fn as (...a: unknown[]) => void)(...args)
    }, ms)
    r.timers.add(id)
    return id
  }) as typeof window.setTimeout
  window.clearTimeout = ((id?: number) => {
    if (id !== undefined) current?.timers.delete(id)
    clear(id)
  }) as typeof window.clearTimeout
  if (fetch)
    window.fetch = ((...a: Parameters<typeof fetch>) => {
      const r = current
      if (!r) return fetch(...a)
      r.fetching++
      return fetch(...a).finally(() => r.fetching--)
    }) as typeof window.fetch
}

const frame = () => new Promise<void>((r) => requestAnimationFrame(() => r()))

// A render starts: from now on, what the page sets off is this render's. `settled(root)` resolves once the page in
// `root` has settled, or CAP after the render started, whichever comes first. A page with nothing pending as it is first
// checked (most pages: two frames have passed since it mounted) is settled at once. One that had to wait is settled once
// a whole frame passes with nothing pending and nothing in it changing. `stop()` ends the render; calling it again, or
// after a newer render started, does nothing.
export function track() {
  wrap()
  const r: Pending = { timers: new Set(), fetching: 0, since: performance.now() }
  current = r
  const stop = () => {
    if (current === r) current = null
  }
  async function settled(root: HTMLElement) {
    let changed = false
    const seen = new MutationObserver(() => (changed = true))
    seen.observe(root, { subtree: true, childList: true, attributes: true, characterData: true })
    try {
      while (current === r && performance.now() - r.since < CAP) {
        if (!changed && !r.timers.size && !r.fetching && !root.querySelector(BUSY)) return
        changed = false
        await frame()
      }
    } finally {
      seen.disconnect()
    }
  }
  return { settled, stop }
}
