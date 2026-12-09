<script setup lang="ts">
/**
 * "New prototype": writes a brief for the person's own agent, which creates
 * the Prototype over MCP. Two ways in: four short questions, or one box.
 * The dialog never shows the prompt; Copy prompt is the only way out.
 */
import { computed, ref, watch } from 'vue'
import { Button, Dialog, FormControl } from 'frappe-ui'
import { useResizeObserver } from '@vueuse/core'
import AnswerLines from './newPrototype/AnswerLines.vue'
import FlowHeading from './newPrototype/FlowHeading.vue'
import FlowQuestion from './newPrototype/FlowQuestion.vue'
import NewPromptFooter from './newPrototype/NewPromptFooter.vue'
import StepBar from './newPrototype/StepBar.vue'
import StepFooter from './newPrototype/StepFooter.vue'
import { GROWS, IDEA_EXAMPLE, isAnswered, type Step } from '../newPrompt'
import { useNewPrompt } from '../useNewPrompt'

const open = defineModel<boolean>('open', { required: true })

const STEPS: Step[] = ['what', 'who', 'screens', 'handle']
const DONE = STEPS.length
const view = ref<'choose' | 'quick' | 'questions'>('choose')
const step = ref(0)
const returning = ref(false)

/** The dialog is as tall as the step in it: the inner box is measured and the outer one eases to match. */
const inner = ref<HTMLElement | null>(null)
const height = ref<number>()
useResizeObserver(inner, () => (height.value = inner.value?.offsetHeight))
/** Eases only once the person has done something, so opening never shows the dialog settling into its size. */
const eased = ref(false)

const { brief, root, ready, hint, justCopied, copy, focusFirst } = useNewPrompt(
  open,
  () => {
    view.value = 'choose'
    step.value = 0
    returning.value = false
    eased.value = false
  },
  'Paste it into your agent.',
)

const question = computed(() => (view.value === 'questions' && step.value < DONE ? STEPS[step.value] : null))

function go(at: number): void {
  step.value = at
  if (at === DONE) returning.value = true
}

function next(): void {
  if (question.value === 'what' && !ready.value) return
  go(returning.value ? DONE : step.value + 1)
}

function back(): void {
  if (step.value > 0) go(step.value - 1)
  else view.value = 'choose'
}

function pick(kind: 'quick' | 'questions'): void {
  view.value = kind
  step.value = 0
}

watch([view, step], () => open.value && focusFirst())

const CHOICES = [
  { kind: 'questions' as const, icon: 'lucide-messages-square', title: 'Ask me questions first', time: 'about 1 minute', body: 'Four short questions, one at a time.' },
  { kind: 'quick' as const, icon: 'lucide-zap', title: 'Just describe it', time: 'about 10 seconds', body: 'Describe it in your own words, then copy.' },
]
</script>

<template>
  <Dialog v-model:open="open" size="2xl" title="New prototype">
    <template #default>
      <!-- No fixed height: each step is as tall as what is in it, up to the screen. Past that only the middle scrolls. -->
      <div
        ref="root"
        class="-mx-3 -my-1 overflow-clip motion-reduce:transition-none"
        :class="eased ? 'transition-[height] duration-200 ease-out' : ''"
        :style="{ height: height ? `${height}px` : undefined }"
        @keydown.capture="eased = true"
        @pointerdown.capture="eased = true"
      >
        <div ref="inner" class="flex max-h-[calc(100dvh-9rem)] flex-col px-3 py-1">
          <div v-if="view === 'choose'" class="-mx-3 -my-1 min-h-0 overflow-y-auto px-3 py-1">
            <FlowHeading title="How do you want to start?" />
            <div class="space-y-2">
              <button
                v-for="(one, at) in CHOICES"
                :key="one.kind"
                class="group flex w-full items-center gap-2 rounded-5 border border-outline-gray-2 px-3 py-2.5 text-left transition-colors hover:border-outline-gray-4 focus-visible:border-outline-gray-4 focus-visible:ring-0 focus-visible:focus-ring sm:gap-3"
                :data-first="at === 0 ? '' : undefined"
                type="button"
                @click="pick(one.kind)"
              >
                <span class="grid size-7 shrink-0 place-items-center rounded-4 bg-surface-gray-2 text-ink-gray-7">
                  <span aria-hidden="true" class="size-4" :class="one.icon" />
                </span>
                <span class="min-w-0 flex-1">
                  <span class="block text-pretty text-base-medium text-ink-gray-8">{{ one.title }}</span>
                  <span class="block text-pretty text-p-sm text-ink-gray-6">{{ one.body }}</span>
                </span>
                <span class="shrink-0 whitespace-nowrap text-p-sm text-ink-gray-5">{{ one.time }}</span>
                <span aria-hidden="true" class="lucide-chevron-right size-4 shrink-0 text-ink-gray-5 transition-transform group-hover:translate-x-0.5" />
              </button>
            </div>
          </div>

          <template v-else-if="view === 'quick'">
            <div class="-mx-3 -my-1 min-h-0 flex-auto overflow-y-auto px-3 py-1">
              <FlowHeading title="What do you want to prototype?" />
              <div :class="GROWS" data-first>
                <FormControl
                  v-model="brief.idea"
                  aria-label="What do you want to prototype?"
                  :placeholder="IDEA_EXAMPLE"
                  :rows="5"
                  type="textarea"
                />
              </div>
            </div>
            <NewPromptFooter class="!mt-6" :copied="justCopied" :hint="hint" :ready="ready" @copy="copy">
              <Button icon-left="lucide-chevron-left" label="Back" theme="gray" variant="ghost" @click="view = 'choose'" />
            </NewPromptFooter>
          </template>

          <template v-else>
            <StepBar v-if="question" class="mb-3 shrink-0" :at="step + 1" :total="STEPS.length" />
            <div class="-mx-3 -my-1 min-h-0 flex-auto overflow-y-auto px-3 py-1">
              <FlowQuestion v-if="question" :key="question" :brief="brief" :step="question" @next="next" />
              <div v-else>
                <FlowHeading focusable help="Copy it and paste it into your agent." title="Your brief is ready." />
                <AnswerLines class="-mx-2" :brief="brief" clamp :labels="{ handle: 'Also' }" @edit="(one) => go(STEPS.indexOf(one))" />
              </div>
            </div>

            <StepFooter
              v-if="question"
              class="!mt-6"
              :can-go="isAnswered(question, brief)"
              :copied="justCopied"
              :hint="hint"
              inset
              :next="returning || step === DONE - 1 ? 'Done' : 'Next'"
              :ready="ready"
              :skip="!returning && step > 0 && step < DONE - 1"
              @back="back"
              @copy="copy"
              @next="next"
              @skip="next"
            />
            <!-- No hint after copying here: the line under the heading already says to paste it. -->
            <NewPromptFooter v-else class="!mt-6" :copied="justCopied" hint="" :ready="ready" @copy="copy">
              <Button icon-left="lucide-chevron-left" label="Back" theme="gray" variant="ghost" @click="go(DONE - 1)" />
            </NewPromptFooter>
          </template>
        </div>
      </div>
    </template>
  </Dialog>
</template>
