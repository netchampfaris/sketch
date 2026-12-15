<script setup lang="ts">
/**
 * One entry of the changelog: the date on the left, a dot on the timeline, then the kind, the
 * title, a line, and the picture.
 *
 * `focused` is the one entry nearest the middle of the screen: its dot fills and the rest dim to 40%, easing over 300ms.
 * On a phone the line and the dots sit at the left edge, and the date sits above the badge.
 */
import { computed } from 'vue'
import { Badge } from 'frappe-ui'
import { KIND_BADGE, type Change } from '../changelog'
import ChangelogMedia from './ChangelogMedia.vue'

const props = defineProps<{ change: Change; focused: boolean; playing: boolean; near: boolean }>()

const badge = computed(() => KIND_BADGE[props.change.kind])

const [year, month, day] = props.change.date.split('-').map(Number)
const date = new Date(year, month - 1, day).toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' })
</script>

<template>
  <article
    :data-entry="change.id"
    class="relative pb-16 pl-6 sm:grid sm:grid-cols-[9rem_minmax(0,1fr)] sm:gap-x-12 sm:pb-20 sm:pl-0"
  >
    <span
      aria-hidden="true"
      class="absolute left-0 top-[6px] size-[9px] rounded-full border transition-colors duration-300 sm:left-[164px] sm:top-[9px]"
      :class="focused ? 'border-transparent bg-[color:var(--ink-gray-9)]' : 'border-outline-gray-3 bg-surface-base'"
    />
    <div class="transition-opacity duration-300" :class="focused ? 'opacity-100' : 'opacity-40'">
      <time :datetime="change.date" class="mb-3 block text-p-base text-ink-gray-8 sm:mb-0 sm:pt-[3px]">{{ date }}</time>
    </div>
    <div class="min-w-0 transition-opacity duration-300" :class="focused ? 'opacity-100' : 'opacity-40'">
      <Badge :label="badge.label" :theme="badge.theme" variant="subtle" size="md" />
      <h2 class="mt-2 text-[20px] font-semibold leading-snug text-ink-gray-9">{{ change.title }}</h2>
      <p class="mt-1.5 max-w-[34rem] text-p-base text-ink-gray-6">{{ change.line }}</p>
      <ChangelogMedia
        v-if="change.video || change.fixes"
        class="mt-6"
        :change="change"
        :playing="playing"
        :near="near"
      />
    </div>
  </article>
</template>
