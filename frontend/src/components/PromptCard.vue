<script setup lang="ts">
/**
 * The first-use connect card: one plain sentence, "Copy prompt", and the full setup prompt behind "See what your agent
 * will read".
 *
 * Closed, the link and Copy share a row. Open, the setup prompt sits between them and the link drops to the card's
 * bottom left, so it stays the last row in both states.
 *
 * The token is read from `agentToken`, which the gallery loads only while this card is on screen, so it is minted only
 * where the setup is shown. Copy waits for it: a copy sent early carries the literal `<token>` placeholder, and the agent
 * then writes a config that fails with a 401 the user cannot explain. In the prompt the token reads as bullets until
 * the person asks for it.
 */
import { computed, onBeforeUnmount, ref } from 'vue'
import { Button } from 'frappe-ui'
import { FIRST_USE_SENTENCE, fillPrompt, firstUsePrompt } from '../setupPrompt'
import { agentToken, copyText } from '../store'

const emit = defineEmits<{ copy: [] }>()

const open = ref(false)
const revealed = ref(false)
const copied = ref(false)
let timer: number | undefined

const token = computed(() => agentToken.data?.token ?? '')
const endpoint = computed(() => agentToken.data?.endpoint ?? '')

const areas = computed(() =>
  open.value ? '"sentence sentence" ". copy" "block block" "link link"' : '"sentence sentence" "link copy"',
)

/** The mask is the token's own length, so revealing it cannot rewrap the block. */
const shown = computed(() =>
  fillPrompt(firstUsePrompt(), endpoint.value, revealed.value ? token.value : '•'.repeat(token.value.length)),
)

async function copy(): Promise<void> {
  // `copyText` shows its own error toast and rethrows, so a refused copy changes nothing here.
  try {
    await copyText(fillPrompt(firstUsePrompt(), endpoint.value, token.value))
  } catch {
    return
  }
  copied.value = true
  window.clearTimeout(timer)
  timer = window.setTimeout(() => (copied.value = false), 2000)
  emit('copy')
}

onBeforeUnmount(() => window.clearTimeout(timer))
</script>

<template>
  <div
    class="grid items-center gap-x-1 rounded-6 border border-outline-gray-1 p-4"
    :style="{ gridTemplateColumns: 'minmax(0, 1fr) auto', gridTemplateAreas: areas }"
  >
    <p class="text-p-base text-ink-gray-8" style="grid-area: sentence">{{ FIRST_USE_SENTENCE }}</p>

    <Button
      :aria-expanded="open"
      class="-ml-2 min-w-0 justify-self-start"
      :class="open ? 'mt-3' : 'mt-4'"
      style="grid-area: link"
      theme="gray"
      variant="ghost"
      @click="open = !open"
    >
      <span class="truncate text-p-xs text-ink-gray-6">See what your agent will read</span>
      <template #suffix>
        <span
          aria-hidden="true"
          class="size-3.5 text-ink-gray-6"
          :class="open ? 'lucide-chevron-up' : 'lucide-chevron-down'"
        />
      </template>
    </Button>
    <Button
      class="mt-4 shrink-0 justify-self-end"
      :disabled="!token"
      :icon-left="copied ? 'lucide-check' : 'lucide-copy'"
      :label="copied ? 'Copied' : 'Copy prompt'"
      style="grid-area: copy"
      theme="gray"
      variant="subtle"
      @click="copy"
    />
    <span aria-live="polite" class="sr-only">{{ copied ? 'Prompt copied' : '' }}</span>

    <div v-if="open" class="mt-3" style="grid-area: block">
      <div class="flex h-7 items-center justify-between gap-3">
        <p class="text-p-sm text-ink-gray-5">Setup prompt</p>
        <Button
          :aria-label="revealed ? 'Hide token' : 'Show token'"
          class="-mr-2"
          :icon-left="revealed ? 'lucide-eye-off' : 'lucide-eye'"
          theme="gray"
          variant="ghost"
          @click="revealed = !revealed"
        >
          {{ revealed ? 'Hide' : 'Show' }}
        </Button>
      </div>
      <pre class="mt-2 whitespace-pre-wrap break-words rounded-4 bg-surface-gray-1 p-3 font-mono text-p-xs text-ink-gray-8">{{ shown }}</pre>
    </div>
  </div>
</template>
