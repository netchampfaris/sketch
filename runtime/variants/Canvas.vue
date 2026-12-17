<script setup lang="ts">
// The canvas: one collection at a time (a variant set, a page's states, or one option's component states), picked in "Show".
// The grid is laid out once per view (see layout.ts); zoom and pan only transform it.
import { computed, onBeforeUnmount, onMounted, reactive, ref, shallowRef, watch, watchEffect } from 'vue'
import { loadRouteLocation, useRoute, useRouter } from 'vue-router'
import { useElementBounding, useElementSize, useEventListener, useMediaQuery, useResizeObserver } from '@vueuse/core'
import { Button, Tooltip } from 'frappe-ui'
import Frame from './Frame.vue'
import Tile from './Tile.vue'
import { bridge, findTile, landed, pagesOf, spotOf } from './bridge'
import { heldOpen } from './dialogs'
import { forget } from './badges'
import { spotOn, tileExists } from '../shared/tiles'
import { placeToasts } from './toasts'
import type { TileHit, TileSpot } from './bridge'
import { asDrawn, fullOptionId, layoutPick, refOf, setOptionId } from './layout'
import { linePath } from './tree'
import type { PageModel, PageSet, StateInfo, TileBox } from './layout'
import { drawElsewhere, drawHidden, searchDemos, zoomOn, drawnSet, listOn, listUndrawn, type How } from './hosts'
import { fallbackPick, foldRoutes, mayName, oncePerSet, parsePick, pickItems, pickLabel, pickSummary, valueOfPick } from './picker'
import { MIN_ZOOM, usePanZoom } from './panzoom'
import { zoomOfKey } from '../shared/zoom'
import { cache, errorSnap, needsPage, nextFrames, pagesModel, session, settled } from './snapshot'
import type { Settled, Snap } from './snapshot'
import { budget, demoText, type Demo, type Now } from './demo'
import {
  belongsTo,
  closeCanvas,
  idOf,
  isChoice,
  mirrorSets,
  mirrorStates,
  nav,
  pickSet,
  slugOfRoute,
  stateOf,
  stateValues,
  states,
  titleOfRoute,
} from './state'
import type { Sandbox } from './state'

const props = defineProps<{ app: any }>()
const route = useRoute()
const router = useRouter()

// Tiles are drawn at the window size the canvas opened at.
const win = { w: window.innerWidth, h: window.innerHeight }
const phone = useMediaQuery('(max-width: 767px)')
// The page the canvas opened over, for the pick it falls back to.
const openedOn = route.path

// App-wide states (Role) are the lenses. There is no picker here: the tiles follow what the Demo pill has, live.
const appStates = computed(() => Object.values(states).filter((s) => s.path === ''))
const lens = () => Object.fromEntries(appStates.value.map((s) => [idOf(s.path, s.key), stateOf(s)]))
const lensStr = computed(() => Object.values(lens()).join('+'))
// The value a demo state has as the canvas draws: an app-wide one's from the lens, a page's own its first.
const now: Now = (id, options) => lens()[id] ?? options[0]
const keyOf = (cacheId: string) => `${cacheId}|${lensStr.value}|${win.w}x${win.h}`

const model = shallowRef<PageModel[] | null>(null)
// A set Keep only this left with one option stays in the Variants tab while you are on it, and leaves once you pick something else.
const isLone = (s: { options: unknown[] }) => !isChoice(s.options)

// ---- The pick
const raw = computed(() => String([route.query.canvas].flat()[0] ?? ''))
const pick = computed(() => (model.value ? parsePick(raw.value, model.value) : null))
const pickValue = computed(() => (pick.value ? valueOfPick(pick.value) : ''))
watch(
  [model, raw],
  () => {
    if (!model.value || pick.value) return
    const next = fallbackPick(model.value, openedOn)
    if (next) router.replace({ query: { ...route.query, canvas: next } })
  },
  { immediate: true },
)
watch(raw, (r) => {
  const m = model.value
  if (!m || !m.some((p) => p.sets.some((s) => isLone(s) && r !== `set:${p.slug}/${s.key}`))) return
  const next = m.map((p) => ({ ...p, sets: p.sets.filter((s) => !isLone(s) || r === `set:${p.slug}/${s.key}`) }))
  model.value = session.model = pagesModel.value = next
})
const summary = computed(() => (pick.value ? pickSummary(pick.value) : ''))
// Beside the name in the top-left pill: a set's option count ("12 options"), without the page it is on; else the summary.
const countText = computed(() => {
  const p = pick.value
  if (p?.kind !== 'set') return summary.value
  const n = p.page.sets.find((s) => s.key === p.key)?.options.length ?? 0
  return `${n} ${n === 1 ? 'option' : 'options'}`
})
// The demo value a set's tiles draw under, when its options only differ under one other than the canvas's (demo.ts).
const demoOfSet = (path: string, key: string): Demo | null => settled[settledKey(path, key)]?.demo ?? null
// After the count in the top-left pill: "Viewed as Swarali".
const demoLabel = computed(() => {
  const p = pick.value
  const d = p?.kind === 'set' ? demoOfSet(p.page.path, p.key) : null
  return d ? demoText(d) : ''
})
// One option's component states: the set and the option its states name with `of`.
const optView = computed(() => {
  const p = pick.value
  if (p?.kind !== 'opt') return null
  const set = setOf(p.page.path, p.key)
  const opt = set?.options.find((o) => o.value === p.value)
  const demo = settled[settledKey(p.page.path, p.key)]?.demo
  return set && opt ? { page: p.page, set, opt, cacheId: fullOptionId(p.page.path, set.key, opt.value, demo) } : null
})
const setViewValue = computed(() => (optView.value ? `set:${optView.value.page.slug}/${optView.value.set.key}` : ''))
const triggerLabel = computed(() => (pick.value ? pickLabel(pick.value) : model.value ? 'Choose' : 'Loading'))
const nothing = computed(() => !!model.value && !pickItems(model.value).length)
const items = computed(() => (model.value ? pickItems(model.value) : []))

// The Show list is the Viewer shell's, drawn over this frame. Desktop: the panel on the right, and the shell says how much
// room it takes (`bridge.shellReserve`). Phone: the name in the title pill asks the shell for the list under it, or to
// close it when it was open as the press began (a press here closes the shell's list before the click lands).
const PANEL_W = 312
const panelShown = computed(() => !phone.value && bridge.shellReserve > 0)
let showWasOpen = false
function askShow(e: MouseEvent) {
  const r = (e.currentTarget as HTMLElement).getBoundingClientRect()
  // A key's click had no press: the list is as it is now.
  const was = e.detail ? showWasOpen : bridge.showOpen
  bridge.showMenu?.({ x: r.left, y: r.top, w: r.width, h: r.height }, !was)
}

