<script setup lang="ts">
/**
 * The picture of one changelog entry: a soft gray panel, with the clip or the checklist in it.
 *
 * A clip is a silent video of one small piece of UI on that same gray, so it fills the panel edge to edge. It plays when
 * the page says so (`playing`: the clip is at the middle of the screen, and it is the only one), once, and then offers
 * Replay. When the page says no it stops and goes back to its poster, so coming back plays it from the start. It loads
 * nothing until `near`. With reduced motion nothing plays by itself: the poster stays and a play button starts it.
 *
 * Fixes have no clip. Their panel holds a card of one-line fixes with the part of Sketch each one touches, three
 * showing and the rest behind a toggle.
 */
import { computed, ref, watch } from 'vue'
import { Badge, Button } from 'frappe-ui'
import { List, ListCell, ListRow, ListRows } from 'frappe-ui/list'
import type { Change } from '../changelog'

const props = defineProps<{ change: Change; playing: boolean; near: boolean }>()

const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
const video = ref<HTMLVideoElement | null>(null)
const panel = ref<HTMLElement | null>(null)
/** On a phone the panel is narrow, so a clip that has a tighter version plays that one. */
const phoneQuery = window.matchMedia('(max-width: 639px)')
const phone = ref(phoneQuery.matches)
phoneQuery.addEventListener('change', (e) => (phone.value = e.matches))
const source = computed(() => (phone.value && props.change.phone) || props.change)
/** True from the moment a clip ends until it is left or replayed. */
const ended = ref(false)
/** Reduced motion only: the person pressed play. */
const started = ref(false)
const failed = ref(false)

function play(): void {
  const el = video.value
  if (!el) return
  el.currentTime = 0
  ended.value = false
  el.play().catch(() => {})
}

function rewind(): void {
  const el = video.value
  if (!el) return
  el.pause()
  el.currentTime = 0
  ended.value = false
  started.value = false
}

watch(
  () => props.playing,
  (now) => {
    if (now && !reduced) play()
    else if (!now) rewind()
  },
)

function replay(): void {
  // The button that was pressed is about to leave, so keyboard focus moves to the panel first.
  panel.value?.focus({ preventScroll: true })
  started.value = true
  play()
}

const FIRST = 3
const open = ref(false)
const fixes = computed(() => props.change.fixes ?? [])
const rows = computed(() => (open.value ? fixes.value : fixes.value.slice(0, FIRST)).map((fix, at) => ({ id: at, ...fix })))
const more = computed(() => fixes.value.length - FIRST)
</script>

<template>
  <div v-if="change.video" ref="panel" data-media tabindex="-1" :style="phone && change.phone ? { aspectRatio: change.phone.ratio } : undefined" class="relative aspect-[10/9] overflow-hidden isolate sm:aspect-video rounded-[14px] bg-surface-gray-2 outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-3">
    <video
      v-if="!failed"
      ref="video"
      class="size-full object-cover"
      :src="source.video"
      :poster="near ? source.poster : undefined"
      :preload="near ? 'auto' : 'none'"
      muted
      playsinline
      :aria-label="change.title"
      @ended="ended = true"
      @error="failed = true"
    />
    <div v-else class="absolute inset-0 grid place-items-center">
      <span class="lucide-image size-8 text-ink-gray-4" aria-hidden="true" />
    </div>
    <Button
      v-if="ended"
      class="absolute right-3 top-3"
      variant="outline"
      size="sm"
      label="Replay"
      icon-left="lucide-rotate-ccw"
      @click="replay"
    />
    <Button
      v-else-if="reduced && !started && !failed"
      class="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2"
      variant="outline"
      icon="lucide-play"
      aria-label="Play"
      @click="replay"
    />
  </div>

  <div v-else-if="change.fixes" data-media class="rounded-[14px] bg-surface-gray-2 px-4 py-8 sm:px-14 sm:py-12">
    <div class="mx-auto max-w-[26rem] rounded-6 bg-surface-base py-1 ring-1 ring-outline-gray-2">
      <List :columns="['auto', 'minmax(0,1fr)', 'auto']" divider="none" class="list-row-px-4 list-gap-3">
        <ListRows :items="rows" v-slot="{ item, value }">
          <ListRow :value="value" class="min-h-10 py-1.5">
            <ListCell><span class="lucide-check size-4 text-ink-green-3" aria-hidden="true" /></ListCell>
            <ListCell class="text-p-sm text-ink-gray-8">{{ item.text }}</ListCell>
            <ListCell><Badge :label="item.area" theme="gray" variant="subtle" size="sm" /></ListCell>
          </ListRow>
        </ListRows>
      </List>
      <div v-if="more > 0" class="px-2 pb-1 pt-0.5">
        <Button
          variant="ghost"
          size="sm"
          :label="open ? 'Show fewer' : `Show ${more} more`"
          :icon-right="open ? 'lucide-chevron-up' : 'lucide-chevron-down'"
          @click="open = !open"
        />
      </div>
    </div>
  </div>
</template>
