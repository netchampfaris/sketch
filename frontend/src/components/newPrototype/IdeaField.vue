<script setup lang="ts">
import { FormControl } from 'frappe-ui'

/**
 * The box that takes the idea, on both paths: five rows to start, then as tall as what is typed, until the dialog reaches the
 * screen's edge and the box scrolls. A browser without `field-sizing` keeps the five rows.
 */
defineProps<{ ariaLabel: string }>()
const idea = defineModel<string>({ required: true })

const GROWS =
  '[&_textarea]:[field-sizing:content] [&_textarea]:max-h-[calc(100dvh-22rem)] [&_textarea]:min-h-[7.25rem] [&_textarea]:resize-none'
</script>

<template>
  <div :class="GROWS" data-first>
    <FormControl
      v-model="idea"
      :aria-label="ariaLabel"
      placeholder="A leave tracker where HR managers can approve requests and see who is out this week"
      :rows="5"
      type="textarea"
    />
  </div>
</template>