// ---- The layout: computed from the view, the window and the panel, never from the zoom.
const vp = ref<HTMLElement | null>(null)
const root = ref<HTMLElement | null>(null)
// The canvas fills the window and the panel floats over it. Fit and columns use only the room left of the
// panel, so at fit nothing sits under it; panned or zoomed, tiles slide under it whole.
const fullSize = ref({ w: win.w, h: win.h })
useResizeObserver(vp, ([e]) => {
  fullSize.value = { w: Math.round(e.contentRect.width), h: Math.round(e.contentRect.height) }
})
// The live tile's set as it is now, while it differs from its drawing: the grid follows it, and goes back when it closes.
const liveSize = reactive<Record<string, { w: number; h: number; card?: string }>>({})
const onResize = (t: TileBox, size: { w: number; h: number; card?: string } | null) => {
  if (size) liveSize[t.cacheId] = size
  else delete liveSize[t.cacheId]
}
const vpSize = computed(() => ({ w: fullSize.value.w - (panelShown.value ? PANEL_W : 0), h: fullSize.value.h }))
// The states a drawn option declared with `of` naming it: null until it is drawn.
function statesOfOption(cacheId: string): StateInfo[] | 'error' | null {
  const v = optView.value
  const snap = cache[keyOf(cacheId)]
  if (!v || !snap) return null
  // Drawn nowhere: its one tile says it needs its page, not that it declared nothing.
  if (snap.error || snap.needsPage) return 'error'
  return snap.reg.states.filter((s) => s.path === v.set.drawn.at && !!s.of && belongsTo(s.of, v.set.drawn, v.opt))
}
const layout = computed(() =>
  layoutPick(pick.value, {
    win,
    vp: vpSize.value,
    phone: phone.value,
    sizeOf: (id, ref) => {
      const r = liveSize[id] ?? cache[keyOf(id)]?.sets.find((s) => s.id === ref)
      return r ? { w: r.w, h: r.h, card: r.card } : null
    },
    statesOf: statesOfOption,
    settledOf: (path, key) => settled[settledKey(path, key)],
  }),
)
const settledKey = (path: string, key: string) => keyOf(`${path}|${key}`)
// Once a set's tiles have drawn, it settles what they show, once per lens and window (`settled`): the part of the page
// they zoom to when they look the same in their own box (hosts.ts zoomOn). A set outside every page (App.vue) draws on
// every page: when its options change nothing on the page it is listed on, its tiles draw the first page where they do
// (hosts.ts drawElsewhere), the page the canvas opened over, then the others in order. When nothing differs anywhere,
// the other demo values are tried (tryDemo). True when it drew. A canvas that closes, or moves to another view or lens,
// stops looking, and looks again next time.
async function settleZoom() {
  const p = pick.value
  const view = pickValue.value
  const lensAt = lensStr.value
  if (p?.kind !== 'set' || !model.value) return false
  const set = setOf(p.page.path, p.key)
  const k = settledKey(p.page.path, p.key)
  const was = settled[k]
  if (!set || was?.searching || was?.zoom !== undefined) return false
  const values = set.options.map((o) => o.value)
  const live = () => alive && pickValue.value === view && lensStr.value === lensAt
  const tileOf = (value: string) => ({ path: p.page.path, setKey: set.key, kind: 'set' as const, option: value })
  // An option's render on a page, or null once the canvas closed or moved on.
  const draw = (path: string, value: string) =>
    live() ? runJob(path, makeSandbox(tileOf(value)), refOf(set)).then((s) => (live() ? s : null)) : Promise.resolve(null)
  const zoom = await zoomOn(was?.at ?? p.page.path, values, values.map((v) => cache[keyOf(setOptionId(p.page.path, set.key, v, was?.at, was?.demo))]), draw)
  if (zoom === 'closed') return true
  // Only a page where nothing differs looks further; a set whose tiles already draw under another demo value has nothing
  // more to try.
  if (zoom !== 'same' || was?.demo) {
    settled[k] = { ...was, zoom: typeof zoom === 'object' ? zoom : null }
    return true
  }
  if (set.drawn.at === '' && !set.hidden && !was) {
    settled[k] = { searching: true }
    const paths = [...new Set([openedOn, ...model.value.map((pg) => pg.path)])].filter((path) => path !== p.page.path)
    const found = await drawElsewhere(paths, values, draw)
    delete settled[k]
    if (found === 'closed') return true
    if (found) {
      found.snaps.forEach((s, i) => (cache[keyOf(setOptionId(p.page.path, set.key, values[i], found.at))] = s))
      settled[k] = { zoom: found.zoom, at: found.at }
      return true
    }
  }
  // Nothing differs on its page, nor on any other: under another demo value, perhaps.
  return tryDemo(set, k, was, live)
}
// A set whose options look the same everywhere, under the canvas's demo values: the first other demo value under which
// they differ (hosts.ts searchDemos). The set's tiles then draw under it (`settled` demo), and it settles its crop again.
// True when it drew. `live`: false once the canvas closed or moved to another view or lens.
async function tryDemo(set: PageSet, k: string, was: Settled | undefined, live: () => boolean) {
  const p = pick.value
  if (p?.kind !== 'set') return false
  const at = was?.at
  // An option's drawing, under the lens or under `demo`.
  const id = (value: string, demo?: Demo) => keyOf(setOptionId(p.page.path, set.key, value, at, demo))
  // The first option that drew: its states are the ones to try.
  const first = set.options.find((o) => cache[id(o.value)]?.paint)?.value
  const other = set.options.find((o) => o.value !== first)?.value
  if (!first || !other) {
    settled[k] = { ...was, zoom: null }
    return false
  }
  const snap = cache[id(first)]
  settled[k] = { ...was, searching: true }
  const draw = (path: string, value: string, demo: Demo) => {
    const sb = makeSandbox({ path: p.page.path, setKey: set.key, kind: 'set', option: value }, false, undefined, demo)
    return live() ? runJob(path, sb, refOf(set)).then((s) => (live() ? s : null)) : Promise.resolve(null)
  }
  const found = await searchDemos(at ?? p.page.path, first, other, snap.reg.states, now, budget(was?.left), draw)
  // Closed or moved on mid-search: as it was, and the next look starts again.
  if (found === 'closed') {
    if (was) settled[k] = was
    else delete settled[k]
    return true
  }
  if (!found) {
    settled[k] = { ...was, zoom: null }
    return true
  }
  // Every tile of the set draws under it: these two now, the rest as the canvas pumps.
  cache[id(first, found.demo)] = found.snaps[0]
  cache[id(other, found.demo)] = found.snaps[1]
  settled[k] = { ...was, demo: found.demo }
  return true
}
// Zooming out stops at half size, or at the zoom that fits the whole layout when that is smaller: a big set or page grid
// can still be seen at once, but never shrinks past what it needs. It follows the layout, so a new pick or window moves it.
const FLOOR = 0.5
const minZoom = computed(() => Math.max(MIN_ZOOM, Math.min(FLOOR, layout.value.all)))
const pz = usePanZoom(() => vp.value, () => minZoom.value, () => vpSize.value)
// The zoom pill's width, so the toolbar parked bottom right stands left of it (Annotate.vue).
const zoomPill = ref<HTMLElement | null>(null)
const { width: zoomW } = useElementSize(zoomPill, { width: 0, height: 0 }, { box: 'border-box' })
watch(zoomW, (w) => (bridge.corner = w ? w + 8 : 0), { immediate: true })
// The shell draws the pins over this frame, so it leaves them out of the title and zoom pills' boxes: the pills stay on
// top, to the eye and to the pointer.
const titlePill = ref<HTMLElement | null>(null)
const pillBoxes = [titlePill, zoomPill].map((el) => ({ el, box: useElementBounding(el) }))
watchEffect(() => {
  bridge.pills = pillBoxes.flatMap(({ el, box }) =>
    el.value && box.width.value
      ? [{ x: box.left.value, y: box.top.value, w: box.width.value, h: box.height.value, r: parseFloat(getComputedStyle(el.value).borderTopLeftRadius) || 0 }]
      : [],
  )
})
const { view, marquee, cursor } = pz
// A floor that rises past the zoom (the layout settled, the window changed) lifts the view to it.
watch(minZoom, (m) => view.z < m && pz.zoomTo(m))
const atMin = computed(() => view.z <= minZoom.value + 0.001)
// Captions never grow past their size at the fit zoom, so the room the layout gave them always holds.
const ls = computed(() => Math.min(1 / view.z, layout.value.invFit))

