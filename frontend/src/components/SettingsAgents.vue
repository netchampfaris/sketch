<script setup lang="ts">
/**
 * Settings > Agents: whether an agent has connected, the setup prompt that connects one, and the token behind it.
 *
 * One user, one token, and Sketch only knows when it was last used. So the panel says that and no more: no list of
 * agents it cannot tell apart.
 *
 * The setup prompt covers every client. The per-client facts live inside `SETUP_PROMPT`, which the user's own agent
 * reads: it knows which client it runs in.
 *
 * The token is never in a field. It appears once, inside the prompt, and only when the prompt is open; even then it
 * reads as bullets until the person asks to see it.
 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Button, SettingsRow, dialog, toast, useCall } from 'frappe-ui'
import { usePoll } from '../poll'
import { fillPrompt, SETUP_PROMPT } from '../setupPrompt'
import { agentToken, copyText, errorText, method, session } from '../store'
import type { AgentToken } from '../types'

const promptOpen = ref(false)
const revealed = ref(false)
const copied = ref(false)
let copiedTimer: number | undefined

const regenerate = useCall<AgentToken>({
  url: method('regenerate_agent_token'),
  method: 'POST',
  immediate: false,
  onSuccess: () => {
    // `data` on a useCall handle is computed, so the fresh token is read back rather than assigned.
    agentToken.reload()
    session.reload()
    toast.success('Token regenerated')
  },
  onError: (error) => toast.error(errorText(error)),
})

const token = computed(() => agentToken.data?.token ?? '')
const endpoint = computed(() => agentToken.data?.endpoint ?? '')

/** The mask is the token's own length, so revealing it cannot rewrap the block and move everything below it. */
const maskedToken = computed(() => '•'.repeat(token.value.length))

/**
 * The connection state. `last_used` is stamped only by a good token on /mcp, so it is the one honest signal that an
 * agent arrived. Both replies may carry it, so read either, and fall back to "not yet".
 */
const lastUsed = computed(() => agentToken.data?.last_used_pretty || session.data?.last_used_pretty || '')

/**
 * The state only changes on the server, so the panel asks for it while it is open (`poll.ts`, shared with the
 * gallery). It retires on the first confirmed connection: after that `last_used` only ages. Closing the dialog or
 * leaving the panel unmounts it and the loop stops.
 */
const POLL_MS = 5000

const poll = usePoll(
  async () => {
    await agentToken.reload()
    // `reload()` resolves on a failed request, so the error ref is the only signal. False starts the backoff.
    return !agentToken.error
  },
  { interval: POLL_MS, done: () => Boolean(lastUsed.value) },
)

/**
 * Regenerate clears `last_used` on the server, because the old token is dead (`sketch_token.regenerate`). The panel then
 * says "No agent has connected yet." again, and the retired poll has to watch for the new token's first request.
 */
watch(lastUsed, (value) => {
  if (!value) poll.restart()
})

onMounted(() => agentToken.reload())
onBeforeUnmount(() => window.clearTimeout(copiedTimer))

/** The prompt with the live endpoint and token in it. This is what Copy sends. */
const filled = computed(() => fillPrompt(SETUP_PROMPT, endpoint.value, token.value))

/** What the open prompt shows: the same text, with the token as bullets until the person asks for it. */
const shown = computed(() => {
  if (revealed.value || !token.value) return filled.value
  return filled.value.split(token.value).join(maskedToken.value)
})

/**
 * `copyText` shows its own error toast and rethrows (store.ts), so a refused clipboard write only needs catching. The
 * button says Copied for two seconds, and a live region says it to a screen reader.
 */
async function copy(): Promise<void> {
  try {
    await copyText(filled.value)
  } catch {
    return
  }
  copied.value = true
  window.clearTimeout(copiedTimer)
  copiedTimer = window.setTimeout(() => (copied.value = false), 2000)
}

