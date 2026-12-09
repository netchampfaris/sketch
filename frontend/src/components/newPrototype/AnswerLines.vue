<script setup lang="ts">
import { computed } from 'vue'
import { answerLines, type Brief, type Step } from '../../newPrompt'

/** Each answer as a row, up to three lines long. Clicking a row edits that answer. */
const props = defineProps<{ brief: Brief }>()
defineEmits<{ edit: [step: Step] }>()
const lines = computed(() => answerLines(props.brief))

/** The whole answer as a tooltip, only if it is cut off. Measured on hover, when the font and the width are settled. */
function titleIfCut(event: PointerEvent): void {
  const value = event.currentTarget as HTMLElement
  if (value.scrollHeight > value.clientHeight + 1) value.title = value.textContent!.trim()
  else value.removeAttribute('title')
}
</script>

<template>
  <ul aria-label="Your answers">
    <li v-for="one in lines" :key="one.step">
      <button
        class="group flex min-h-7 w-full items-start gap-3 rounded-4 px-2 py-1 text-left hover:bg-surface-gray-2 focus-visible:ring-0 focus-visible:focus-ring"
        type="button"
        @click="$emit('edit', one.step)"
      >
        <span class="w-14 shrink-0 text-sm !leading-5 text-ink-gray-5">{{ one.label }}</span>
        <span
          class="line-clamp-3 min-w-0 flex-1 break-words text-sm !leading-5"
          :class="one.value ? 'text-ink-gray-8' : 'text-ink-gray-4'"
          @pointerenter="titleIfCut"
        >{{ one.value || 'Skipped' }}</span>
        <span
          aria-hidden="true"
          class="lucide-pencil mt-[3px] size-3.5 shrink-0 text-ink-gray-5 sm:opacity-0 sm:group-hover:opacity-100 sm:group-focus-visible:opacity-100"
        />
      </button>
    </li>
  </ul>
</template>