// ---- Drawing: one offscreen render at a time, in idle time, tiles in view first.
type Job = { n: number; path: string; sandbox: Sandbox; targetRef?: string | null; grow?: boolean }
const job = shallowRef<Job | null>(null)
let seq = 0
let pending: ((s: Snap) => void) | null = null
let alive = true

// A tile's render: the lens, what its set takes to draw when its page hides it (hosts.ts), the demo value its tiles draw
// under when its options only differ under one other than the lens's (demo.ts), then the tile's own pick. A render that
// looks for where a set draws passes its own `how` and `demo`.
const makeSandbox = (t: Partial<TileBox> | null, live = false, how?: How, demo?: Demo): Sandbox => {
  const set = t?.setKey ? setOf(t.path!, t.setKey) : undefined
  how ??= set?.hidden?.how
  const sb = { states: lens(), variants: {} as Record<string, string>, reg: { states: [], sets: [] }, live, around: !!how?.around, only: how?.only }
  // A component state lives where its set's render puts it: in the set's page, outside every page, or in the tag alone.
  if (t?.kind === 'state') sb.states[idOf(t.setOption && set ? set.drawn.at : t.path!, t.stateKey!)] = t.option!
  demo ??= t?.setKey ? settled[settledKey(t.path!, t.setKey)]?.demo : undefined
  if (demo) sb.states[demo.id] = demo.value
  if (t?.kind === 'set' && set) sb.variants[refOf(set)] = t.option!
  // A component state: the page with that option showing, and then the state.
  if (t?.setOption && set) sb.variants[refOf(set)] = t.setOption
  return reactive({ ...sb, reg: sb.reg as any })
}
// A set as its tiles draw it under the lens (layout.ts asDrawn).
const setOf = (path: string, key: string) => {
  const set = model.value?.find((p) => p.path === path)?.sets.find((s) => s.key === key)
  return set && asDrawn(set, settled[settledKey(path, key)])
}

function runJob(path: string, sandbox: Sandbox, targetRef?: string | null, grow = false) {
  return new Promise<Snap>((resolve) => {
    const timer = setTimeout(() => finish(errorSnap('Timed out while drawing')), 6000)
    const finish = (s: Snap) => {
      clearTimeout(timer)
      pending = null
      job.value = null
      resolve(s)
    }
    pending = finish
    job.value = { n: ++seq, path, sandbox, targetRef, grow }
  })
}
// A render that looks for a set its page hides (hosts.ts).
// Null once the canvas closes, even for a render in flight as it closes.
const render = (path: string, how: How, demo?: Demo) =>
  alive ? runJob(path, makeSandbox(null, false, how, demo)).then((s) => (alive ? s : null)) : Promise.resolve(null)
const onReady = (s: Snap) => pending?.(s)
const onError = (msg: string) => pending?.(errorSnap(msg))
const idle = () =>
  new Promise<void>((r) => ('requestIdleCallback' in window ? (window as any).requestIdleCallback(() => r(), { timeout: 250 }) : setTimeout(r, 16)))

// A route written `component: () => import(...)` keeps its loader until the live router first visits it, and a render
// (frame.ts) resolves a path without visiting it, so it would draw that page empty. Load every route the way the router
// does on a visit (one that fails stays as it was), then put each page in router.options.routes too: discovery and
// hosts.ts read each page and its file from there.
async function loadLazyPages() {
  const records = router.getRoutes()
  // A loader that fails, even by throwing at once, leaves only its own route as it was.
  await Promise.all(
    records.map(async (r) => {
      try {
        await loadRouteLocation({ matched: [r] } as any)
      } catch {}
    }),
  )
  // By path, from the router's records: a page the live router visited before the canvas opened was loaded then, in its
  // record only. Top-level routes only: they are the pages discovery and hosts.ts read, and a '' child shares its
  // parent's path, so a child would get its parent's layout. That shared path is one key here: getRoutes() lists a ''
  // child before its parent, so the parent's page wins it.
  const byPath = new Map(records.map((r) => [r.path, r.components?.default]))
  for (const r of router.options.routes as any[]) {
    const c = byPath.get(r.path)
    if (r.component && c && typeof c !== 'function') r.component = c
  }
}

