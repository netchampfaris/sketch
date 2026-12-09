<script setup lang="ts">
import { computed } from 'vue'
import { answerLines, type Brief, type Step } from '../../newPrompt'

/** `labels` renames a line, for the direction that words it differently. `clamp` shows up to three lines of an answer, not one. */
const props = defineProps<{ brief: Brief; labels?: Partial<Record<Step, string>>; clamp?: boolean }>()
defineEmits<{ edit: [step: Step] }>()
const lines = computed(() => answerLines(props.brief))

/** The whole answer as a tooltip, only if it is cut off. Measured on hover, when the font and the width are settled. */
function titleIfCut(event: PointerEvent): void {
  const value = event.currentTarget as HTMLElement
  if (props.clamp && value.scrollHeight > value.clientHeight + 1) value.title = value.textContent!.trim()
  else value.removeAttribute('title')
}
</script>

<template>
  <ul aria-label="Your answers">
    <li v-for="one in lines" :key="one.step">
      <button
        class="group flex w-full gap-3 rounded-4 px-2 text-left hover:bg-surface-gray-2 focus-visible:ring-0 focus-visible:focus-ring"
        :class="clamp ? 'min-h-7 items-start py-1' : 'h-7 items-center'"
        type="button"
        @click="$emit('edit', one.step)"
      >
        <span class="w-14 shrink-0 text-sm text-ink-gray-5" :class="clamp ? '!leading-5' : ''">{{ labels?.[one.step] ?? one.label }}</span>
        <span
          class="min-w-0 flex-1 text-sm"
          :class="[clamp ? 'line-clamp-3 break-words !leading-5' : 'truncate', one.value ? 'text-ink-gray-8' : 'text-ink-gray-4']"
          @pointerenter="titleIfCut"
        >{{ one.value || 'Skipped' }}</span>
        <span
          aria-hidden="true"
          class="lucide-pencil size-3.5 shrink-0 text-ink-gray-5 sm:opacity-0 sm:group-hover:opacity-100 sm:group-focus-visible:opacity-100"
          :class="clamp ? 'mt-[3px]' : ''"
        />
      </button>
    </li>
  </ul>
</template>
