<script setup lang="ts">
import type { Component } from 'vue'
import { Checkbox } from 'frappe-ui'
import ScreenDrawing from './ScreenDrawing.vue'

/**
 * Each option is a single control: the drawing in its own box, with the name and a checkbox under it.
 * Picking it strengthens the box's outline and shows the checkbox, and never changes the drawing.
 */
defineProps<{
  kinds: { id: string; name: string; hint?: string }[]
  picked: string[]
  /** What draws each option. Screen kinds unless told otherwise. */
  art?: Component
}>()
defineEmits<{ toggle: [id: string] }>()
</script>

<template>
  <div class="grid grid-cols-2 gap-2 sm:gap-3">
    <div
      v-for="(kind, at) in kinds"
      :key="kind.id"
      :aria-checked="picked.includes(kind.id)"
      class="group min-w-0 cursor-pointer select-none focus-visible:!outline-none"
      :data-first="at === 0 ? 'self' : undefined"
      role="checkbox"
      tabindex="0"
      :title="kind.hint"
      @click="$emit('toggle', kind.id)"
      @keydown.space.prevent="$emit('toggle', kind.id)"
    >
      <span
        class="block overflow-hidden rounded-5 border-[1.5px] bg-surface-base transition-colors group-focus-visible:focus-ring"
        :class="picked.includes(kind.id) ? 'border-outline-gray-8' : 'border-outline-gray-2 group-hover:border-outline-gray-4'"
      >
        <component :is="art ?? ScreenDrawing" bare :kind="kind.id" />
      </span>
      <span class="mt-1.5 flex items-start justify-between gap-1 px-1">
        <span class="min-w-0 text-sm leading-4 text-ink-gray-8">{{ kind.name }}</span>
        <!-- Only a picture of the state: the option around it is the control. It keeps its place when hidden, so the name never moves. -->
        <span class="pointer-events-none flex shrink-0" :class="picked.includes(kind.id) ? '' : 'invisible'" inert>
          <Checkbox :model-value="picked.includes(kind.id)" tabindex="-1" />
        </span>
      </span>
    </div>
  </div>
</template>
