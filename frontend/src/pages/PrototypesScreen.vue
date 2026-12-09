<script setup lang="ts">
/**
 * Prototypes: the Prototype gallery (spec 11, decisions 69 to 72).
 *
 * No visible title (decision 79): one toolbar row, then one grid of cards,
 * newest update first: the user's own and the ones shared with them.
 * Shared is what somebody invited them to, plus what they only commented on.
 * Tabs "All · Mine · Shared" show whenever there is at least one prototype, so
 * Shared is findable before anything is shared, and a search sits beside them
 * once the tab holds more than ten. The page opens on
 * Mine, unless the person has nothing of their own yet: then it opens on All, so
 * the shared ones show instead of an empty Mine.
 *
 * The screen also polls, because this is the screen a new user watches while
 * the agent writes its first Prototype. See the polling block below.
 *
 * First use takes the place of the grid (`FirstUseConnect.vue`): connect the
 * agent, wait for it, watch it build, then open what it built. See `firstUse`.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Button, Skeleton, TabButtons, TextInput, useCall } from 'frappe-ui'
import FirstUseConnect from '../components/FirstUseConnect.vue'
import NewPrototypeDialog from '../components/NewPrototypeDialog.vue'
import PrototypeCard from '../components/PrototypeCard.vue'
import SharedCard from '../components/SharedCard.vue'
import { usePoll } from '../poll'
import { agentToken, conversationPrototypes, method, prototypes, session, sharedPrototypes } from '../store'
import type { ConnectStep, Prototype, SharedPrototype } from '../types'

const showPicker = ref(false)

const items = computed(() => prototypes.data ?? [])

/**
 * Prototypes somebody invited this user to, then the ones this user commented on or was mentioned in and neither
 * owns nor edits. A prototype in both reads once, as the invitation.
 */
const shared = computed(() => {
  const invited = sharedPrototypes.data ?? []
  const named = new Set(invited.map((row) => row.name))
  const talked = (conversationPrototypes.data ?? []).filter((row) => !named.has(row.name))
  return [
    ...invited.map((row) => ({ row, conversation: false })),
    ...talked.map((row) => ({ row, conversation: true })),
  ]
})

type Tab = 'all' | 'mine' | 'shared'

const route = useRoute()
const router = useRouter()

/**
 * The tab is in the address, so a reload and a link keep it: `?tab=all`, `?tab=shared`, `?tab=mine`, or no parameter
 * for the tab the page opens on (`landing`). An old `?tab=mine` link still selects Mine and is left as it is.
 */
const requested = computed<Tab | null>(() => {
  const tab = route.query.tab
  return tab === 'all' || tab === 'mine' || tab === 'shared' ? tab : null
})

/**
 * The tab with no parameter: Mine, or All for a person with nothing of their own but something shared. Picked once,
 * when the first lists land (the tab row and the grid wait for them, see `firstLoad`), so it never flips under the
 * person, not even when their first own prototype arrives later.
 */
const landing = ref<Tab>('mine')

/** There is no Shared tab to land on while there are no tabs, so a stale `?tab=shared` reads as Mine. */
const tab = computed<Tab>(() => {
  if (requested.value === 'shared' && !showTabs.value) return 'mine'
  return requested.value ?? landing.value
})

/** The tab the page opens on needs no parameter; any other is written out, so the address always says what shows. */
const tabModel = computed<Tab>({
  get: () => tab.value,
  set: (value) => {
    const { tab: _drop, ...rest } = route.query
    router.replace({ query: value === landing.value ? rest : { ...rest, tab: value } })
  },
})

/** Nothing of the person's own and nothing shared: the gallery's first use. */
const setup = computed(() => !items.value.length && !shared.value.length)

/** At least one prototype, of their own or shared. An empty gallery has nothing to switch between. */
const showTabs = computed(() => !setup.value)

const counts = computed<Record<Tab, number>>(() => ({
  all: items.value.length + shared.value.length,
  mine: items.value.length,
  shared: shared.value.length,
}))

const tabs: { value: Tab; label: string }[] = [
  { value: 'all', label: 'All' },
  { value: 'mine', label: 'Mine' },
  { value: 'shared', label: 'Shared' },
]

