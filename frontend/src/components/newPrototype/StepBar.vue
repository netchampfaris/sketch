<script setup lang="ts">
/** How far through the questions, as short segments. */
defineProps<{ at: number; total: number }>()
</script>

<template>
  <div :aria-label="`Step ${at} of ${total}`" :aria-valuemax="total" :aria-valuenow="at" aria-valuemin="1" class="flex w-[120px] gap-1" role="progressbar">
    <span
      v-for="n in total"
      :key="n"
      class="h-[3px] flex-1 rounded-full transition-colors"
      :class="n <= at ? 'bg-[color:var(--ink-gray-8)]' : 'bg-[color:var(--outline-gray-2)]'"
    />
  </div>
</template>
