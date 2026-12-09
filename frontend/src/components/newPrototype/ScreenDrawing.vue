<script setup lang="ts">
/**
 * A soft little wireframe of one kind of screen, in the style of StarterThumb: light lines and fills, nothing dark.
 * `bare` leaves the edge to whatever holds it.
 */
defineProps<{ kind: string; bare?: boolean }>()

const bar = 'rounded-full bg-surface-gray-4'
const block = 'rounded-4 border border-outline-gray-2 bg-surface-gray-2'
</script>

<template>
  <span aria-hidden="true" class="flex aspect-[16/10] w-full flex-col gap-1.5 overflow-hidden bg-surface-elevation-2 p-2.5" :class="bare ? '' : 'rounded-4 shadow-sm'">
    <template v-if="kind === 'list'">
      <span class="h-1.5 w-1/3 shrink-0" :class="bar" />
      <span v-for="n in 4" :key="n" class="flex flex-1 items-center gap-1.5 border-t border-outline-gray-2">
        <span class="size-2 shrink-0" :class="bar" />
        <span class="h-1 w-2/5" :class="bar" />
        <span class="ml-auto h-1 w-1/6" :class="bar" />
      </span>
    </template>

    <template v-else-if="kind === 'detail'">
      <span class="h-2 w-1/2 shrink-0" :class="bar" />
      <span class="flex min-h-0 flex-1 gap-1.5">
        <span class="w-2/3" :class="block" />
        <span class="flex flex-1 flex-col gap-1.5 pt-1">
          <span v-for="n in 4" :key="n" class="h-1 w-full" :class="bar" />
        </span>
      </span>
    </template>

    <template v-else-if="kind === 'dashboard'">
      <span class="flex h-1/3 shrink-0 gap-1.5">
        <span v-for="n in 3" :key="n" class="flex-1" :class="block" />
      </span>
      <span class="flex min-h-0 flex-1 items-end gap-1 px-1">
        <span v-for="(tall, n) in ['40%', '70%', '55%', '90%', '65%', '80%', '45%']" :key="n" class="flex-1 rounded-t bg-surface-gray-4" :style="{ height: tall }" />
      </span>
    </template>

    <template v-else-if="kind === 'form'">
      <span class="flex shrink-0 gap-1">
        <span class="h-1 flex-1" :class="bar" />
        <span class="h-1 flex-1 rounded-full bg-surface-gray-2" />
        <span class="h-1 flex-1 rounded-full bg-surface-gray-2" />
      </span>
      <span class="flex-1" :class="block" />
      <span class="flex-1" :class="block" />
      <span class="h-2.5 w-1/4 shrink-0 self-end rounded-4 bg-surface-gray-4" />
    </template>

    <template v-else-if="kind === 'settings'">
      <span class="flex min-h-0 flex-1 gap-2">
        <span class="flex w-1/4 flex-col gap-1.5 border-r border-outline-gray-2 pr-1.5">
          <span v-for="n in 4" :key="n" class="h-1 w-full" :class="bar" />
        </span>
        <span class="flex flex-1 flex-col justify-around">
          <span v-for="n in 3" :key="n" class="flex items-center justify-between">
            <span class="h-1 w-1/2" :class="bar" />
            <span class="h-2 w-4" :class="bar" />
          </span>
        </span>
      </span>
    </template>

    <span v-else-if="kind === 'table'" class="flex min-h-0 flex-1 flex-col overflow-hidden rounded-4 border border-outline-gray-2">
      <span v-for="row in 5" :key="row" class="flex flex-1 items-center" :class="row === 1 ? 'bg-surface-gray-2' : 'border-t border-outline-gray-2'">
        <span v-for="cell in 4" :key="cell" class="flex h-full flex-1 items-center px-1" :class="cell === 1 ? '' : 'border-l border-outline-gray-2'">
          <span class="h-1" :class="[bar, (row + cell) % 3 ? 'w-3/4' : 'w-1/2']" />
        </span>
      </span>
    </span>

    <span v-else-if="kind === 'board'" class="flex min-h-0 flex-1 gap-1.5">
      <span v-for="(cards, column) in [3, 2, 1]" :key="column" class="flex flex-1 flex-col gap-1 rounded-4 bg-surface-gray-2 p-1">
        <span class="h-1 w-2/3 shrink-0" :class="bar" />
        <span v-for="n in cards" :key="n" class="h-1/4 shrink-0 rounded-1 border border-outline-gray-2 bg-surface-elevation-2" />
      </span>
    </span>

    <template v-else-if="kind === 'calendar'">
      <span class="h-1.5 w-1/4 shrink-0" :class="bar" />
      <span class="grid min-h-0 flex-1 grid-cols-7 grid-rows-4 gap-0.5">
        <span v-for="day in 28" :key="day" class="rounded-1" :class="[2, 3, 13, 23].includes(day) ? 'bg-surface-gray-4' : 'bg-surface-gray-2'" />
      </span>
    </template>

    <span v-else-if="kind === 'chat'" class="flex min-h-0 flex-1 gap-2">
      <span class="flex w-1/3 flex-col justify-around border-r border-outline-gray-2 pr-1.5">
        <span v-for="n in 3" :key="n" class="flex items-center gap-1">
          <span class="size-2 shrink-0" :class="bar" />
          <span class="h-1 flex-1" :class="bar" />
        </span>
      </span>
      <span class="flex min-w-0 flex-1 flex-col gap-1">
        <span class="h-2.5 w-3/5 shrink-0" :class="block" />
        <span class="h-2.5 w-1/2 shrink-0 self-end rounded-4 bg-surface-gray-4" />
        <span class="h-2.5 w-2/5 shrink-0" :class="block" />
        <span class="mt-auto h-3 shrink-0 rounded-4 border border-outline-gray-2" />
      </span>
    </span>

    <span v-else-if="kind === 'signin'" class="mx-auto flex min-h-0 w-1/2 flex-1 flex-col items-center gap-1">
      <span class="size-3 shrink-0 rounded-4 bg-surface-gray-4" />
      <span class="w-full flex-1" :class="block" />
      <span class="w-full flex-1" :class="block" />
      <span class="h-2.5 w-full shrink-0 rounded-4 bg-surface-gray-4" />
    </span>

    <template v-else-if="kind === 'landing'">
      <span class="flex shrink-0 items-center gap-1">
        <span class="h-1.5 w-3" :class="bar" />
        <span v-for="n in 3" :key="n" class="h-1 w-3" :class="[bar, n === 1 ? 'ml-auto' : '']" />
      </span>
      <span class="h-2 w-2/3 shrink-0 self-center" :class="bar" />
      <span class="h-1 w-1/2 shrink-0 self-center rounded-full bg-surface-gray-3" />
      <span class="h-2 w-1/5 shrink-0 self-center rounded-4 bg-surface-gray-4" />
      <span class="flex min-h-0 flex-1 gap-1.5">
        <span v-for="n in 3" :key="n" class="flex-1" :class="block" />
      </span>
    </template>

    <span v-else class="grid flex-1 place-items-center rounded-4 border border-dashed border-outline-gray-3">
      <span class="lucide-plus size-4 text-ink-gray-4" />
    </span>
  </span>
</template>
