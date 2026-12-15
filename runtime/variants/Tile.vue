<script setup lang="ts">
// One tile: the drawing in a box, a caption under it. The drawing is a snapshot (static DOM, only while near the view),
// a gray box while undrawn, an error box, a note that its set needs its page, or a live render. Sizes that stay on
// screen at any zoom use `--ls`, so zooming only scales the layout.
import { computed, nextTick, ref, watch } from 'vue'
import { useIntersectionObserver } from '@vueuse/core'
import { Avatar, Badge, Button, Tooltip } from 'frappe-ui'
import { avatarTheme } from '../shared/avatarTheme'
import { bridge } from './bridge'
import { isNew } from './badges'
import { people, personName, shortName } from './extras'
import Frame from './Frame.vue'
import { MARGIN } from './layout'
import { restoreScrolls } from './snapshot'
import type { Crop, Snap } from './snapshot'
import type { Sandbox } from './state'
import type { TileBox } from './layout'

const props = defineProps<{
  tile: TileBox
  snap?: Snap
  live: boolean
  app: any
  win: { w: number; h: number }
  sandbox?: Sandbox
}>()
// `resize`: the live tile's set changed size (something expanded, a state switched), so the grid can follow it.
const emit = defineEmits<{
  activate: [e: MouseEvent | KeyboardEvent]
  'open-page': []
  near: [near: boolean]
  resize: [size: { w: number; h: number; card?: string } | null]
}>()


// The labels are as wide as the tile on screen, but never under 160px: a long name on a narrow tile runs on into the gap
// rather than clip to a few letters. In a tree, zoomed far out, they stop 40px into the gap, short of the next tile's name.
const LABEL_WIDTH = computed(() =>
  props.tile.tree ? 'max(calc(100% / var(--ls)), min(160px, calc((100% + 40px) / var(--ls))))' : 'max(calc(100% / var(--ls)), 160px)',
)
// How far a name truncates before a badge gives way: about four letters and the ellipsis.
const NAME_FLOOR = '3.5em'
// The tile's width as the labels see it, and the live tile's buttons at its right edge: Open page, and the ⋯ beside it on a
// set's option (the only tile whose menu holds anything: States). The name stops short of them (never under 80px), so only
// a name that is long runs on past the card.
const edge = computed(() => `calc(${props.tile.w}px / var(--ls))`)
const hasMenu = computed(() => props.tile.kind === 'set' && !!props.tile.option)
const buttonsW = computed(() => (hasMenu.value ? 56 : 28))
// A tree's labels can be narrower than 160px, so there the room is taken from the row's own width.
const nameRoom = computed(() => {
  if (!props.live) return '0px'
  return props.tile.tree ? `max(0px, calc(100% - max(${edge.value} - ${buttonsW.value}px, 80px)))` : `calc(max(${edge.value}, 160px) - max(${edge.value} - ${buttonsW.value}px, 80px))`
})

const box = ref<HTMLElement | null>(null)
const snapEl = ref<HTMLElement | null>(null)
const near = ref(false)
useIntersectionObserver(
  box,
  ([e]) => {
    near.value = e.isIntersecting
    emit('near', e.isIntersecting)
  },
  { rootMargin: `${window.innerHeight}px ${window.innerWidth}px` },
)

// A set tile, and a state tile of one option's component states, show the set's own box; the others the whole window.
const isSet = computed(() => !!props.tile.setKey)
// The part of the page this tile shows: the set lifted out of its page (lift.ts), or the whole window. Live, the frame
// reports where the set is each time it moves or resizes.
const liveBox = ref<Crop | null>(null)
// The live frame paints only once it is lifted to its set (Frame `painted`); until then the snapshot stays on show.
const painted = ref(false)
watch(
  () => props.live,
  (live) => {
    if (live) return
    liveBox.value = null
    painted.value = false
    emit('resize', null)
  },
)
function onAnchor(box: Crop | null) {
  liveBox.value = box
  emit('resize', box ? { w: box.w, h: box.h, card: box.card } : null)
}
const rect = computed(() => {
  if (!isSet.value) return { x: 0, y: 0, w: props.win.w, h: props.win.h }
  if (props.tile.zoom) return props.tile.zoom
  if (props.live && liveBox.value) return liveBox.value
  const own = props.snap && !props.snap.error ? props.snap.sets.find((s) => s.id === props.tile.setRef) : null
  return own ?? props.tile.meta ?? { x: 0, y: 0, w: props.tile.w - margin.value * 2, h: props.tile.h - margin.value * 2 }
})
// The live tile's ⋯: its menu (Make default, States, Keep only this, Delete variant) is the Viewer shell's
// (runtime/shell/TileMenu.vue), which knows who is reading and saves over the session. The ⋯ only says where it is.
function askMenu(e: MouseEvent) {
  const r = (e.currentTarget as HTMLElement).getBoundingClientRect()
  bridge.tileMenu?.(props.tile.id, { x: r.left, y: r.top, w: r.width, h: r.height })
}

