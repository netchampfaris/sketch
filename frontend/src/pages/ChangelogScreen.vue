<script setup lang="ts">
/**
 * /changelog: what changed in Sketch, newest first, one entry per thing a person can now do.
 *
 * Public: a Guest reads it with no session (`router.ts`, `meta.public`), and the data is static (`changelog.ts`), so
 * there is no loading state.
 *
 * Scrolling does three things, all read from where each entry sits against the middle of the scroll area:
 * - the entry nearest the middle is focused: its dot fills and the others dim;
 * - the dark part of the timeline line runs from the top down to the middle;
 * - the clip whose picture is centred in the middle 30% plays, and it is the only one that does. A clip loads nothing
 *   until it is within a screen and a half of the middle.
 * The scroll area is the app's own scroller (`App.vue`), not the window, so it is found from the list.
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { TabButtons } from 'frappe-ui'
import ChangelogEntry from '../components/ChangelogEntry.vue'
import { changes, KINDS, type ChangeKind } from '../changelog'

const filter = ref<'all' | ChangeKind>('all')

const counts = { all: changes.length, feature: 0, improvement: 0, fix: 0 }
for (const change of changes) counts[change.kind]++
const options = KINDS.map((kind) => ({ label: kind.label, value: kind.value }))
const shown = computed(() => (filter.value === 'all' ? changes : changes.filter((change) => change.kind === filter.value)))
const none = computed(() => KINDS.find((kind) => kind.value === filter.value)?.none ?? '')

const list = ref<HTMLElement | null>(null)
const focusId = ref('')
const activeId = ref('')
const near = ref(new Set<string>())
/** How far down the list the middle of the screen is, in px: the dark part of the line. */
const lit = ref(0)

let scroller: HTMLElement | null = null
let frame = 0
let resizeObserver: ResizeObserver | null = null

function scrollParent(el: HTMLElement | null): HTMLElement | null {
  for (let node = el?.parentElement; node; node = node.parentElement) {
    if (/(auto|scroll)/.test(getComputedStyle(node).overflowY)) return node
  }
  return null
}

function measure(): void {
  frame = 0
  const root = list.value
  if (!root) return
  const area = scroller ? scroller.getBoundingClientRect() : { top: 0, height: window.innerHeight }
  const middle = area.top + area.height / 2

  lit.value = Math.min(Math.max(middle - root.getBoundingClientRect().top, 0), root.offsetHeight)

  let focus = ''
  let focusGap = Infinity
  let active = ''
  let activeGap = Infinity
  const close = new Set<string>()
  for (const el of root.querySelectorAll<HTMLElement>('[data-entry]')) {
    const id = el.dataset.entry ?? ''
    const box = el.getBoundingClientRect()
    // An entry that holds the middle beats one that merely sits near it; among the rest the nearest edge wins.
    const gap = box.top > middle ? box.top - middle : box.bottom < middle ? middle - box.bottom : 0
    const score = gap * 1e4 + Math.abs(box.top + box.height / 2 - middle) * 1e-3
    if (score < focusGap) [focus, focusGap] = [id, score]

    const media = el.querySelector<HTMLElement>('[data-media]')
    if (!media) continue
    const picture = media.getBoundingClientRect()
    const away = Math.abs(picture.top + picture.height / 2 - middle)
    if (away < area.height * 1.5) close.add(id)
    if (media.querySelector('video') && away <= area.height * 0.15 && away < activeGap) [active, activeGap] = [id, away]
  }
  // At the very top or bottom the middle can never reach a short first or last entry, so the edge entry wins there.
  const entries = root.querySelectorAll<HTMLElement>('[data-entry]')
  const top = scroller ? scroller.scrollTop : window.scrollY
  const bottom = scroller ? scroller.scrollHeight - scroller.clientHeight : document.documentElement.scrollHeight - window.innerHeight
  if (entries.length && top <= 4) focus = entries[0].dataset.entry ?? focus
  else if (entries.length && bottom > 4 && top >= bottom - 4) focus = entries[entries.length - 1].dataset.entry ?? focus
  focusId.value = focus
  activeId.value = active
  if (close.size !== near.value.size || [...close].some((id) => !near.value.has(id))) near.value = close
}

function schedule(): void {
  if (!frame) frame = requestAnimationFrame(measure)
}

onMounted(() => {
  scroller = scrollParent(list.value)
  ;(scroller ?? window).addEventListener('scroll', schedule, { passive: true })
  window.addEventListener('resize', schedule)
  // A card that grows (the Fixes toggle) moves everything under it without a scroll or a resize.
  if (list.value) resizeObserver = new ResizeObserver(schedule)
  if (list.value) resizeObserver?.observe(list.value)
  measure()
})

onBeforeUnmount(() => {
  ;(scroller ?? window).removeEventListener('scroll', schedule)
  window.removeEventListener('resize', schedule)
  resizeObserver?.disconnect()
  cancelAnimationFrame(frame)
})

watch(filter, () => nextTick(measure))
</script>

<template>
  <!-- The reading column: the date, the timeline and the picture need about 880px, and no more. -->
  <div class="mx-auto max-w-[880px] px-3 pt-8 sm:px-5">
    <h1 class="text-[28px] font-semibold leading-tight tracking-[-0.01em] text-ink-gray-9">Changelog</h1>
    <p class="mt-1 text-p-base text-ink-gray-6">What's new in Sketch, newest first.</p>

    <TabButtons v-model="filter" class="mt-5" :options="options" size="sm">
      <template #suffix="{ button }">
        <span class="ml-1 tabular-nums text-ink-gray-5">{{ counts[button.value as 'all' | ChangeKind] }}</span>
      </template>
    </TabButtons>

    <p v-if="!shown.length" class="py-16 text-p-base text-ink-gray-5">{{ none }}</p>

    <!--
      The timeline: one line down the list, light for the part still to come and dark down to the middle of the screen.
      Dots belong to the entries and sit on this line (9px dot, so 4px either side of the 1px line).
    -->
    <div v-else ref="list" class="relative mt-10">
      <div aria-hidden="true" class="absolute bottom-0 left-1 top-0 w-px bg-surface-gray-3 sm:left-[168px]" />
      <div
        aria-hidden="true"
        class="absolute left-1 top-0 w-px bg-[color:var(--ink-gray-9)] sm:left-[168px]"
        :style="{ height: `${lit}px` }"
      />
      <ChangelogEntry
        v-for="change in shown"
        :key="change.id"
        :change="change"
        :focused="focusId === change.id"
        :playing="activeId === change.id"
        :near="near.has(change.id)"
      />
    </div>
    <!-- Room to scroll the last entry up to the middle of the screen, at any screen height. -->
    <div v-if="shown.length" aria-hidden="true" class="h-[50vh]" />
  </div>
</template>
