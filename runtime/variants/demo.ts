// A set whose options all look the same may only look the same under the demo values the canvas draws with: a "New user"
// with no tasks shows the same empty Home whatever layout its task groups take, and a guest-only view is drawn nowhere
// while the Role is Admin. The canvas then tries the prototype's other demo values, one state at a time, and draws the
// set's tiles under the first one where its options differ (Canvas.vue settleZoom), or where it draws at all (hosts.ts
// drawHidden), kept with the rest of how its tiles draw under that lens (snapshot.ts Settled). The set's header on the
// canvas names that value, and Open page opens the live page with it.
import { idOf } from './state'
import type { RegInfo } from './snapshot'

// One demo value a set's tiles draw under: the state's id (state.ts idOf), its label as declared, and the value.
export type Demo = { id: string; label: string; value: string }

// The value a demo state has as the canvas draws, by its id and options.
export type Now = (id: string, options: string[]) => string

// The most renders a set spends on looking: sets that already differ spend none.
export const TRIES = 6
// What a set has left of TRIES, under one lens: where it draws (hosts.ts ladder) and the demo values tried on its options
// (hosts.ts searchDemos) share it.
export type Budget = { left: number }
export const budget = (left = TRIES): Budget => ({ left })

// What to try, in order: the app-wide states (View as, Role, Data) as declared, then the page's own. One state changed at
// a time, its values in their declared order, skipping the one it has now (`now`). A component state (`of`) is not a
// demo value of the page.
export function candidates(states: RegInfo['states'], now: Now): Demo[] {
  const seen = new Set<string>()
  const list = states.filter((s) => {
    const id = idOf(s.path, s.key)
    if (s.of || s.options.length < 2 || seen.has(id)) return false
    seen.add(id)
    return true
  })
  const ordered = [...list.filter((s) => s.path === ''), ...list.filter((s) => s.path !== '')]
  return ordered.flatMap((s) => {
    const id = idOf(s.path, s.key)
    const at = now(id, s.options)
    return s.options.filter((v) => v !== at).map((value) => ({ id, label: s.label, value }))
  })
}

// How the canvas names it: "Viewed as Swarali" for a View as, else "Role: Guest".
export const demoText = (d: Demo) => (/^view(ing)? as$/i.test(d.label.trim()) ? `Viewed as ${d.value}` : `${d.label}: ${d.value}`)