async function discover() {
  const key = `${win.w}x${win.h}`
  if (session.model && session.modelKey === key) {
    model.value = session.model
    pagesModel.value = session.model
    return
  }
  await loadLazyPages()
  if (!alive) return
  const records = (router.options.routes as any[]).filter((r) => r.component && !r.path.includes(':'))
  let pages: PageModel[] = []
  const drawn: Snap[] = []
  const here = raw.value
  // A lone set is kept here only on the route the pick may name, so it never adds to an unrelated page's size in foldRoutes.
  const [hereSlug, hereKey] = here.startsWith('set:') ? here.slice(4).split('/') : []
  for (const r of records) {
    if (!alive) return
    const snap = await runJob(r.path, makeSandbox(null))
    cache[keyOf(`${r.path}|default`)] = snap
    drawn.push(snap)
    // Every set the page draws, its own or one outside every page (App.vue). Its own come first, so they keep their
    // keys.
    const sets: PageSet[] = []
    for (const s of [...snap.reg.sets].sort((a, b) => Number(a.path !== r.path) - Number(b.path !== r.path)))
      if (isChoice(s.options) || (hereKey === s.key && mayName(hereSlug, slugOfRoute(r), r.path))) listOn(sets, drawnSet(s, snap))
    // A component state belongs to its set option, and shows there. One whose option is no longer in a set (after Keep only
    // this) shows on its page.
    const lives = (of: string) => sets.some((s) => s.options.some((o) => belongsTo(of, s.drawn, o)))
    pages.push({
      path: r.path,
      slug: slugOfRoute(r),
      title: titleOfRoute(r),
      aliases: [],
      states: snap.reg.states
        .filter((s) => s.path === r.path && (!s.of || !lives(s.of)))
        .map((s) => ({ key: s.key, label: s.label, options: s.options, groups: s.groups, of: s.of })),
      sets,
    })
    // Page order for sets: top to bottom, then left to right.
    const last = pages[pages.length - 1]
    last.sets.sort((a, b) => (a.meta?.y ?? 1e9) - (b.meta?.y ?? 1e9) || (a.meta?.x ?? 0) - (b.meta?.x ?? 0))
  }
  // One page per page component, however many routes render it, and each set on one page, however many draw it.
  pages = oncePerSet(foldRoutes(pages, (p) => records.find((r) => r.path === p.path)))
  // Every tag the source writes that no page drew, listed from the source on the page that reaches its file.
  pages = await listUndrawn(pages, drawn, router, render)
  if (!alive) return
  // A lone set stays only while the pick names it, by the slug its page ended with or one it kept.
  const picked = parsePick(here, pages)
  const named = (p: PageModel, key: string) => picked?.kind === 'set' && picked.page.path === p.path && picked.key === key
  pages = pages.map((p) => ({ ...p, sets: p.sets.filter((s) => !isLone(s) || named(p, s.key)) }))
  session.model = pages
  session.modelKey = key
  pagesModel.value = pages
  model.value = pages
}

const visible = new Set<string>()
let pumping = false
// Still drawing, or still looking for what a set changes (on the canvas root, for whoever measures it).
const busy = ref(false)
const missing = () => {
  const seen = new Set<string>()
  return layout.value.tiles.filter((t) => {
    const k = keyOf(t.cacheId)
    if (cache[k] || seen.has(k)) return false
    seen.add(k)
    return true
  })
}
async function pump() {
  if (pumping || !model.value) return
  pumping = true
  busy.value = true
  try {
    while (alive) {
      const todo = missing()
      const t = todo.find((x) => visible.has(x.id)) ?? todo[0]
      // Every tile drawn: a set that looks the same in its own box settles what it changes (settleZoom), and the view
      // may have changed meanwhile.
      if (!t && (await settleZoom())) continue
      if (!t) break
      const k = keyOf(t.cacheId)
      // A set no page drew as the canvas opened: first where it draws under this lens (hosts.ts), and its tiles follow.
      // Drawn nowhere, its tiles say it needs its page. A lens that changes meanwhile looks again.
      const set = t.setKey ? setOf(t.path, t.setKey) : undefined
      const hidden = set?.hidden
      if (hidden && !hidden.how) {
        const lensAt = lensStr.value
        const found = await drawHidden(t.path, set!, render, now, (path) => cache[keyOf(`${path}|default`)])
        if (found !== 'closed' && lensStr.value === lensAt) settled[settledKey(t.path, set!.key)] = found
        continue
      }
      if (hidden?.how?.stuck) {
        cache[k] = needsPage(hidden.reached)
        continue
      }
      // A state tile (one option's states) grows to the set's full content height.
      const snap = await runJob(t.at ?? t.path, makeSandbox(t), t.setRef ?? null, !!t.setOption)
      if (!alive) return
      cache[k] = snap
      await idle()
    }
  } finally {
    pumping = false
    busy.value = false
  }
}
const onNear = (id: string, near: boolean) => {
  if (near) {
    visible.add(id)
    pump()
  } else visible.delete(id)
}

const drawKeys = computed(() => [...new Set(layout.value.tiles.map((t) => keyOf(t.cacheId)))])
const total = computed(() => drawKeys.value.length)
const drawn = computed(() => drawKeys.value.filter((k) => cache[k]).length)
const drawing = computed(() => !!model.value && drawn.value < total.value)

watch([() => layout.value.tiles.length, lensStr, pickValue], () => pump())

// ---- Live tile
const liveId = ref<string | null>(null)
const liveTile = computed(() => layout.value.tiles.find((t) => t.id === liveId.value) ?? null)
// One sandbox per live tile, made when it goes live. The layout is rebuilt each time a live tile reports its size, which
// gives the same tile a new object; a sandbox remade from that would leave the frame's sets registered in the old one.
const liveSandbox = shallowRef<Sandbox>()
watch(
  () => liveTile.value?.id,
  () => (liveSandbox.value = liveTile.value ? makeSandbox(liveTile.value, true) : undefined),
  { immediate: true },
)
watch([lensStr, () => pickValue.value], () => (liveId.value = null))

// ---- A set drawn as a tree: its connectors. The path from the focused tile (else the live one) up to its top-level
// option is lit, drawn last so it sits on top; the rest stay quiet. 1.5px on screen at any zoom, ends that follow it.
const focusId = ref<string | null>(null)
function onFocusIn(e: FocusEvent) {
  const el = e.target as HTMLElement
  focusId.value = el.matches?.('[data-tile]:focus-visible') ? (el.closest<HTMLElement>('[data-tile-id]')?.dataset.tileId ?? null) : null
}
const litIds = computed(() => {
  const byId = new Map(layout.value.tiles.map((t) => [t.id, t]))
  const out = new Set<string>()
  const start = focusId.value ?? liveId.value
  for (let t = start ? byId.get(start) : undefined; t && !out.has(t.id); t = t.parent ? byId.get(t.parent) : undefined) out.add(t.id)
  return out
})
const lines = computed(() => {
  const drawn = layout.value.lines.map((l) => ({ child: l.child, parent: l.parent, d: linePath(l, view.z, ls.value), lit: litIds.value.has(l.child) }))
  return [...drawn.filter((l) => !l.lit), ...drawn.filter((l) => l.lit)]
})
// The shell hears which tile is live: Delete on the keyboard acts on it.
watch(liveId, (id) => (bridge.live = id ?? ''), { immediate: true })
// Clicking a tile is looking at it: its New badge goes at once. The others keep theirs for the visit (badges.ts).
watch(liveId, (id) => {
  const option = id ? layout.value.tiles.find((t) => t.id === id)?.option : undefined
  if (option) forget(option)
})
// A write that reloaded the page (Make default, Keep only this, Undo) leaves the option it landed on ringed once it is drawn.
// Only once its own frame has measured it: until then the live tile shows the slice the default option measured, which on
// another option is the wrong part of the page.
const landedTile = computed(() => {
  const l = landed.value
  const t = l && layout.value.tiles.find((x) => x.kind === 'set' && x.setName === l.set && x.option === l.option)
  return t && cache[keyOf(t.cacheId)] ? t : null
})
watch(
  [landedTile, pickValue],
  () => {
    const t = landedTile.value
    if (!t) return
    liveId.value = t.id
    landed.value = null
  },
  { immediate: true },
)

