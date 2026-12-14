<script setup lang="ts">
/**
 * Settings > Agents: which agent apps use this Sketch, the setup prompt that connects one, and the token behind it.
 *
 * One user, one token, shared by every app. Each app names itself when it connects (MCP `clientInfo`), so the panel
 * lists them, most recent first, with when each last called (`sketch/agents.py`). That tells the person their setup
 * worked, and what a Regenerate would break.
 *
 * The setup prompt covers every client. The per-client facts live inside `SETUP_PROMPT`, which the user's own agent
 * reads: it knows which client it runs in.
 *
 * The token is never in a field. It appears once, inside the prompt, and only when the prompt is open; even then it
 * reads as bullets until the person asks to see it.
 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Button, SettingsRow, dialog, toast, useCall } from 'frappe-ui'
import AgentLogo from './AgentLogo.vue'
import { agents as agentLogos } from '../agents'
import { usePoll } from '../poll'
import { fillPrompt, SETUP_PROMPT } from '../setupPrompt'
import { agentToken, connectedAgents, copyText, errorText, method, session } from '../store'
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
 * The connected apps, named. Only a good token on /mcp writes a row, so the list is the honest signal that an agent
 * arrived; empty means none has yet (and Regenerate empties it, because the old token is dead).
 */
const rows = computed(() =>
  connectedAgents.value.map((row) => ({ ...row, svg: row.logo ? agentLogos[row.logo].logo : '' })),
)

/**
 * With an agent connected, setup is a second-time task, so it folds behind "Add an agent" and starts folded each time
 * the panel opens. First use keeps it open, with no button: setting up is the only thing to do there. An agent that
 * arrives while First use shows (the poll) leaves it open, so the person who just pasted the prompt keeps it.
 */
const addOpen = ref(false)
const setupShown = computed(() => !rows.value.length || addOpen.value)
/** True while the panel shows First use from loaded data, not merely before the first answer arrives. */
const firstUse = computed(() => Boolean(agentToken.data ?? session.data) && !rows.value.length)
watch(firstUse, (now, before) => {
  if (before && !now && rows.value.length) addOpen.value = true
})

const liveSummary = computed(() => {
  const count = rows.value.length
  return count ? `${count} ${count === 1 ? 'agent' : 'agents'} connected` : ''
})

/**
 * The list only changes on the server, so the panel asks for it while it is open (`poll.ts`, shared with the gallery).
 * It keeps asking after the first agent arrives, so a second app set up with the panel open shows up too. Closing the
 * dialog or leaving the panel unmounts it and the loop stops.
 */
const POLL_MS = 5000

usePoll(
  async () => {
    await agentToken.reload()
    // `reload()` resolves on a failed request, so the error ref is the only signal. False starts the backoff.
    return !agentToken.error
  },
  { interval: POLL_MS },
)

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
    <!-- One row per app, most recent first. Long lists grow the panel, which scrolls, so Token stays reachable. -->
    <ul v-if="rows.length" aria-label="Connected agents" class="divide-y divide-outline-gray-1">
      <li v-for="row in rows" :key="row.name" class="flex items-center gap-3 py-3">
        <span
          aria-hidden="true"
          class="flex size-8 shrink-0 items-center justify-center rounded-4 bg-surface-gray-2 text-ink-gray-7"
        >
          <AgentLogo v-if="row.svg" class="size-4" :svg="row.svg" />
          <span v-else class="size-4" :class="row.icon" />
        </span>
        <div class="min-w-0">
          <p class="truncate text-base-medium text-ink-gray-8">{{ row.name }}</p>
          <p class="mt-0.5 truncate text-p-sm text-ink-gray-5">Last used {{ row.ago }}</p>
        </div>
      </li>
    </ul>
    <p v-else class="flex items-center gap-2 py-3 text-p-base text-ink-gray-5">
      <span aria-hidden="true" class="size-2 shrink-0 rounded-full bg-surface-gray-4" />
      <span class="truncate">No agent has connected yet.</span>
    </p>
    <!-- Only the count is live. The "N seconds ago" lines change on every poll, and a live list would read them out
         each time. -->
    <span class="sr-only" role="status">{{ liveSummary }}</span>

    <Button
      v-if="rows.length"
      aria-controls="settings-connect"
      :aria-expanded="addOpen"
      class="-ml-2 mt-1"
      theme="gray"
      variant="ghost"
      @click="addOpen = !addOpen"
    >
      <span class="text-p-sm text-ink-gray-6">Add an agent</span>
      <template #suffix>
        <span
          aria-hidden="true"
          class="size-3.5 text-ink-gray-6"
          :class="addOpen ? 'lucide-chevron-up' : 'lucide-chevron-down'"
        />
      </template>
    </Button>

    <div v-if="setupShown" id="settings-connect" class="mt-3">
      <h3 v-if="!rows.length" class="text-base-medium text-ink-gray-8">Connect an agent</h3>
      <p class="text-p-base text-ink-gray-6" :class="{ 'mt-1': !rows.length }">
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
           keeps the text clear of Show token. A gray box, the same as the old Settings page; in dark the dialog itself
           is `surface-gray-1`, so the box steps up to gray-2 to stay visible. -->
      <div v-if="promptOpen" id="settings-setup-prompt" class="relative mt-3">
        <pre
          class="whitespace-pre-wrap break-words rounded-4 bg-surface-gray-1 p-3 pr-28 font-mono text-p-xs text-ink-gray-8 dark:bg-surface-gray-2"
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
