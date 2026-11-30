<script setup lang="ts">
/**
 * /feed: every public Prototype on the site, newest first.
 *
 * It is the front door. `sketch/www/sketch.py` sends a signed-out visitor at
 * `/` here, so a Guest is served the bundle for the public routes and for no
 * other (`router.ts`, `meta.public`).
 *
 * No page title and no count line for a signed-in reader. The grid is the page: a heading that said
 * "Public prototypes" over a wall of public prototypes, and a line under it
 * that counted them, both said what the reader could already see.
 *
 * The one thing a Guest cannot see is what Sketch is, so a small hero stays above
 * the grid, only while there is no session: what it is, the one way in, and
 * what is new. Past ten public prototypes a search and an owner picker sit
 * above the grid, and the two filters combine.
 *
 * The cards come from `sketch.api.public_prototypes` in batches of 24
 * (`feed.ts`). The next batch loads on its own as the reader nears the end of
 * the grid: no button, no page numbers, and nothing at the end of the list.
 * The search and the owner picker filter on the server, over every public
 * Prototype, not over the cards already loaded.
 */
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { Avatar, Button, Combobox, TextInput } from 'frappe-ui'
import FeedCard from '../components/FeedCard.vue'
import FeedCardSkeleton from '../components/FeedCardSkeleton.vue'
import { openWhatsNew } from '../whatsnew'
import { continueWithProvider, sessionSettled, signedIn } from '../store'
import {
  feedFailed,
  feedFilters,
  feedItems,
  feedLoadFailed,
  feedLoadingMore,
  feedOwners,
  feedOwnersFailed,
  feedOwnersSettled,
  feedRestarting,
  feedSettled,
  hasMore,
  key,
  loadFeedOwners,
  loadMoreFeed,
  restartFeed,
  retryFirst,
  retryMore,
} from '../feed'

// Served by Frappe, not bundled: the same path the top bar's mark uses.
const logo = '/assets/sketch/images/sketch-logo.svg'

const items = computed(() => feedItems.value)

/**
 * True until the first batch lands, and for a signed-in reader until the owner
 * picker's list does too, so the toolbar and the grid arrive together.
 */
const firstLoad = computed(() => !feedSettled.value || (signedIn.value && !feedOwnersSettled.value))

/**
 * The front-door block, and when it is drawn.
 *
 * Both conditions matter. `sessionSettled` keeps it off the screen until the
 * session read has answered, so a signed-in reader never meets a Sign in
 * button that then disappears under the pointer.
 */
const showIntro = computed(() => sessionSettled.value && !signedIn.value)

/**
 * The toolbar shows to a signed-in reader whenever there is anything public; a signed-out visitor gets the hero and
 * the grid only. "Anything public" is the owner list, not the cards on screen, so a search that matches nothing keeps
 * its own search box.
 */
const query = ref('')
const owner = ref<string | null>(null)
//
// A first load that failed keeps the toolbar too: nobody knows yet whether anything is public, and the search is a way
// to try again. So does a people list that failed, with the picker disabled. `holdToolbar` keeps it through a retry,
// which clears the failure before its answer is in.
const holdToolbar = ref(false)
const showFilters = computed(
  () =>
    signedIn.value &&
    (feedOwners.value.length > 0 || feedOwnersFailed.value || feedLoadFailed.value || holdToolbar.value),
)

const ownerOptions = computed(() => [
  { type: 'custom' as const, key: 'anyone', label: 'Anyone', onClick: () => (owner.value = null) },
  ...feedOwners.value.map((one) => ({
    label: one.full_name,
    value: one.username,
    username: one.username,
    image: one.user_image,
    count: one.count,
  })),
])

/** The filters the grid answers right now: what was last sent, not what is being typed. */
const filtered = computed(() => Boolean(feedFilters.value.search || feedFilters.value.owner))

const nothingMatches = computed(() => {
  const { search, owner: who } = feedFilters.value
  const name = feedOwners.value.find((one) => one.username === who)?.full_name ?? who
  if (search && who) return `No prototypes by ${name} match "${search}"`
  if (search) return `No prototypes match "${search}"`
  return `No prototypes by ${name}`
})

function clearFilters(): void {
  query.value = ''
  owner.value = null
}

/**
 * Typing waits for a pause before it asks the server; picking an owner asks at once. Either starts again from the
 * first batch. A Guest has no toolbar, so their filters are always empty.
 */
const TYPING_MS = 300
let typing: number | undefined

function applyFilters(): void {
  window.clearTimeout(typing)
  const wanted = { search: showFilters.value ? query.value.trim() : '', owner: showFilters.value ? owner.value : null }
  const shown = feedFilters.value
  if (wanted.search === shown.search && wanted.owner === shown.owner && feedSettled.value) return
  restartFeed(wanted).then(fillViewport)
}

watch(query, () => {
  window.clearTimeout(typing)
  typing = window.setTimeout(applyFilters, TYPING_MS)
})
watch(owner, applyFilters)