/** The cards of the tab, newest update first across both kinds. `modified` is the tree's own stamp. */
const tabItems = computed(() => {
  const mine = items.value.map((row) => ({ row, shared: false, conversation: false }))
  const others = shared.value.map((one) => ({ row: one.row, shared: true, conversation: one.conversation }))
  const rows = tab.value === 'mine' ? mine : tab.value === 'shared' ? others : [...mine, ...others]
  return rows.sort((a, b) => (b.row.modified ?? '').localeCompare(a.row.modified ?? ''))
})

/** The search appears once the tab holds more than ten, and filters by title. */
const SEARCH_ABOVE = 10
const query = ref('')
const showSearch = computed(() => tabItems.value.length > SEARCH_ABOVE)
const needle = computed(() => (showSearch.value ? query.value.trim() : ''))
const visible = computed(() =>
  needle.value
    ? tabItems.value.filter((one) => one.row.title.toLowerCase().includes(needle.value.toLowerCase()))
    : tabItems.value,
)


/**
 * True until the first list lands. It latches, and it is not a computed over
 * `prototypes.loading`.
 *
 * `reload()` is `useFetch.execute`, which sets `isFetching` back to true and
 * `isFinished` back to false on every call (frappe-ui
 * data-fetching/useCall/useCall.ts, `reload: execute`). A computed over those
 * flags would swap the loaded grid for skeleton cards on every poll and on
 * every card action.
 */
const settled = ref(false)
const firstLoad = computed(() => !settled.value || !sharedSettled.value)

/**
 * The first answer of all three lists, not only the owned one: the tabs and the grid's first row both depend on what
 * is shared, so waiting for it keeps the page from growing a tab row under the pointer.
 */
const sharedSettled = ref(false)
watch(
  () => [sharedPrototypes.isFinished, conversationPrototypes.isFinished],
  ([invited, talked]) => {
    if (invited && talked) sharedSettled.value = true
  },
  { immediate: true },
)

/**
 * True once an agent has called /mcp with a good token (plan v2, step 1.5).
 *
 * Read from `session`, and from `agentToken` once the connect card has loaded it, never by calling `get_agent_token`
 * to find out: that call mints a token as a side effect, and rendering a screen must never mint one. `has_token` is the
 * wrong signal for the same reason. A prototype of their own also says an agent got in.
 */
const connected = computed(() =>
  Boolean(agentToken.data?.last_used || session.data?.last_used || items.value.length),
)

/** True from "Copy prompt" until the agent arrives. The poll reads the token while it is set. */
const waiting = ref(false)

/**
 * The empty state says the one thing a person must do next, and only that. Sketch has no editor, so an empty gallery
 * is normal, not an error. Connected with nothing yet, it carries the one create action itself (`emptyHere`).
 */
const emptyTitle = computed(() => {
  if (setup.value && connected.value) return 'Create your first prototype'
  if (tab.value === 'shared') return 'No shared prototypes yet'
  return tab.value === 'mine' && shared.value.length ? 'No prototypes of your own yet' : 'No prototypes yet'
})
const emptyBody = computed(() => {
  if (tab.value === 'shared') return 'Prototypes other people share with you show up here.'
  if (!connected.value) return 'Sketch has no editor. Connect an agent first, then ask it to build something.'
  return setup.value
    ? 'Describe it and your agent builds it.'
    : 'Sketch has no editor. Your own agent writes the prototypes over MCP.'
})

/** The empty state carries its own New prototype button, so the toolbar's steps aside. */
const emptyHere = computed(() => connected.value && !tabItems.value.length && tab.value !== 'shared')

// ------------------------------------------------------------------ first use
// Until the first prototype is open, the gallery is a short guided column instead of a grid:
//
// - Not connected: no agent has reached /mcp. The connect card.
// - Waiting: "Copy prompt" was clicked and still no agent. The card, and a waiting line under it.
// - Connected, nothing built: the ordinary empty state, "Create your first prototype".
// - Building: the only prototype is still being written. Either the agent made it over MCP and has not committed yet
//   (`committed` false), or this person is watching their first one and the agent has written since its last commit.
//   Either only while the agent wrote in the last half hour (`building`), so a build it abandoned does not spin forever.
// - Arrival: the first prototype is committed. Its card with Open, until it is opened or removed.
//
// Arrival needs to know that this person was in first use, and that they have not opened it yet. The server keeps
// neither, so the browser does, per user: "watching" from the first time this screen showed first use, "done" once
// Open was clicked. Without the mark a person who has had one prototype for weeks would be greeted as new.