// A set that draws its own card sits on the canvas as itself: its tile is the card's box, with no surface and no resting
// border. Its shadow bleeds outside the tile, and the hover and live ring follows the card's corners.
const bare = computed(() => props.tile.card !== undefined)
// A tile zoomed to part of its page (zoom.ts) is that part of the page, edge to edge, as a page tile is.
const margin = computed(() => (isSet.value && !bare.value && !props.tile.zoom ? MARGIN : 0))
// The ring's width, in the canvas's own px: 1px on screen at any zoom, and 2px on the live tile, thinning to 1px as the
// canvas zooms out.
const ringWidth = computed(() => `calc(${props.live ? 'clamp(1px, 2px * var(--z), 2px)' : '1px'} * var(--inv))`)
const ring = computed(() => {
  if (!bare.value) return {}
  // Outside the card by its own width.
  const bw = ringWidth.value
  return {
    left: `calc(0px - ${bw})`,
    top: `calc(0px - ${bw})`,
    width: `calc(${rect.value.w}px + 2 * ${bw})`,
    height: `calc(${rect.value.h}px + 2 * ${bw})`,
    borderRadius: props.tile.card,
  }
})
const clip = computed(() => ({ left: margin.value + 'px', top: margin.value + 'px', width: rect.value.w + 'px', height: rect.value.h + 'px' }))
const shift = computed(() => ({ transform: `translate(${-rect.value.x}px, ${-rect.value.y}px)` }))
// The snapshot sits where it was drawn, whatever the live set does meanwhile.
const snapShift = computed(() => {
  if (!isSet.value || !props.snap || props.snap.error || props.tile.zoom) return shift.value
  const own = props.snap.sets.find((s) => s.id === props.tile.setRef) ?? props.tile.meta
  return own ? { transform: `translate(${-own.x}px, ${-own.y}px)` } : shift.value
})

watch(
  [snapEl, () => props.snap],
  () => nextTick(() => snapEl.value && props.snap && restoreScrolls(snapEl.value, props.snap.scrolls)),
  { flush: 'post' },
)
</script>

