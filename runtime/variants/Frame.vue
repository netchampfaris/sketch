<script setup lang="ts">
// One render of the whole app in a given page, state and variant. Offscreen, it is drawn, captured and
// dropped. Live, it stays in a tile. `app` is App.vue's own component, handed over so there is no cycle.
import { getCurrentInstance, nextTick, onBeforeUnmount, onErrorCaptured, onMounted, ref } from 'vue'
import { Alert } from 'frappe-ui'
import type { Sandbox } from './state'
import { setId } from './state'
import { offscreen, useFrame } from './frame'
import { finishOpening } from './dialogs'
import { follow } from './lift'
import { capture, errorSnap, markAuthors, nextFrames } from './snapshot'
import type { Crop, Snap } from './snapshot'
import { track } from './settle'

const props = defineProps<{
  app: any
  path: string
  w: number
  h: number
  sandbox: Sandbox
  mode: 'offscreen' | 'live'
  // The set the tile shows, by its id in this render (state.ts setId).
  targetRef?: string | null
  // A state tile: the set grows to its full content height (lift.ts).
  grow?: boolean
  // Live: the tile shows part of the whole page (zoom.ts), so nothing is lifted.
  zoomed?: boolean
}>()
// `anchor`, live only: where the lifted set sits in the page each time it moves or resizes.
// `painted`, live only: the frame may show now. Until then the page inside is not lifted to its set, so the tile keeps its
// snapshot over it: it is emitted once the set has a box, or at once for a tile that shows the whole page.
const emit = defineEmits<{ ready: [snap: Snap]; error: [message: string]; anchor: [box: Crop | null]; painted: [] }>()

const el = ref<HTMLElement | null>(null)
// The page at `path` (or the sandbox's one component), with its picks. A page dialog draws in this frame, never over
// the canvas; the target set's dialogs show open, and every dialog around it when the sandbox says so (dialogs.ts).
useFrame({ path: props.path, sandbox: props.sandbox, root: () => el.value, open: { target: () => props.targetRef, around: !!props.sandbox.around } })
const failed = ref('')
let reported = false
const firstLine = (e: unknown) => String((e as any)?.message ?? e).split('\n')[0]

onErrorCaptured((err) => {
  failed.value = firstLine(err)
  if (!reported) {
    reported = true
    emit('error', failed.value)
  }
  return false
})

const self = getCurrentInstance()
const target = () => (props.targetRef ? props.sandbox.reg.sets.find((s) => setId(s) === props.targetRef) ?? null : null)

// Offscreen: from here on, the timeouts and fetches the page sets off are its own, and its picture waits for them
// (settle.ts).
const render = props.mode === 'offscreen' ? track() : null

let stop = () => {}
let gone = false
// A live tile never takes focus by itself: a field that autofocuses as its dialog opens would outline itself beside the
// live ring. Focus moves in only after the person clicks inside the frame or tabs, and until they click elsewhere on the
// canvas. A click on anything else is on the page's own menu, list or popover, which draws outside the frame, on <body>:
// picking from it hands focus back to its button in the frame.
let invited = false
const onInput = (e: Event) => {
  const t = e.target as Element
  if (e.type !== 'pointerdown') invited ||= (e as KeyboardEvent).key === 'Tab'
  else if (el.value?.contains(t)) invited = true
  else if (t.closest?.('[data-sketch-ui="canvas"]')) invited = false
}
const onFocusIn = (e: FocusEvent) => {
  if (invited || !el.value?.contains(e.target as Node)) return
  ;(e.target as HTMLElement).blur?.()
  if (before?.isConnected) before.focus({ preventScroll: true })
}
// Where focus was as the tile went live (the tile itself, once clicked), and goes back to.
const before = props.mode === 'live' ? (document.activeElement as HTMLElement | null) : null
if (props.mode === 'live') {
  document.addEventListener('pointerdown', onInput, true)
  document.addEventListener('keydown', onInput, true)
  document.addEventListener('focusin', onFocusIn, true)
}
onBeforeUnmount(() => {
  gone = true
  stop()
  render?.stop()
  document.removeEventListener('pointerdown', onInput, true)
  document.removeEventListener('keydown', onInput, true)
  document.removeEventListener('focusin', onFocusIn, true)
})
onMounted(async () => {
  await nextFrames(2)
  await nextTick()
  // A live tile closed during those frames must not start following a page that is already gone.
  if (gone || !el.value) return
  if (props.mode === 'live') {
    // The dialogs drawn open around a set: measured at full size, not mid-way through their opening scale.
    if (props.sandbox.around) finishOpening([...el.value.querySelectorAll('[role="dialog"]')])
    // The set lifted out of the page, as the snapshot drew it, and kept there while the page changes. A set that is the
    // page shows the whole window, and a page that threw as it mounted shows its alert.
    const t = target()
    if (reported || !t || t.page() || props.zoomed) return emit('painted')
    let shown = false
    const show = () => {
      if (shown || gone) return
      shown = true
      emit('painted')
    }
    stop = follow(el.value, () => t.elements(), (box) => {
      emit('anchor', box)
      if (box) show()
    }, props.grow)
    // A set with no box of its own shows the whole page, as its snapshot does: shown once it has had time to find one.
    setTimeout(show, 600)
    return
  }
  // A page that threw as it mounted has nothing to capture. One that loads first (a skeleton, a fetch) is captured once it
  // has loaded.
  if (reported) return render!.stop()
  await render!.settled(el.value)
  render!.stop()
  if (gone || reported || !el.value) return
  // As on the live path, now that the page has settled.
  if (props.sandbox.around) finishOpening([...el.value.querySelectorAll('[role="dialog"]')])
  try {
    reported = true
    markAuthors(self?.subTree, self)
    emit('ready', capture(el.value, props.sandbox.reg, target(), props.grow))
  } catch (e) {
    emit('error', firstLine(e))
  }
})
</script>

<template>
  <Teleport to="body" :disabled="mode === 'live'">
    <div
      ref="el"
      :data-sketch-ui="mode === 'offscreen' ? 'canvas-frame' : undefined"
      :data-tile-drawing="mode === 'live' ? '' : undefined"
      :aria-hidden="mode === 'offscreen' ? 'true' : undefined"
      :inert="mode === 'offscreen' ? true : undefined"
      :style="
        mode === 'offscreen'
          ? offscreen(w, h)
          : { position: 'relative', width: w + 'px', height: h + 'px', overflow: 'hidden', contain: 'layout paint' }
      "
    >
      <div v-if="failed" class="p-4">
        <Alert theme="red" title="Could not render this page" :description="failed" />
      </div>
      <component :is="sandbox.only ?? app" v-else />
    </div>
  </Teleport>
</template>
