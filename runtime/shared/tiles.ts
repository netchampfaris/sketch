// A canvas tile in words: the pure half of runtime/variants/bridge.ts, shared with the Viewer shell, which
// names tiles in its lists and prompts but never holds the canvas.
import type { CanvasPage, TileAbout, TileRef, TileSpot, TileTarget } from './protocol'

export type { TileAbout, TileRef, TileSpot, TileTarget }
// A click on a tile: the spot, where on it as a fraction, where on the screen, and the element under it, if any, with
// what the agent is told about it.
export type TileHit = TileSpot & { fx: number; fy: number; x: number; y: number; target?: TileTarget; about?: TileAbout }

// The same tile, whichever view it was pinned in.
export const sameTile = (a: TileSpot, b: TileSpot) =>
  a.route === b.route && a.tile.kind === b.tile.kind && a.tile.groupKey === b.tile.groupKey && a.tile.option === b.tile.option

// The `of` a state's key ends in, as a slug, or '' for a page state.
export const ofOfKey = (key: string) => (key.includes('@') ? key.slice(key.indexOf('@') + 1) : '')

// Whether the canvas still has this tile, by the pages it found: null until they are known.
export function tileExists(pages: CanvasPage[] | null, spot: TileSpot): boolean | null {
  if (!pages) return null
  const at = spotOn(pages, spot)
  const p = pages.find((x) => x.path === at.route)
  if (!p) return false
  const { kind, groupKey, option } = at.tile
  if (kind === 'default') return true
  if (kind === 'set') return !!p.sets.find((s) => s.key === groupKey)?.options.includes(option)
  if (p.states.find((s) => s.key === groupKey)?.options.slice(1).includes(option)) return true
  // A component state's key ends in its set and option, "state@supplier-card-compact": it stands while that option does.
  const of = ofOfKey(groupKey)
  return !!of && p.ofs.includes(of)
}

// The spot on the route its tile is drawn on now. A set is listed on one page, however many draw it
// (runtime/variants/picker.ts oncePerSet), so a pin made on another page's tile of it, or of one of its component
// states, is on that page. A route that adds to its component's main page lists only the states it adds (foldRoutes),
// so a pin on a state the main page lists is there.
export function spotOn(pages: CanvasPage[], spot: TileSpot): TileSpot {
  const p = pages.find((x) => x.path === spot.route)
  if (spot.tile.kind === 'default' || (p && lists(p, spot.tile))) return spot
  const { groupKey } = spot.tile
  // A component state goes with its set: the page whose set drawn here has that option.
  const of = spot.tile.kind === 'state' && ofOfKey(groupKey)
  const host =
    spot.tile.kind === 'set'
      ? pages.find((x) => x.sets.some((s) => s.key === groupKey && s.also?.includes(spot.route)))
      : of && pages.find((x) => x.ofs.includes(of) && x.sets.some((s) => s.also?.includes(spot.route)))
  if (host) return { ...spot, route: host.path }
  return p?.main ? { ...spot, route: p.main } : spot
}

// A pinned spot on a tile drawn now, wherever the pin was made (spotOn).
export const sameSpot = (pages: CanvasPage[], pinned: TileSpot, drawn: TileSpot) => sameTile(spotOn(pages, pinned), drawn)

const lists = (p: CanvasPage, tile: TileRef) =>
  tile.kind === 'set'
    ? p.sets.some((s) => s.key === tile.groupKey)
    : p.states.some((s) => s.key === tile.groupKey) || p.ofs.includes(ofOfKey(tile.groupKey))

// The tile in plain words, the way the agent reads it: "Canvas · Overview › Spend summary › option Donut".
// Mirrors sketch/comments.py `where_of`.
export function whereOf(spot: TileSpot): string {
  const { tile } = spot
  const say = (v: string) => (v || '').split(/\s+/).filter(Boolean).join(' ')
  const page = say(tile.page) || say(spot.route)
  const option = say(tile.optionLabel) || say(tile.option)
  const group = say(tile.group) || say(tile.groupKey)
  const parts =
    tile.kind === 'set'
      ? [page, group, `option ${option}`]
      : tile.kind === 'state'
        ? [page, ...(group && group.toLowerCase() !== 'state' ? [group] : []), `state ${option}`]
        : [page, 'default']
  return 'Canvas · ' + parts.filter(Boolean).join(' › ')
}

// The tile's name inside its page, for a list row: "Spend summary › Donut", or just the option when the page is clear.
export function tileLabel(tile: TileRef, short = false): string {
  if (tile.kind === 'default') return 'Default'
  if (tile.kind === 'state' || short) return tile.optionLabel || tile.option
  return `${tile.group || tile.groupKey} › ${tile.optionLabel || tile.option}`
}