/** Regenerate breaks every connected agent at once, so it asks first. Returning the call keeps the confirm open until the server answers. */
function askToRegenerate(): void {
  dialog.confirm({
    title: 'Regenerate token?',
    message:
      'Every agent that holds the old token stops working at once. You must run the setup prompt again in each client.',
    confirmLabel: 'Regenerate',
    theme: 'red',
    onConfirm: async () => {
      await regenerate.submit()
    },
  })
}
</script>

<template>
  <div>
    <!-- Fixed height, so the line does not move when a poll lands. -->
    <p class="flex items-center gap-2 py-3 text-p-base text-ink-gray-5" role="status">
      <span
        aria-hidden="true"
        class="size-2 shrink-0 rounded-full"
        :class="lastUsed ? 'bg-surface-green-7' : 'bg-surface-gray-4'"
      />
      <span class="truncate">
        <template v-if="lastUsed">Last used {{ lastUsed }}</template>
        <template v-else>No agent has connected yet.</template>
      </span>
    </p>

    <div class="mt-3">
      <h3 class="text-base-medium text-ink-gray-8">Connect an agent</h3>
      <p class="mt-1 text-p-base text-ink-gray-6">
        Paste this prompt into your agent session. The agent sets Sketch up by itself.
      </p>
      <div class="mt-4 flex flex-wrap items-center gap-2">
        <!-- Disabled until the token lands. A copy sent early carries the literal `<token>` placeholder, and the agent
             then writes a config that fails with a 401 the person cannot explain. -->
        <Button
          :disabled="!token"
          :icon-left="copied ? 'lucide-check' : 'lucide-copy'"
          :label="copied ? 'Copied' : 'Copy prompt'"
          theme="gray"
          variant="solid"
          @click="copy"
        />
        <span aria-live="polite" class="sr-only">{{ copied ? 'Prompt copied' : '' }}</span>
        <Button
          aria-controls="settings-setup-prompt"
          :aria-expanded="promptOpen"
          theme="gray"
          variant="ghost"
          @click="promptOpen = !promptOpen"
        >
          <span class="text-p-sm text-ink-gray-6">{{ promptOpen ? 'Hide the prompt' : 'See the prompt' }}</span>
          <template #suffix>
            <span
              aria-hidden="true"
              class="size-3.5 text-ink-gray-6"
              :class="promptOpen ? 'lucide-chevron-up' : 'lucide-chevron-down'"
            />
          </template>
        </Button>
      </div>
      <!-- Wraps, never scrolls sideways. `break-words` keeps words whole and still breaks the token. The right padding
           keeps the text clear of Show token. -->
      <div v-if="promptOpen" id="settings-setup-prompt" class="relative mt-3">
        <pre
          class="whitespace-pre-wrap break-words rounded-4 bg-surface-base p-3 pr-28 font-mono text-p-xs text-ink-gray-8"
          >{{ shown }}</pre
        >
        <Button
          class="absolute right-1.5 top-1.5"
          :icon-left="revealed ? 'lucide-eye-off' : 'lucide-eye'"
          :label="revealed ? 'Hide token' : 'Show token'"
          theme="gray"
          variant="ghost"
          @click="revealed = !revealed"
        />
      </div>
      <!-- Paste the prompt into claude.ai and the model says it cannot add an MCP server, so one sentence explains why
           without leaving the panel. -->
      <p class="mt-3 text-p-sm text-ink-gray-5">
        A claude.ai custom connector cannot reach Sketch. It sends a URL only, with no Authorization header.
      </p>
    </div>

    <div class="mt-6 border-t border-outline-gray-1">
      <SettingsRow
        description="A new token stops every connected agent until you set each one up again."
        title="Token"
      >
        <Button
          label="Regenerate"
          :loading="regenerate.loading"
          theme="red"
          variant="subtle"
          @click="askToRegenerate"
        />
      </SettingsRow>
    </div>
  </div>
</template>