type FirstUseMark = 'watching' | 'done'

const markKey = computed(() => `sketch-first-use:${session.data?.user ?? ''}`)
const mark = ref<FirstUseMark | null>(null)

function readMark(key: string): FirstUseMark | null {
  try {
    const value = window.localStorage.getItem(key)
    return value === 'watching' || value === 'done' ? value : null
  } catch {
    return null
  }
}

function setMark(value: FirstUseMark): void {
  mark.value = value
  try {
    window.localStorage.setItem(markKey.value, value)
  } catch {
    // A blocked store only means the arrival may not show again after a reload.
  }
}

watch(markKey, (key) => (mark.value = readMark(key)), { immediate: true })

/** The person's only prototype, while nothing is shared with them. */
const only = computed(() => (items.value.length === 1 && !shared.value.length ? items.value[0] : null))

const firstUse = computed<'Not connected' | ConnectStep | null>(() => {
  if (firstLoad.value) return null
  if (setup.value) return connected.value ? null : waiting.value ? 'Waiting' : 'Not connected'
  const first = only.value
  if (!first) return null
  if (first.building && (!first.committed || mark.value === 'watching')) return 'Building'
  return mark.value === 'watching' ? 'Arrival' : null
})

watch(
  () => !firstLoad.value && (setup.value || firstUse.value === 'Building'),
  (inFirstUse) => {
    if (inFirstUse && !mark.value) setMark('watching')
  },
  { immediate: true },
)

// The connect card needs the token for its prompt. Only while the card is on screen, so it is minted only there.
watch(
  () => firstUse.value === 'Not connected' || firstUse.value === 'Waiting',
  (card) => {
    if (card && !agentToken.data?.token) agentToken.reload()
  },
  { immediate: true },
)

/** Open the first prototype in a new tab, like every other way into the Viewer, and end the arrival. */
function openFirst(): void {
  const first = only.value
  if (!first) return
  setMark('done')
  window.open(first.viewer_path, '_blank', 'noopener')
}

// ------------------------------------------------------------------ polling
// A Prototype the agent has just written must appear here without a reload
// (finding 2.1). This is the moment the user is watching to learn whether the
// connection worked, and a screen that says nothing happened reads as a
// failure.
//
// Four seconds, not the Viewer's two (`runtime/viewer/boot.js`, POLL_MS): the
// Viewer's poller answers from a stat walk over one tree, while
// `list_prototypes` loads every Prototype the user owns and counts the files
// in each (`sketch/api.py`, `_row`).
//
// One request per list each tick, plus one more only when that list moved. The
// loop used to reload `session` on every tick too, so an unconnected user, who
// is exactly the user that leaves this screen open, paid two requests every
// four seconds. `connected` is read once at boot instead (`App.vue`,
// `session.reload()`), and the token is read on a tick only between "Copy
// prompt" and the agent's first request (`waiting`).
//
// The backoff and the visibility rule live in `poll.ts`.
const POLL_MS = 4000

/**
 * A list's poll: its own reader, and the list it last committed.
 *
 * The reader hits the same endpoint as the store's list and writes a separate
 * copy of the answer, which the poll then compares. It cannot be the store's
 * `reload()`: that commits the answer before anyone can look at it, and
 * `reload()` is `useFetch.execute`, so every poll would also flip `isFetching`
 * and `isFinished` under the whole screen.
 *
 * It cannot be `call()` either. `call` is POST-only and unwraps
 * `response.message`, while `/api/v2/method/...` answers `{"data": ...}`
 * (frappe-ui utils/frappeRequest.ts, `transformResponse`), so it would read
 * `undefined` on every poll.
 *
 * `signature` is the list the store currently holds, serialised. The poll
 * compares against it and writes nothing when it matches.
 *
 * The Viewer compares one revision string (`sketch.api.prototype_revision`).
 * There is no list-wide equivalent, so the payload is the revision: it
 * carries `modified`, `is_public` and the file count for every row, which is
 * everything a card draws.
 *
 * The comparison is what keeps the grid still. `prototypes.data` is a
 * computed over the fetch response, so committing an identical payload still
 * hands every PrototypeCard a fresh prop object, which recomputes its menu
 * options and rebuilds an open Dropdown under the pointer.
 *
 * Only the store's own data writes it, so the baseline is always something
 * the user has seen. Seeding it from the first poll instead would swallow any
 * write made between mount and that poll: the new row would arrive, become
 * the baseline, and never be committed.
 *
 * The check answers `false` when the read failed and `null` when the screen
 * went while it was out. `reload()` resolves rather than rejects on a failed
 * request (@vueuse/core `useFetch.execute`, called with `throwOnFailed`
 * unset), so the error ref is the only signal that the answer is not real.
 */