// ---- One option's component states: the tile menu's States opens them, ← and the set crumb go back up.
function openStates(t: TileBox) {
  const page = model.value?.find((p) => p.path === t.path)
  if (!page || !t.setKey || !t.option) return
  // A new history entry, so the browser's Back goes up one level.
  router.push({ query: { ...route.query, canvas: `opt:${page.slug}/${t.setKey}/${t.option}` } })
}
function goUp() {
  const target = setViewValue.value
  if (!target) return
  // Reached by States from that set: step back through history, so Back and Forward still mean something.
  if (decodeURIComponent(String(history.state?.back ?? '')).includes(`canvas=${target}`)) router.back()
  else router.replace({ query: { ...route.query, canvas: target } })
}

// Nothing declared for the option: the view is one line and a way to ask the agent for it, both the Viewer shell's
// (it holds the notes). It is told the option's own tile of its set, where the Note tool would put that note.
const emptyView = computed(() => !!optView.value && Array.isArray(statesOfOption(optView.value.cacheId)) && !layout.value.tiles.length)
const optSpot = computed<TileSpot | null>(() => {
  const v = optView.value
  const tile = { kind: 'set' as const, view: setViewValue.value, page: v?.page.title ?? '', group: v?.set.label ?? '', groupKey: v?.set.key ?? '', option: v?.opt.value ?? '', optionLabel: v?.opt.label ?? '' }
  return v ? { route: v.page.path, tile } : null
})
watch(
  [emptyView, optSpot],
  ([empty, spot]) => {
    const v = optView.value
    bridge.empty = empty && spot && v ? { spot, set: v.set.label, option: v.opt.label, file: v.set.file ?? '' } : null
  },
  { immediate: true },
)

async function openPage(t: TileBox) {
  nav.pushed = false
  // The set as its tiles drew it, read before the demo value below changes the lens: under the new lens, nothing is found
  // yet.
  const listed = t.setKey ? setOf(t.path, t.setKey) : undefined
  // The demo value the tile drew under goes first: a prototype may move to its own landing page as the person it views as
  // changes, and the page then opens over that.
  const demo = t.setKey ? demoOfSet(t.path, t.setKey) : null
  if (demo && stateValues[demo.id] !== demo.value) {
    stateValues[demo.id] = demo.value
    await nextFrames(2)
  }
  // A new history entry on top of the canvas, so Back returns to it. The picks are set once it has landed,
  // so nothing rewrites the URL while the navigation is pending.
  router.push({ path: t.at ?? t.path }).then(() => {
    if (t.kind === 'state') stateValues[idOf(t.path, t.stateKey!)] = t.option!
    // The set's copy in a dialog over that page follows the same pick.
    const set = { path: listed?.scope ?? t.path, key: listed?.drawn.key ?? t.setKey!, file: t.setFile, name: t.setName }
    if (t.kind === 'set') pickSet(router.currentRoute.value, set, t.option!)
    if (t.setOption) pickSet(router.currentRoute.value, set, t.setOption)
    mirrorStates(router)
    mirrorSets(router)
  })
}

// ---- View: fit when the pick, the window or the panel changes (or the layout settles and nobody has moved).
const viewKey = computed(() => `${pickValue.value}|${vpSize.value.w}x${vpSize.value.h}|${phone.value}`)
function applyFit() {
  Object.assign(view, layout.value.fit)
  pz.flags.touched = false
}
watch(
  [viewKey, () => layout.value.sig],
  ([k], old) => {
    if (!layout.value.tiles.length) return
    if (!old || k !== old[0] || !pz.flags.touched) applyFit()
  },
  { immediate: true, flush: 'post' },
)

// Dot spacing follows the zoom; zoomed out it keeps doubling (never under 14px on screen) so the dots don't bunch up.
const dot = computed(() => {
  let d = 20 * view.z
  while (d < 14) d *= 2
  return d
})
// The dots read about 1.1:1 against the canvas in light and dark alike: measure the theme and thin them out.
const dotMix = ref(100)
function measureDots() {
  if (!root.value) return
  const cv = document.createElement('canvas')
  cv.width = cv.height = 1
  const g = cv.getContext('2d', { willReadFrequently: true })
  if (!g) return
  const lum = (css: string) => {
    g.clearRect(0, 0, 1, 1)
    g.fillStyle = '#000'
    g.fillStyle = css
    g.fillRect(0, 0, 1, 1)
    const [r, gg, b] = [...g.getImageData(0, 0, 1, 1).data].map((v) => {
      const s = v / 255
      return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4
    })
    return 0.2126 * r + 0.7152 * gg + 0.0722 * b
  }
  const probe = document.createElement('div')
  probe.className = 'bg-surface-gray-3'
  root.value.appendChild(probe)
  const dotL = lum(getComputedStyle(probe).backgroundColor)
  probe.remove()
  const bgL = lum(getComputedStyle(root.value).backgroundColor)
  const ratio = (Math.max(dotL, bgL) + 0.05) / (Math.min(dotL, bgL) + 0.05)
  dotMix.value = Math.round(Math.min(1, 0.1 / Math.max(ratio - 1, 0.01)) * 100)
}
const pct = computed(() => Math.round(view.z * 100))
// The zoom menu is the shell's (runtime/shell/ZoomMenu.vue), drawn over its panel: the % asks for it at its box.
function askZoom(e: MouseEvent) {
  const r = (e.currentTarget as HTMLElement).getBoundingClientRect()
  bridge.zoomMenu?.({ x: r.left, y: r.top, w: r.width, h: r.height }, !e.detail)
}

// ---- Keys, scroll lock, focus
// A page menu or dialog is open. What the canvas draws itself (its tiles, a frame drawing one) does not count, but a
// dialog the person opened in the live tile does: only one the tile holds open stays.
// Escape asks of menus and dialogs; Delete of any layer (a popover, a list) too.
const layerOpen = (of = '.menu-content, [role="dialog"]') =>
  [...document.querySelectorAll(of)].some((el) =>
    el.closest('[data-live]') ? !heldOpen(el) : !el.closest('[data-sketch-ui="canvas"], [data-sketch-ui="canvas-frame"]'),
  )
