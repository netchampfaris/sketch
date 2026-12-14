<script setup lang="ts">
import { nextTick, ref } from 'vue'
import { FormControl } from 'frappe-ui'
import ScreenTiles from './ScreenTiles.vue'
import { enter } from '../../enter'
import { SCREEN_KINDS, type Brief } from '../../newPrompt'

/** Pick any number of screen kinds, each as a drawing. */
const props = defineProps<{ brief: Brief }>()
const emit = defineEmits<{ next: [] }>()
const note = ref<HTMLElement | null>(null)

function toggle(id: string): void {
  const had = props.brief.kinds.includes(id)
  props.brief.kinds = had ? props.brief.kinds.filter((one) => one !== id) : [...props.brief.kinds, id]
  if (id === 'other' && !had) nextTick(() => note.value?.querySelector('input')?.focus())
}
</script>

<template>
  <div>
    <div @keydown.enter.prevent="emit('next')">
      <ScreenTiles class="sm:!gap-x-2 sm:grid-cols-4" :kinds="SCREEN_KINDS" :picked="brief.kinds" @toggle="toggle" />
    </div>
    <div v-if="brief.kinds.includes('other')" ref="note" class="mt-3" @keydown.enter.exact="enter($event, () => emit('next'))">
      <FormControl v-model="brief.kindNote" aria-label="What kind of screen?" placeholder="What kind? A map, a timeline, a player" type="text" />
    </div>
  </div>
</template>
