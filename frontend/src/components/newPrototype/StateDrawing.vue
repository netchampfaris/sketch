<script setup lang="ts">
/** The same soft style as ScreenDrawing, one for each situation a screen should handle. `kind` is the state's name. */
defineProps<{ kind: string; bare?: boolean }>()

const bar = 'rounded-full bg-surface-gray-4'
const block = 'rounded-4 border border-outline-gray-2 bg-surface-gray-2'
</script>

<template>
  <span aria-hidden="true" class="flex aspect-[16/10] w-full flex-col gap-1.5 overflow-hidden bg-surface-elevation-2 p-2.5" :class="bare ? '' : 'rounded-4 shadow-sm'">
    <span v-if="kind === 'First use'" class="m-auto flex flex-col items-center gap-1.5">
      <span class="grid size-6 place-items-center rounded-4 border border-dashed border-outline-gray-3">
        <span class="lucide-plus size-3.5 text-ink-gray-4" />
      </span>
      <span class="h-1 w-14" :class="bar" />
      <span class="h-2.5 w-9 rounded-4 bg-surface-gray-4" />
    </span>

    <span v-else-if="kind === 'Many items'" class="flex min-h-0 flex-1 gap-1.5">
      <span class="flex flex-1 flex-col">
        <span v-for="(wide, n) in ['55%', '70%', '45%', '65%', '50%', '75%', '40%', '60%']" :key="n" class="flex flex-1 items-center gap-1 border-b border-outline-gray-2">
          <span class="size-1 shrink-0" :class="bar" />
          <span class="h-0.5" :class="bar" :style="{ width: wide }" />
        </span>
      </span>
      <span class="w-1 shrink-0 rounded-full bg-surface-gray-2">
        <span class="block h-1/4 w-full" :class="bar" />
      </span>
    </span>

    <span v-else-if="kind === 'Long text'" class="flex min-h-0 flex-1 flex-col justify-between">
      <span v-for="(wide, n) in ['100%', '94%', '100%', '97%', '100%', '92%', '55%']" :key="n" class="h-1" :class="bar" :style="{ width: wide }" />
    </span>

    <!-- A skeleton of a page: a title, a person, three rows. It holds still. -->
    <span v-else-if="kind === 'Loading'" class="flex min-h-0 flex-1 flex-col justify-between">
      <span class="h-2 w-2/5 rounded-1 bg-surface-gray-3" />
      <span class="flex items-center gap-1.5">
        <span class="size-4 shrink-0 rounded-full bg-surface-gray-3" />
        <span class="flex flex-1 flex-col gap-1">
          <span class="h-1.5 w-3/5 rounded-1 bg-surface-gray-3" />
          <span class="h-1.5 w-2/5 rounded-1 bg-surface-gray-3" />
        </span>
      </span>
      <span v-for="wide in ['100%', '82%', '64%']" :key="wide" class="h-2 rounded-1 bg-surface-gray-3" :style="{ width: wide }" />
    </span>

    <span v-else-if="kind === 'Error'" class="m-auto flex w-full flex-col items-center gap-1.5">
      <span class="lucide-triangle-alert size-6 text-ink-gray-4" />
      <span class="h-1 w-2/5" :class="bar" />
      <span class="h-2.5 w-1/4" :class="block" />
    </span>

    <template v-else-if="kind === 'No results'">
      <span class="flex h-3.5 shrink-0 items-center gap-1 rounded-4 border border-outline-gray-2 px-1">
        <span class="lucide-search size-2.5 text-ink-gray-4" />
        <span class="h-1 w-1/4" :class="bar" />
      </span>
      <span class="m-auto flex w-full flex-col items-center gap-1.5">
        <span class="lucide-search-x size-5 text-ink-gray-4" />
        <span class="h-1 w-1/3" :class="bar" />
      </span>
    </template>

    <span v-else class="relative flex min-h-0 flex-1 flex-col">
      <span v-for="n in 4" :key="n" class="flex flex-1 items-center justify-between border-b border-outline-gray-2">
        <span class="h-1 w-2/5 rounded-full bg-surface-gray-3" />
        <span class="h-1 w-1/6 rounded-full bg-surface-gray-3" />
      </span>
      <span class="absolute left-1/2 top-1/2 grid size-7 -translate-x-1/2 -translate-y-1/2 place-items-center rounded-full border border-outline-gray-2 bg-surface-elevation-2">
        <span class="lucide-lock size-3.5 text-ink-gray-5" />
      </span>
    </span>
  </span>
</template>