const ANY_LAYER = '.menu-content, [role="dialog"], [role="menu"], [role="listbox"], [data-dismissable-layer]'
useEventListener(document, 'keydown', (e: KeyboardEvent) => {
  if (e.key === 'Escape') {
    // A tool picking tiles takes its own Escape: it closes its box, then puts the tool down.
    if (e.defaultPrevented || bridge.tool) return
    // A page menu or dialog takes Escape first.
    if (bridge.showOpen || layerOpen()) return
    if (liveId.value) liveId.value = null
    else if (optView.value) goUp()
    else closeCanvas(router)
    return
  }
  const t = e.target as HTMLElement
  if (t.closest?.('input, textarea, select, [contenteditable="true"]') || e.metaKey || e.ctrlKey || e.altKey) return
  // Delete on the live tile: the shell asks whether to delete its option, and only it decides who may. Not while the
  // person types, holds a modifier or a tool, or a menu, dialog or popover is open.
  if ((e.key === 'Delete' || e.key === 'Backspace') && liveId.value) {
    if (e.defaultPrevented || e.repeat || e.isComposing || e.shiftKey || t.isContentEditable || bridge.tool || bridge.showOpen || bridge.zoomOpen || bridge.menuTile || layerOpen(ANY_LAYER)) return
    e.preventDefault()
    bridge.deleteTile?.(liveId.value)
    return
  }
  if (liveId.value && t.closest?.('[data-live]')) return
  if (e.key === '+' || e.key === '=') pz.zoomBy(STEP)
  else if (e.key === '-') pz.zoomBy(1 / STEP)
  else if (e.code === 'Digit1' && e.shiftKey) applyFit()
  else if (e.code === 'Digit0' && e.shiftKey) pz.zoomTo(1)
  else if (e.code === 'Digit2' && e.shiftKey) zoomSelection()
})

// Zoom to selection: the live tile, with 48px around it. With no live tile there is nothing to do.
function zoomSelection() {
  const t = layout.value.tiles.find((x) => x.id === liveId.value)
  if (t) pz.fitBox(t, 48)
}
// The step the keys and buttons zoom by.
const STEP = 1.25
// ⌘ or Ctrl with = or − zooms the canvas, not the page: heard first (capture), whatever has the focus, and cancelled.
const modZoom = (e: KeyboardEvent) => (e.metaKey || e.ctrlKey ? zoomOfKey(e) : null)
// Space and Z are tools only while nothing is typed: not in a field, not with the focus inside the live tile, not over an
// open menu or dialog, and never with ⌘ or Ctrl (⌘Z is undo).
const toolKeyFree = (e: KeyboardEvent) => {
  const t = e.target as HTMLElement | null
  return !(e.metaKey || e.ctrlKey || e.isComposing || t?.closest?.('input, textarea, select, [contenteditable]:not([contenteditable="false"])') || t?.isContentEditable || (liveId.value && t?.closest?.('[data-live]')) || layerOpen(ANY_LAYER))
}
// A focused control takes Space itself (its click comes on release), so only its release is held back, and only when this
// press panned.
const takesSpace = (t: HTMLElement | null) => !!t?.closest?.('button, a[href], summary, [role="button"], [role="menuitem"], [role="option"], [role="tab"], [role="checkbox"], [role="switch"]')
useEventListener(
  document,
  'keydown',
  (e: KeyboardEvent) => {
    const to = modZoom(e)
    if (to === 'in' || to === 'out') {
      e.preventDefault()
      e.stopPropagation()
      pz.zoomBy(to === 'in' ? STEP : 1 / STEP)
      return
    }
    pz.tool.alt = e.altKey
    if (e.code === 'Space' && toolKeyFree(e)) {
      if (!pz.tool.space) pz.tool.used = false
      pz.tool.space = true
      if (!takesSpace(e.target as HTMLElement)) e.preventDefault()
    } else if (e.code === 'KeyZ' && !e.shiftKey && toolKeyFree(e)) pz.tool.z = true
  },
  { capture: true },
)
useEventListener(
  document,
  'keyup',
  (e: KeyboardEvent) => {
    pz.tool.alt = e.altKey
    if (e.code === 'KeyZ') pz.tool.z = false
    if (e.code !== 'Space') return
    pz.tool.space = false
    // This hold panned: its release is not a click on the focused button.
    if (pz.tool.used) {
      pz.tool.used = false
      e.preventDefault()
    }
  },
  { capture: true },
)
useEventListener(window, 'blur', () => Object.assign(pz.tool, { space: false, z: false, alt: false, used: false }))
// The shell's keys, when it has the focus.
const hold = (k: { space: boolean; z: boolean; alt: boolean }) => Object.assign(pz.tool, k)

let detach = () => {}
let themeWatch: MutationObserver | null = null
const prevOverflow = document.body.style.overflow
onMounted(() => {
  bridge.open = true
  bridge.reveal = reveal
  // The shell's tile menu (Viewer shell): Open page on the tile it was opened for.
  bridge.openTile = (id) => {
    const t = layout.value.tiles.find((x) => x.id === id)
    if (t) openPage(t)
  }
  bridge.statesTile = (id) => {
    const t = layout.value.tiles.find((x) => x.id === id)
    if (t) openStates(t)
  }
  bridge.zoomTo = (to) =>
    to === 'fit' ? applyFit() : to === 'in' ? pz.zoomBy(STEP) : to === 'out' ? pz.zoomBy(1 / STEP) : to === 'selection' ? zoomSelection() : pz.zoomTo(Number(to))
  bridge.held = hold
  document.body.style.overflow = 'hidden'
  if (vp.value) detach = pz.attach(vp.value)
  root.value?.focus()
  measureDots()
  themeWatch = new MutationObserver(measureDots)
  themeWatch.observe(document.documentElement, { attributes: true })
  discover().then(() => pump())
})
onBeforeUnmount(() => {
  landed.value = null
  bridge.open = false
  bridge.live = ''
  bridge.reveal = null
  bridge.openTile = null
  bridge.statesTile = null
  bridge.zoomTo = null
  bridge.held = null
  bridge.pills = []
  bridge.empty = null
  bridge.model = null
  bridge.tiles = []
  bridge.corner = 0
  document.documentElement.style.removeProperty('--sketch-panel-w')
  bridge.view = ''
  bridge.pan = { x: 0, y: 0 }
  bridge.items = []
  alive = false
  pending?.(errorSnap('Closed'))
  detach()
  themeWatch?.disconnect()
  document.body.style.overflow = prevOverflow
  const opener = nav.opener
  nav.pushed = false
  setTimeout(() => opener?.focus?.(), 0)
})

