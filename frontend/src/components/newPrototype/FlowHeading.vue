<script setup lang="ts">
/** Every heading in the flow. `focusable` takes focus where there is no field. */
defineProps<{ title: string; help?: string; note?: string; focusable?: boolean }>()
</script>

<template>
  <div class="mb-3">
    <h3 class="text-pretty text-lg-semibold text-ink-gray-9 outline-none" :data-first="focusable ? '' : undefined" :tabindex="focusable ? -1 : undefined">
      {{ title }}
    </h3>
    <div v-if="help || note" class="mt-1 flex items-baseline justify-between gap-3">
      <p class="text-p-base text-ink-gray-6">{{ help }}</p>
      <p v-if="note" aria-live="polite" class="shrink-0 text-sm tabular-nums text-ink-gray-8">{{ note }}</p>
    </div>
  </div>
</template>