// ------------------------------------------------------ the next batch
// A sentinel under the grid. It enters the observer's box 600px before it
// reaches the screen, which is when the next batch is asked for. The observer
// only reports a change, so after each batch lands the sentinel is measured
// again: a tall screen whose first 24 cards do not reach the bottom keeps
// loading until they do, and the 24th card of an exact batch asks for nothing.
//
// The shell scrolls inside its own column (`App.vue`), not the window, so that
// column is the observer's root: a margin on the window would be clipped by it.
const AHEAD_PX = 600
const sentinel = ref<HTMLElement | null>(null)
let observer: IntersectionObserver | undefined

function scroller(element: HTMLElement): HTMLElement | null {
  for (let node = element.parentElement; node; node = node.parentElement) {
    if (/(auto|scroll)/.test(getComputedStyle(node).overflowY)) return node
  }
  return null
}

function nearEnd(): boolean {
  const element = sentinel.value
  if (!element) return false
  const bottom = scroller(element)?.getBoundingClientRect().bottom ?? window.innerHeight
  return element.getBoundingClientRect().top < bottom + AHEAD_PX
}

function observe(element: HTMLElement): void {
  observer?.disconnect()
  observer = new IntersectionObserver(
    (entries) => {
      if (entries.some((entry) => entry.isIntersecting)) fillViewport()
    },
    { root: scroller(element), rootMargin: `0px 0px ${AHEAD_PX}px 0px` },
  )
  observer.observe(element)
}

async function fillViewport(): Promise<void> {
  await nextTick()
  // One caller loads at a time; any other returns at once and leaves the loop to it.
  while (hasMore() && !feedLoadingMore.value && !feedRestarting.value && nearEnd()) {
    await loadMoreFeed()
    await nextTick()
  }
}

watch(sentinel, (element) => {
  if (element) observe(element)
  else observer?.disconnect()
})

async function tryAgain(): Promise<void> {
  await retryMore()
  await fillViewport()
}

async function tryFirstAgain(): Promise<void> {
  holdToolbar.value = showFilters.value
  try {
    await retryFirst()
  } finally {
    holdToolbar.value = false
  }
  await fillViewport()
}

onMounted(() => {
  if (sentinel.value) observe(sentinel.value)
  // Back on the screen with the filters it left empty: what was loaded stays, as it did with the single listing.
  if (!feedSettled.value || filtered.value) restartFeed({ search: '', owner: null }).then(fillViewport)
  else fillViewport()
})

onUnmounted(() => {
  observer?.disconnect()
  window.clearTimeout(typing)
})

// The picker's list is only drawn for a signed-in reader, and the session can answer after the screen mounts.
watch(
  signedIn,
  (yes) => {
    if (yes) loadFeedOwners()
  },
  { immediate: true },
)
</script>

