<script setup lang="ts">
import { computed, ref } from 'vue'
import { FormControl } from 'frappe-ui'
import FlowHeading from './FlowHeading.vue'
import FlowScreens from './FlowScreens.vue'
import ScreenTiles from './ScreenTiles.vue'
import StateDrawing from './StateDrawing.vue'
import { GROWS, IDEA_EXAMPLE, STATES, type Brief, type Step } from '../../newPrompt'

/** One question, in frappe-ui's own fields. Enter goes on; Shift Enter breaks a line. */
const props = defineProps<{ step: Step; brief: Brief }>()
const emit = defineEmits<{ next: [] }>()
const second = ref<HTMLElement | null>(null)

const ASK: Record<Step, { title: string; help: string }> = {
  what: { title: 'What do you want to prototype?', help: 'Say as much as you like. The more detail you give, the less your agent has to guess.' },
  who: { title: 'Who uses it, and what do they come to do?', help: 'A role, and one job in their words.' },
  screens: { title: 'Which screens does it need?', help: 'Pick as many as you like.' },
  handle: { title: 'Anything it should handle?', help: 'Your agent builds each situation as a state you can switch to.' },
}
const STATE_TILES = STATES.map((one) => ({ id: one.value, name: one.value, hint: one.meaning }))
const ask = computed(() => ASK[props.step])
const picked = computed(() => (props.step === 'screens' && props.brief.kinds.length ? `${props.brief.kinds.length} selected` : ''))

function enter(event: KeyboardEvent, then: () => void): void {
  // Enter that finishes a word being composed is not an answer.
  if (event.isComposing) return
  event.preventDefault()
  then()
}

function toggle(state: string): void {
  const had = props.brief.states.includes(state)
  props.brief.states = had ? props.brief.states.filter((one) => one !== state) : [...props.brief.states, state]
}
</script>

<template>
  <div>
    <FlowHeading :help="ask.help" :note="picked" :title="ask.title" />

    <div v-if="step === 'what'" :class="GROWS" data-first @keydown.enter.exact="enter($event, () => emit('next'))">
      <FormControl v-model="brief.idea" :aria-label="ask.title" :placeholder="IDEA_EXAMPLE" :rows="5" type="textarea" />
    </div>

    <div v-else-if="step === 'who'" class="space-y-4">
      <div data-first @keydown.enter.exact="enter($event, () => second?.querySelector('textarea')?.focus())">
        <FormControl v-model="brief.who" label="Who uses it" placeholder="HR managers at a 40-person company" type="text" />
      </div>
      <div ref="second" @keydown.enter.exact="enter($event, () => emit('next'))">
        <FormControl v-model="brief.job" label="What they come to do" placeholder="Approve leave without opening each one" :rows="2" type="textarea" />
      </div>
    </div>

    <!-- Enter goes on, as everywhere else here. Space picks. -->
    <FlowScreens v-else-if="step === 'screens'" :brief="brief" @next="emit('next')" />

    <!-- Enter goes on, Space picks, as on the screens. -->
    <div v-else @keydown.enter.prevent="emit('next')">
      <ScreenTiles class="sm:!gap-x-2 sm:grid-cols-4" :art="StateDrawing" :kinds="STATE_TILES" :picked="brief.states" @toggle="toggle" />
    </div>
  </div>
</template>