function useChangeProbe<T>(list: { data: T[] | undefined | null; reload: () => Promise<unknown> }, name: string) {
  const probe = useCall<T[]>({ url: method(name), immediate: false })
  let signature = ''
  watch(
    () => list.data,
    (rows) => {
      signature = JSON.stringify(rows ?? [])
    },
    { immediate: true },
  )
  return async (alive: () => boolean): Promise<boolean | null> => {
    const rows = await probe.reload()
    // The screen may have gone while the request was out. Commit nothing to a
    // store the next screen also reads.
    if (!alive()) return null
    if (probe.error || !rows) return false
    // The second request costs one extra list only when something actually
    // moved, and it keeps the store the single writer of the list.
    if (JSON.stringify(rows) !== signature) await list.reload()
    return true
  }
}

// Owned prototypes; an invitation arrives the same way, and so does a reply or a mention.
const checks = [
  useChangeProbe<Prototype>(prototypes, 'list_prototypes'),
  useChangeProbe<SharedPrototype>(sharedPrototypes, 'shared_prototypes'),
  useChangeProbe<SharedPrototype>(conversationPrototypes, 'conversations'),
]

watch(
  () => prototypes.isFinished,
  (done) => {
    if (done) settled.value = true
  },
  { immediate: true },
)

// `flush: 'pre'` (the default) runs this before the first render of the loaded page, so the tab row and the grid
// never show the other tab first. `firstLoad` turns false once and never back, so this picks once.
watch(
  firstLoad,
  (loading) => {
    if (loading) return
    landing.value = !items.value.length && shared.value.length ? 'all' : 'mine'
  },
  { immediate: true },
)

// The gallery never retires its poll: a Prototype can arrive at any moment,
// including long after the first one. `poll.ts` owns the timer, the backoff
// and the visibility rule.
usePoll(
  async (alive) => {
    // Every list is read on every tick. A failed read leaves that list as it
    // is, because the rows on screen are the last good answer, and reports
    // false (silent, like the Viewer's poller) so the poll backs off.
    let ok = true
    if (waiting.value && !connected.value) {
      await agentToken.reload()
      if (!alive()) return
      // `reload()` resolves on a failed request, so the error ref is the only signal.
      ok = !agentToken.error
    }
    for (const check of checks) {
      const read = await check(alive)
      if (read === null) return
      ok &&= read
    }
    return ok
  },
  { interval: POLL_MS },
)

onMounted(() => {
  if (!prototypes.isFinished) prototypes.reload()
  sharedPrototypes.reload()
  conversationPrototypes.reload()
})
</script>

