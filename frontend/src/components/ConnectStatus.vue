<script setup lang="ts">
/**
 * The one status line of first use, and what hangs under it.
 *
 * - Waiting: the prompt was copied and no agent has reached /mcp yet.
 * - Building: the agent has made the first prototype and is still writing it. The count is the files in the tree, the
 *   list is the newest three written since the last commit, so it keeps its size while the count climbs.
 * - Arrival: the first prototype is committed. A small card with Open, until the person opens it.
 *
 * The real app does not know which agent app wrote the prototype, so the arrival card says "your agent".
 */
import { computed } from 'vue'
import { Button } from 'frappe-ui'
import PrototypePreview from './PrototypePreview.vue'
import type { ConnectStep, Prototype } from '../types'

const props = defineProps<{ step: ConnectStep; prototype?: Prototype | null }>()
const emit = defineEmits<{ open: [] }>()

const line = computed(() => {
  switch (props.step) {
    case 'Waiting':
      return { dot: 'animate-pulse bg-surface-amber-7', text: 'Waiting for your agent…', strong: false }
    case 'Building':
      return { dot: 'animate-pulse bg-surface-amber-7', text: 'Building your first prototype…', strong: false }
    default:
      return { dot: 'bg-surface-green-7', text: 'Your first prototype is ready', strong: true }
  }
})

const files = computed(() => props.prototype?.file_count ?? 0)
const written = computed(() => props.prototype?.writing ?? [])
</script>

<template>
  <div>
    <div class="flex items-start gap-2 py-1">
      <span aria-hidden="true" class="mt-1.5 size-2 shrink-0 rounded-full" :class="line.dot" />
      <p
        aria-live="polite"
        class="min-w-0 flex-1 text-pretty text-p-sm"
        :class="line.strong ? 'text-ink-gray-8' : 'text-ink-gray-6'"
      >
        {{ line.text }}
      </p>
      <span v-if="step === 'Building' && files" class="shrink-0 text-xs tabular-nums text-ink-gray-5">
        {{ files }} {{ files === 1 ? 'file' : 'files' }}
      </span>
    </div>

    <ul
      v-if="step === 'Building' && written.length"
      class="mt-3 space-y-1 rounded-4 bg-surface-gray-1 p-3 font-mono text-xs text-ink-gray-7"
    >
      <li v-for="name in written" :key="name" class="tick-in flex items-center gap-2">
        <span aria-hidden="true" class="lucide-check size-3.5 shrink-0 text-ink-gray-5" />
        <span class="min-w-0 truncate">{{ name }}</span>
      </li>
    </ul>

    <div v-if="step === 'Arrival' && prototype" class="mt-3 rounded-6 border border-outline-gray-1 p-3">
      <div class="flex items-center gap-3">
        <!-- The picture is decoration here: Open is the one way in, so opening it also ends the arrival. -->
        <div aria-hidden="true" class="pointer-events-none w-40 shrink-0">
          <PrototypePreview :href="prototype.viewer_path" :thumbnail="prototype.thumbnail" />
        </div>
        <div class="min-w-0">
          <p class="truncate text-base-medium text-ink-gray-8">{{ prototype.title }}</p>
          <p class="mt-0.5 text-xs text-ink-gray-5">Made by your agent &middot; {{ prototype.updated }}</p>
          <Button class="mt-3" label="Open" theme="gray" variant="solid" @click="emit('open')" />
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.tick-in {
  animation: tick-in 160ms ease-out;
}

@keyframes tick-in {
  from {
    opacity: 0;
    transform: translateY(4px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}

@media (prefers-reduced-motion: reduce) {
  .tick-in {
    animation: none;
  }
}
</style>