function onViewportClick(e: MouseEvent) {
  if (pz.moved()) return
  // The clicked element may already be gone (an error box is replaced by the live render), so look at the path.
  const path = e.composedPath() as HTMLElement[]
  if (path.some((n) => n.hasAttribute?.('data-tile') || n.hasAttribute?.('data-live'))) return
  liveId.value = null
  if (bridge.tool) bridge.onEmptyClick?.()
}
function activate(t: TileBox, e?: MouseEvent | KeyboardEvent) {
  const tool = bridge.tool
  if (!tool || !e) {
    // A tile of a hidden set before its search finds where it draws, or one drawn nowhere, has no frame to go live in.
    const hidden = t.setKey ? setOf(t.path, t.setKey)?.hidden : undefined
    if (hidden && (!hidden.how || hidden.how.stuck || !cache[keyOf(t.cacheId)])) return
    liveId.value = t.id
    return
  }
  // Comment or Note: a click drops a pin on the tile, where the pointer is as a fraction of the tile. The agent also
  // finds the element under it in the tile's drawing.
  if (pz.moved() || !bridge.pick) return
  const spot = spotOf(t, pickValue.value)
  if (!spot) return
  const r = (e.currentTarget as HTMLElement).getBoundingClientRect()
  const pointer = e instanceof MouseEvent && e.detail > 0
  const x = pointer ? e.clientX : r.left + r.width / 2
  const y = pointer ? e.clientY : r.top + r.height / 2
  const clamp01 = (n: number) => Math.min(1, Math.max(0, n))
  bridge.pick({ ...spot, fx: clamp01((x - r.left) / (r.width || 1)), fy: clamp01((y - r.top) / (r.height || 1)), x, y } satisfies TileHit, e.currentTarget as HTMLElement)
}

// ---- Comments and notes: what the toolbar asks of the canvas
const until = (ok: () => boolean, ms = 4000) =>
  new Promise<boolean>((resolve) => {
    const t0 = Date.now()
    const tick = () => (ok() ? resolve(true) : Date.now() - t0 > ms ? resolve(false) : setTimeout(tick, 50))
    tick()
  })
const tileBox = (spot: TileSpot) => findTile(layout.value.tiles, spot, pickValue.value)
function pointOf(spot: TileSpot, at: { fx: number; fy: number }) {
  const t = tileBox(spot)
  const el = t ? [...(root.value?.querySelectorAll<HTMLElement>('[data-tile-id]') ?? [])].find((n) => n.dataset.tileId === t.id) : null
  if (!el) return null
  const r = el.getBoundingClientRect()
  return { x: r.left + at.fx * r.width, y: r.top + at.fy * r.height }
}
// The view a tile can be found in: its set, else the view it was pinned in, else its page.
function viewFor(pinned: TileSpot): string {
  const pages = model.value ?? []
  const spot = spotOn(pagesOf(pages) ?? [], pinned)
  const page = pages.find((p) => p.path === spot.route)
  if (spot.tile.kind === 'set' && page) return `set:${page.slug}/${spot.tile.groupKey}`
  if (spot.tile.view && parsePick(spot.tile.view, pages)) return spot.tile.view
  return `page:${spot.route}`
}
// Bring a tile into view and give the screen point of a spot on it. Null when the canvas no longer has the tile.
async function reveal(spot: TileSpot, at = { fx: 0.5, fy: 0.5 }) {
  if (!(await until(() => !!model.value))) return null
  if (tileExists(pagesOf(model.value), spot) === false) return null
  if (!tileBox(spot)) {
    const v = viewFor(spot)
    if (v !== pickValue.value) router.replace({ query: { ...route.query, canvas: v } })
    if (!(await until(() => !!tileBox(spot)))) return null
  }
  const t = tileBox(spot)!
  // The tile in the middle of what the panel leaves open; a tile bigger than that is centred on the spot instead.
  const { w, h } = vpSize.value
  const fits = t.w * view.z <= w && t.h * view.z <= h
  const cx = fits ? t.x + t.w / 2 : t.x + at.fx * t.w
  const cy = fits ? t.y + t.h / 2 : t.y + at.fy * t.h
  view.x = w / 2 - cx * view.z
  view.y = h / 2 - cy * view.z
  pz.flags.touched = true
  await nextFrames(2)
  return pointOf(spot, at)
}

watch(pickValue, (v) => (bridge.view = v), { immediate: true })
watch(() => view.z, (z) => (bridge.zoom = z), { immediate: true })
watch(() => [view.x, view.y], ([x, y]) => (bridge.pan = { x, y }), { immediate: true })
watch(items, (i) => (bridge.items = i), { immediate: true })
watch(model, (m) => (bridge.model = m), { immediate: true })
watch(phone, (p) => (bridge.phone = p), { immediate: true })
watch(() => layout.value.tiles, (t) => (bridge.tiles = t), { immediate: true })
watch(
  panelShown,
  (open) => {
    // Toasts stand left of the panel (toasts.ts): it is 12px off the right edge and PANEL_W - 24 wide.
    placeToasts()
    if (open) document.documentElement.style.setProperty('--sketch-panel-w', `${PANEL_W - 12}px`)
    else document.documentElement.style.removeProperty('--sketch-panel-w')
  },
  { immediate: true },
)
// A tool in hand means clicks on tiles are for pins, not for opening a tile live.
watch(
  () => bridge.tool,
  (tool) => tool && (liveId.value = null),
)
</script>