<template>
  <!-- No visible title: the top bar's "My prototypes" already names the page. Screen readers still get one. -->
  <h1 class="sr-only">Prototypes</h1>

  <div class="px-3 pb-10 pt-6 sm:px-5">
    <!--
      One toolbar: the tabs on the left; the search (once the tab holds more than ten) and "New prototype" on the right
      edge. All 28px, so the row is one height whatever is in it. With no prototype at all there are no tabs.

      "New prototype" is the one action on this screen (DESIGN.md principle 3), and there is always exactly one: here,
      or in the empty state below while a connected person has nothing in the tab (`emptyHere`). An empty gallery then
      has no toolbar at all. It waits for the first list only so the row does not offer an action over skeleton cards,
      and first use has no toolbar: its column is the whole page.
    -->
    <div
      v-if="!firstLoad && !firstUse && !(emptyHere && setup)"
      class="mb-4 flex flex-wrap items-center justify-between gap-x-3 gap-y-2"
    >
      <TabButtons v-if="showTabs" v-model="tabModel" :options="tabs" size="sm">
        <template #suffix="{ button }">
          <span class="ml-1 tabular-nums text-ink-gray-5">{{ counts[button.value as Tab] }}</span>
        </template>
      </TabButtons>
      <div class="ml-auto flex min-w-0 items-center gap-2">
        <TextInput
          v-if="showSearch"
          v-model="query"
          class="w-40 sm:w-64"
          aria-label="Search prototypes"
          placeholder="Search prototypes"
        >
          <template #prefix><span class="lucide-search size-4 text-ink-gray-5" aria-hidden="true" /></template>
        </TextInput>
        <Button
          v-if="!emptyHere"
          icon-left="lucide-plus"
          label="New prototype"
          theme="gray"
          variant="subtle"
          @click="showPicker = true"
        />
      </div>
    </div>

    <!--
      Every placeholder repeats the loaded card's own height and margin classes
      and replaces only the text, so the grid does not resize when the rows
      arrive (finding 4.2). The blocks match PrototypeCard.vue one for one:
      the picture, then the `h-7` and `h-5` rows.

      Those heights are load-bearing, not decoration. The card was four rows
      once, and this block kept its four after the card became two, so the
      placeholder measured 124px below the picture against the card's 68px and
      the whole grid rose 56px a row when the list landed. Change a row here
      only with the matching rows in `PrototypeCard.vue` and `SharedCard.vue`.
    -->
    <div v-if="firstLoad" class="grid gap-6 md:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4">
      <div v-for="n in 3" :key="n">
        <Skeleton class="aspect-[16/10] w-full rounded-6" />
        <div class="mt-3 flex h-7 items-center"><Skeleton class="h-4 w-40" /></div>
        <div class="flex h-5 items-center"><Skeleton class="h-3.5 w-28" /></div>
      </div>
    </div>

    <FirstUseConnect
      v-else-if="firstUse"
      :prototype="only"
      :step="firstUse"
      @copy="waiting = true"
      @open="openFirst"
    />

    <!--
      Icon to title 12px, title to line 4px, line to the button 24px. The button is solid: it is the one action of a
      page that has nothing else on it.
    -->
    <div v-else-if="!tabItems.length" class="flex flex-col items-center justify-center gap-3 py-16 text-center">
      <span class="grid size-12 place-items-center rounded-full bg-surface-gray-2 text-ink-gray-5">
        <span class="lucide-panels-top-left size-6" aria-hidden="true" />
      </span>
      <div class="flex flex-col items-center gap-1">
        <p class="text-base-medium text-ink-gray-8">{{ emptyTitle }}</p>
        <p class="max-w-sm text-p-sm text-ink-gray-5">{{ emptyBody }}</p>
      </div>
      <Button
        v-if="emptyHere"
        class="mt-3"
        icon-left="lucide-plus"
        label="New prototype"
        theme="gray"
        variant="solid"
        @click="showPicker = true"
      />
    </div>

    <div
      v-else-if="!visible.length"
      class="flex flex-col items-center justify-center gap-3 py-16 text-center"
    >
      <p class="text-base-medium text-ink-gray-8">No prototypes match "{{ needle }}"</p>
      <Button label="Clear search" variant="ghost" @click="query = ''" />
    </div>

    <!--
      One column on a phone, two from md, three from lg, four from 2xl. The
      shell's column is 1240px (App.vue), and the top bar is as wide, so the
      mark and the title stay on one line. A card scales a 1280px iframe's
      picture to its own width, and three across at 1240px is still 390px, the
      smallest the picture stays readable at.
    -->
    <div v-else class="grid gap-6 md:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4">
      <template v-for="one in visible" :key="one.row.name">
        <SharedCard v-if="one.shared" :prototype="one.row" :conversation="one.conversation" />
        <PrototypeCard
          v-else
          :prototype="one.row"
          @changed="prototypes.reload()"
          @removed="prototypes.reload()"
        />
      </template>
    </div>
  </div>

  <NewPrototypeDialog v-model:open="showPicker" @created="prototypes.reload()" />
</template>