<template>
  <!--
    No PageHeader. The gallery has one because it carries a title and the New
    prototype action; this page has neither, so for a signed-in reader the grid
    starts at the same `pt-6` the gallery body uses and the top bar's rule is
    the only line above it.

    The Guest hero. Centred, short, and over the grid, so the prototypes stay
    the point of the page: at 1440x900 the first row starts in the top half.

    "Continue with GitHub" is the only way in, so it covers sign-up too and no
    helper line follows it. It goes straight to the provider when the site has
    one (`continueWithProvider`). "See what's new" opens the What's new modal,
    which a Guest may open by hand and never sees on its own. On a phone the two buttons stack, full width, in the same
    order.
  -->
  <section v-if="showIntro" class="px-3 py-12 text-center sm:px-5 sm:py-16">
    <img alt="" aria-hidden="true" class="mx-auto mb-4 size-10 dark:invert" :src="logo" />
    <h1 class="text-2xl-semibold text-ink-gray-8">Design with your agent</h1>
    <p class="mx-auto mt-2 max-w-[560px] text-p-base text-ink-gray-6">
      Sketch renders frappe-ui prototypes that your own agent writes over MCP.
    </p>
    <div class="mt-5 flex flex-col justify-center gap-2 sm:flex-row">
      <Button theme="gray" variant="solid" @click="continueWithProvider">
        <template #prefix>
          <svg aria-hidden="true" class="size-4" fill="currentColor" viewBox="0 0 16 16">
            <path
              d="M8 0c4.42 0 8 3.58 8 8a8.013 8.013 0 0 1-5.45 7.59c-.4.08-.55-.17-.55-.38 0-.27.01-1.13.01-2.2 0-.75-.25-1.23-.54-1.48 1.78-.2 3.65-.88 3.65-3.95 0-.88-.31-1.59-.82-2.15.08-.2.36-1.02-.08-2.12 0 0-.67-.22-2.2.82-.64-.18-1.32-.27-2-.27-.68 0-1.36.09-2 .27-1.53-1.03-2.2-.82-2.2-.82-.44 1.1-.16 1.92-.08 2.12-.51.56-.82 1.28-.82 2.15 0 3.06 1.86 3.75 3.64 3.95-.23.2-.44.55-.51 1.07-.46.21-1.61.55-2.33-.66-.15-.24-.6-.83-1.23-.82-.67.01-.27.38.01.53.34.19.73.9.82 1.13.16.45.68 1.31 2.69.94 0 .67.01 1.3.01 1.49 0 .21-.15.45-.55.38A7.995 7.995 0 0 1 0 8c0-4.42 3.58-8 8-8Z"
            />
          </svg>
        </template>
        Continue with GitHub
      </Button>
      <Button label="See what's new" theme="gray" variant="outline" @click="openWhatsNew" />
    </div>
  </section>

  <div class="px-3 pb-10 sm:px-5" :class="showIntro ? '' : 'pt-6'">
    <!--
      The toolbar, signed in and whenever anything is public, on the left: a search by title,
      then an owner picker (avatar, name, and how many they have public), both 28px. On a phone each takes its own line.
    -->
    <div v-if="showFilters" class="mb-4 flex flex-col gap-2 sm:flex-row">
      <TextInput v-model="query" class="w-full sm:w-64" aria-label="Search prototypes" placeholder="Search prototypes">
        <template #prefix><span class="lucide-search size-4 text-ink-gray-5" aria-hidden="true" /></template>
      </TextInput>
      <Combobox
        v-model="owner"
        :disabled="feedOwnersFailed"
        class="w-full sm:w-52"
        :options="ownerOptions"
        placeholder="Anyone"
        trigger="button"
      >
        <template #item-prefix="{ item }">
          <Avatar v-if="item.username" :image="item.image" :label="item.label" size="sm" />
        </template>
        <template #item-suffix="{ item }">
          <span v-if="item.count" class="text-xs tabular-nums text-ink-gray-5">{{ item.count }}</span>
        </template>
      </Combobox>
    </div>

    <!-- The first batch's placeholders. FeedCardSkeleton matches FeedCard.vue row for row. -->
    <div v-if="firstLoad" class="grid gap-6 md:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4">
      <FeedCardSkeleton v-for="n in 4" :key="n" />
    </div>

    <!--
      The first batch failed, on arrival or for new filters. The empty state's own contents, in a dashed box where the
      grid would start, so it sits under the toolbar instead of floating: the grid's edges, the thumbnail's radius, no
      fill.
    -->
    <div
      v-else-if="feedLoadFailed"
      class="flex flex-col items-center justify-center gap-3 rounded-6 border border-dashed border-outline-gray-2 px-4 py-12 text-center sm:py-16"
      role="alert"
    >
      <span
        class="grid size-12 place-items-center rounded-full bg-surface-gray-2 text-ink-gray-5"
      >
        <span class="lucide-cloud-off size-6" aria-hidden="true" />
      </span>
      <!-- The title and its line read as one block: 4px apart. The button sits 16px under the line. -->
      <div class="flex flex-col items-center gap-1">
        <p class="text-base-medium text-ink-gray-8">Couldn't load public prototypes</p>
        <p class="max-w-sm text-p-sm text-ink-gray-5">Check your connection and try again.</p>
      </div>
      <Button class="mt-1" label="Try again" variant="subtle" @click="tryFirstAgain" />
    </div>

    <div
      v-else-if="!items.length && !filtered"
      class="flex flex-col items-center justify-center gap-3 py-16 text-center"
    >
      <span
        class="grid size-12 place-items-center rounded-full bg-surface-gray-2 text-ink-gray-5"
      >
        <span class="lucide-panels-top-left size-6" aria-hidden="true" />
      </span>
      <p class="text-base-medium text-ink-gray-8">No public prototypes yet</p>
      <p class="max-w-sm text-p-sm text-ink-gray-5">
        A prototype lands here when its owner turns on the public link.
      </p>
    </div>

    <div
      v-else-if="!items.length"
      class="flex flex-col items-center justify-center gap-3 py-16 text-center"
    >
      <p class="text-base-medium text-ink-gray-8">{{ nothingMatches }}</p>
      <Button label="Clear search" variant="ghost" @click="clearFilters" />
    </div>

    <!--
      The same grid as the gallery: one column on a phone, two from md, three
      from lg, four from 2xl, in the shell's 1240px column.
    -->
    <template v-else>
      <div v-if="items.length || feedLoadingMore" class="grid gap-6 md:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4">
        <FeedCard v-for="item in items" :key="key(item)" :prototype="item" />
        <!--
          The next batch on its way: the card's own shape, no spinner and no words. Twelve, because a batch of 24 ends
          on a full row and twelve fills whole rows at one, two, three and four columns.
        -->
        <template v-if="feedLoadingMore">
          <FeedCardSkeleton v-for="n in 12" :key="`more-${n}`" />
        </template>
      </div>

      <!--
        A later batch that failed keeps every card above it. One quiet row, at the
        end of the list, where the next cards would have been.
      -->
      <div v-if="feedFailed" class="flex items-center justify-center gap-3 py-8" role="status">
        <p class="text-p-sm text-ink-gray-5">Couldn't load more</p>
        <Button label="Try again" theme="gray" variant="subtle" @click="tryAgain" />
      </div>

      <!-- What the observer watches. Nothing is drawn at the end of the list. -->
      <div ref="sentinel" aria-hidden="true" />
    </template>
  </div>
</template>