<template>
  <div
    ref="root"
    data-sketch-ui="canvas"
    role="dialog"
    aria-modal="true"
    aria-label="Canvas"
    :data-canvas-busy="busy ? '' : undefined"
    tabindex="-1"
    class="fixed inset-0 z-[60] flex flex-col bg-surface-gray-1 outline-none"
  >
    <div class="relative min-h-0 flex-1">
      <div
        ref="vp"
        class="absolute inset-y-0 left-0 cursor-grab touch-none overflow-hidden"
        :style="{
          right: '0',
          cursor: cursor || undefined,
          '--z': view.z,
          '--inv': 1 / view.z,
          '--ls': ls,
          backgroundImage: `radial-gradient(circle, color-mix(in srgb, var(--surface-gray-3) ${dotMix}%, transparent) 1px, transparent 1.5px)`,
          backgroundSize: `${dot}px ${dot}px`,
          backgroundPosition: `${view.x}px ${view.y}px`,
        }"
        @click="onViewportClick"
      >
        <div
          class="absolute left-0 top-0 origin-top-left"
          :style="{ transform: `translate(${view.x}px, ${view.y}px) scale(${view.z})` }"
          @focusin="onFocusIn"
          @focusout="focusId = null"
        >
          <svg
            v-if="lines.length"
            data-canvas-lines
            aria-hidden="true"
            class="pointer-events-none absolute left-0 top-0 overflow-visible"
            :width="layout.bounds.w"
            :height="layout.bounds.h"
            fill="none"
          >
            <path
              v-for="l in lines"
              :key="l.child"
              :d="l.d"
              :data-child="l.child"
              :data-parent="l.parent"
              :data-lit="l.lit ? '' : undefined"
              stroke-width="1.5"
              stroke-linecap="round"
              vector-effect="non-scaling-stroke"
              :style="{ stroke: l.lit ? 'var(--outline-gray-9)' : 'var(--outline-gray-3)' }"
            />
          </svg>
          <Tile
            v-for="t in layout.tiles"
            :key="t.id"
            :tile="t"
            :snap="cache[keyOf(t.cacheId)]"
            :live="liveId === t.id"
            :sandbox="liveId === t.id ? liveSandbox : undefined"
            :app="app"
            :win="win"
            @activate="(e) => activate(t, e)"
            @near="(n: boolean) => onNear(t.id, n)"
            @resize="(size) => onResize(t, size)"
            @open-page="openPage(t)"
          />
          <!-- The headings over the sections of tiles, laid out at 1x and scaled like the captions. -->
          <div
            v-for="h in layout.heads"
            :key="h.text"
            role="heading"
            aria-level="2"
            class="pointer-events-none absolute origin-top-left select-none truncate"
            :class="h.small ? 'text-p-sm text-ink-gray-5' : 'text-base font-medium text-ink-gray-8'"
            :style="{ left: h.x + 'px', top: h.y + 'px', width: `calc(${layout.bounds.w}px / var(--ls))`, transform: 'scale(var(--ls))', lineHeight: '24px' }"
          >
            {{ h.text }}
          </div>
        </div>

        <!-- Space or Z held: the pointer is the canvas's over the tiles too, so its cursor shows and no tile hears the press. -->
        <div v-if="pz.tool.space || pz.tool.z" data-canvas-tool class="absolute inset-0 z-[9]" :style="{ cursor: cursor }" />
        <!-- Z dragged: the box to zoom to. -->
        <div
          v-if="marquee"
          data-canvas-marquee
          class="pointer-events-none absolute z-[9] border border-outline-blue-7"
          :style="{ left: marquee.x + 'px', top: marquee.y + 'px', width: marquee.w + 'px', height: marquee.h + 'px' }"
        >
          <span class="absolute inset-0 bg-surface-blue-7 opacity-[0.06]" />
        </div>

        <div v-if="nothing" data-ui class="absolute inset-0 flex items-center justify-center text-center">
          <p class="text-base text-ink-gray-7">Nothing to show yet. Add a state or a variant set to a page.</p>
        </div>
      </div>

      <!-- Top left: the way back, and what the canvas shows. On a phone the name opens the Show list. It sits above the
           tiles, and the shell's pins go under it (`bridge.pills`). -->
      <div
        ref="titlePill"
        data-ui
        data-canvas-title
        class="absolute left-3 top-3 z-10 flex min-w-0 items-center gap-1 rounded-5 border border-outline-gray-2 bg-surface-elevation-2 p-1.5 shadow-lg"
        :style="{ maxWidth: `calc(100% - ${panelShown ? PANEL_W + 12 : 24}px)` }"
      >
        <Tooltip text="Back (Esc)">
          <Button class="shrink-0" variant="ghost" icon="lucide-arrow-left" aria-label="Back" @click="optView ? goUp() : closeCanvas(router)" />
        </Tooltip>
        <!-- One option's states: "Supplier card › Compact › States". The set goes back up; on a phone only the option
             and what it shows. -->
        <div v-if="optView" data-canvas-crumbs class="flex min-w-0 items-center gap-1 pl-1 pr-2 text-base">
          <template v-if="!phone">
            <button type="button" class="min-w-0 truncate text-ink-gray-5 hover:text-ink-gray-8" :title="optView.set.label" @click="goUp">{{ optView.set.label }}</button>
            <span class="lucide-chevron-right size-3.5 shrink-0 text-ink-gray-4" aria-hidden="true" />
          </template>
          <span class="min-w-0 truncate text-ink-gray-8" :title="optView.opt.label">{{ optView.opt.label }}</span>
          <span class="lucide-chevron-right size-3.5 shrink-0 text-ink-gray-4" aria-hidden="true" />
          <span class="shrink-0 text-ink-gray-8">States</span>
        </div>
        <div
          v-else-if="phone"
          class="min-w-0"
          aria-haspopup="dialog"
          :aria-expanded="bridge.showOpen"
          :data-state="bridge.showOpen ? 'open' : 'closed'"
          @pointerdown="showWasOpen = bridge.showOpen"
          @click="askShow"
        >
          <Button variant="ghost" class="w-full max-w-full justify-start" aria-label="Show on the canvas">
            <span class="flex w-full min-w-0 items-center gap-1.5">
              <span class="truncate text-ink-gray-8">{{ triggerLabel }}</span>
              <span v-if="countText" class="shrink-0 text-p-sm text-ink-gray-5">{{ countText }}</span>
              <span v-if="demoLabel" data-canvas-demo class="min-w-0 truncate text-p-sm text-ink-gray-5">· {{ demoLabel }}</span>
              <span class="lucide-chevron-down size-3.5 shrink-0 text-ink-gray-5" aria-hidden="true" />
            </span>
          </Button>
        </div>
        <div v-else class="flex min-w-0 items-center gap-1.5 pl-1 pr-2">
          <span class="truncate text-base text-ink-gray-8">{{ triggerLabel }}</span>
          <span v-if="countText" class="shrink-0 text-p-sm text-ink-gray-5">{{ countText }}</span>
          <span v-if="demoLabel" data-canvas-demo class="min-w-0 truncate text-p-sm text-ink-gray-5">· {{ demoLabel }}</span>
          <span v-if="drawing" class="shrink-0 pl-1.5 text-p-sm tabular-nums text-ink-gray-5">Drawing {{ drawn }} of {{ total }}</span>
        </div>
      </div>

      <!-- Bottom right: zoom, left of the panel when it is open. Title and zoom match the notes toolbar's surface. -->
      <div
        ref="zoomPill"
        data-ui
        data-canvas-zoom
        class="absolute bottom-3 z-10 flex items-center rounded-5 border border-outline-gray-2 bg-surface-elevation-2 p-1.5 shadow-lg"
        :style="{ right: `${panelShown ? PANEL_W : 12}px` }"
      >
        <Button variant="ghost" icon="lucide-minus" aria-label="Zoom out" :disabled="atMin" @click="pz.zoomBy(1 / STEP)" />
        <Button
          variant="ghost"
          class="w-14 text-p-sm tabular-nums"
          aria-label="Zoom"
          aria-haspopup="menu"
          :aria-expanded="bridge.zoomOpen"
          :data-state="bridge.zoomOpen ? 'open' : 'closed'"
          @click="askZoom"
          >{{ pct }}%</Button
        >
        <Button variant="ghost" icon="lucide-plus" aria-label="Zoom in" @click="pz.zoomBy(STEP)" />
      </div>
    </div>
  </div>

  <Frame
    v-if="job"
    :key="job.n"
    mode="offscreen"
    :app="app"
    :path="job.path"
    :w="win.w"
    :h="win.h"
    :sandbox="job.sandbox"
    :target-ref="job.targetRef"
    :grow="job.grow"
    @ready="onReady"
    @error="onError"
  />
</template>
