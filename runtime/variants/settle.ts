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

export const CAP = 1000
const BUSY = '[aria-busy="true"], .fui-skeleton'

let tracking = false
const timers = new Set<number>()
let fetching = 0

// Wraps the window's timeouts and fetch once, so a render's own can be counted.
let wrapped = false
function wrap() {
  if (wrapped) return
  wrapped = true
  const set = window.setTimeout.bind(window)
  const clear = window.clearTimeout.bind(window)
  const fetch = window.fetch?.bind(window)
  window.setTimeout = ((fn: TimerHandler, ms?: number, ...args: unknown[]) => {
    if (!tracking || typeof fn !== 'function' || (ms ?? 0) > CAP) return set(fn as any, ms, ...args)
    const id: number = set(() => {
      timers.delete(id)
      ;(fn as (...a: unknown[]) => void)(...args)
    }, ms)
    timers.add(id)
    return id
  }) as typeof window.setTimeout
  window.clearTimeout = ((id?: number) => {
    if (id !== undefined) timers.delete(id)
    clear(id)
  }) as typeof window.clearTimeout
  if (fetch)
    window.fetch = ((...a: Parameters<typeof fetch>) => {
      if (!tracking) return fetch(...a)
      fetching++
      return fetch(...a).finally(() => fetching--)
    }) as typeof window.fetch
}

// A render starts: count what it sets off from now on. Returns when it started.
export function track() {
  wrap()
  timers.clear()
  fetching = 0
  tracking = true
  return performance.now()
}
// The render is done: stop counting.
export function untrack() {
  tracking = false
  timers.clear()
  fetching = 0
}

const frame = () => new Promise<void>((r) => requestAnimationFrame(() => r()))

// Resolves once the page in `root` has settled, or CAP after `since`, whichever comes first. A page with nothing pending
// as it is first checked (most pages: two frames have passed since it mounted) is settled at once. One that had to wait
// is settled once a whole frame passes with nothing pending and nothing in it changing.
export async function settle(root: HTMLElement, since: number) {
  let changed = false
  const seen = new MutationObserver(() => (changed = true))
  seen.observe(root, { subtree: true, childList: true, attributes: true, characterData: true })
  try {
    while (performance.now() - since < CAP) {
      if (!changed && !timers.size && !fetching && !root.querySelector(BUSY)) return
      changed = false
      await frame()
    }
  } finally {
    seen.disconnect()
  }
}