<template>
  <div class="group/tile absolute" :data-tile-id="tile.id" :style="{ left: tile.x + 'px', top: tile.y + 'px', width: tile.w + 'px', height: tile.h + 'px' }">
    <!-- The labels are laid out at 1x and scaled to their on-screen size (never larger than at the fit zoom), so a row
         wraps by what the eye sees. Above the tile: number, name, Default and New on the left; on the live tile, its ⋯ on
         the right, holding Make default (owner), States, Keep only this, Delete variant, with Open page as its own button beside it. Under it: on a teammate's
         option, their face and "by Arohi" (the owner's own options say nothing there). Other tiles keep that row empty, so tiles line up. -->
    <div
      class="absolute bottom-full left-0 origin-bottom-left text-p-sm"
      :style="{ width: LABEL_WIDTH, transform: 'scale(var(--ls))', paddingBottom: '8px', lineHeight: '1.3' }"
    >
      <div data-tile-row="1" data-ui class="relative flex h-6 min-w-0 items-center gap-1.5 text-ink-gray-5" :style="{ paddingRight: nameRoom }">
        <span v-if="tile.n" class="shrink-0 tabular-nums text-ink-gray-4">{{ tile.n }}</span>
        <!-- The name wins over the badges: it truncates, but only down to about four letters. A badge with no room left
             wraps onto a second line that is cut off, so it is hidden: New first, then Default. The tile's own
             aria-label still says Default. -->
        <span class="flex h-6 min-w-0 flex-1 flex-wrap content-start items-center gap-x-1.5 overflow-hidden">
          <span data-tile-name class="h-6 truncate leading-6" :style="{ flex: `1 1 ${NAME_FLOOR}`, maxWidth: 'max-content' }" :title="tile.caption">{{ tile.caption }}</span>
          <Badge v-if="tile.isDefault" class="shrink-0" label="Default" theme="gray" variant="subtle" size="sm" />
          <Badge v-if="tile.author && tile.option && isNew(tile.option)" class="shrink-0" label="New" theme="blue" variant="subtle" size="sm" />
        </span>
        <div v-if="live" class="absolute top-1/2 flex shrink-0 items-center gap-1" :style="{ left: `calc(${edge} + 6px)`, transform: 'translate(-100%, -50%)' }">
          <Tooltip text="Open page">
            <Button variant="ghost" size="xs" icon="lucide-arrow-up-right" aria-label="Open page" @click.stop="emit('open-page')" />
          </Tooltip>
          <Button
            v-if="hasMenu"
            variant="ghost"
            size="xs"
            icon="lucide-ellipsis"
            :loading="bridge.busyTile === tile.id"
            :data-state="bridge.menuTile === tile.id ? 'open' : 'closed'"
            :aria-expanded="bridge.menuTile === tile.id"
            aria-label="Actions for this variant"
            aria-haspopup="menu"
            @click.stop="askMenu"
          />
        </div>
      </div>
    </div>
    <div
      class="absolute left-0 top-full origin-top-left text-p-sm"
      :style="{ width: LABEL_WIDTH, transform: 'scale(var(--ls))', paddingTop: '8px', lineHeight: '1.3' }"
    >
      <div data-tile-row="2" class="flex h-6 min-w-0 items-center gap-1">
        <span v-if="tile.author" class="flex min-w-0 items-center gap-1 text-p-sm text-ink-gray-5">
          <Avatar class="shrink-0" size="xs" :theme="avatarTheme(tile.author)" :image="people[tile.author]?.image || undefined" :label="personName(tile.author)" />
          <span class="truncate">by {{ shortName(tile.author) }}</span>
        </span>
      </div>
    </div>

    <div
      ref="box"
      data-tile
      role="button"
      tabindex="0"
      :aria-label="`${tile.pageTitle} · ${tile.opt ?? tile.caption}${tile.isDefault ? ' (default)' : ''}${tile.parentLabel ? `, branch of ${tile.parentLabel}` : ''}, ${bridge.tool === 'comment' ? 'add a comment' : bridge.tool === 'note' ? 'add a note' : 'open live'}`"
      :data-tile-card="bare ? '' : undefined"
      class="group relative h-full w-full"
      :class="[bridge.tool ? 'cursor-crosshair' : 'cursor-pointer', bare ? '' : 'overflow-hidden rounded-4 bg-surface-base']"
      :style="bare ? undefined : { contentVisibility: 'auto', containIntrinsicSize: `${tile.w}px ${tile.h}px` }"
      @click="emit('activate', $event)"
      @keydown.enter.self="emit('activate', $event)"
    >
      <!-- The ring is a counter-scaled border, so it stays visible when zoomed out. It means live, and thins to 1px as the tile shrinks. A set that draws its own
           card has none until hovered or live. -->
      <div
        class="pointer-events-none absolute z-10 border-solid"
        :class="[
          bare ? '' : 'inset-0 rounded-4',
          live ? 'border-outline-gray-9' : bare ? 'border-transparent group-hover:border-outline-gray-4' : 'border-outline-gray-2 group-hover:border-outline-gray-4',
        ]"
        :style="{ borderWidth: ringWidth, ...ring }"
        aria-hidden="true"
      />
      <!-- Only the set's own box shows; the rest of the tile is the tile background. A card's shadow spills past its box, so
           the drawing's own box is empty (size-0): the rest of the page, hidden, must not catch the pointer over the next tile. -->
      <div class="absolute" :class="bare ? '' : 'overflow-hidden'" :style="clip">
        <!-- The snapshot stays in place under a live frame, unseen once the frame paints, so handing the tile back shows the
             very same drawing: rebuilt, it would replay its opening animations. Opacity, as the lift's shown parts override
             visibility. -->
        <div
          v-if="snap && !snap.error && !snap.needsPage && near"
          class="absolute left-0 top-0 size-0"
          :style="{ ...snapShift, opacity: live && sandbox && painted ? 0 : undefined }"
        >
          <div
            ref="snapEl"
            data-tile-drawing
            inert
            class="pointer-events-none"
            :data-sketch-lift="snap.lifted && !tile.zoom ? '' : undefined"
            :style="{ width: win.w + 'px', height: win.h + 'px' }"
            v-html="snap.html"
          />
        </div>
        <div
          v-if="live && sandbox"
          data-live
          class="absolute left-0 top-0 size-0 cursor-auto"
          :style="{ ...shift, opacity: painted ? undefined : 0, pointerEvents: painted ? undefined : 'none' }"
        >
          <Frame mode="live" :app="app" :path="tile.at ?? tile.path" :w="win.w" :h="win.h" :sandbox="sandbox" :target-ref="tile.setRef" :zoomed="!!tile.zoom" :grow="!!tile.setOption" @anchor="onAnchor" @painted="painted = true" />
        </div>
      </div>
      <template v-if="!(live && sandbox)">
        <div v-if="!snap" class="absolute inset-0 bg-surface-gray-2" />
        <div v-else-if="snap.needsPage" class="absolute inset-0 flex items-center justify-center bg-surface-gray-1">
          <div
            class="flex flex-col items-center gap-2 px-2 text-center"
            :style="{ width: 'calc(100% * var(--z))', transform: 'scale(var(--inv))' }"
          >
            <span class="text-sm text-ink-gray-6">This switcher needs its page to show</span>
            <Button v-if="snap.needsPage.known" size="sm" label="Open page" @click.stop="emit('open-page')" />
          </div>
        </div>
        <div v-else-if="snap.error" class="absolute inset-0 flex items-center justify-center bg-surface-gray-2">
          <div
            class="flex flex-col items-center gap-1 px-2 text-center"
            :style="{ width: 'calc(100% * var(--z))', transform: 'scale(var(--inv))' }"
          >
            <span class="lucide-triangle-alert size-4 text-ink-gray-5" aria-hidden="true" />
            <span class="text-sm text-ink-gray-7">Could not draw this</span>
            <span class="line-clamp-2 break-all font-mono text-xs text-ink-gray-5">{{ snap.error }}</span>
          </div>
        </div>
      </template>
    </div>
  </div>
</template>
