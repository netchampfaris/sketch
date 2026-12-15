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
 * what is new. A signed-in reader gets a search and an owner picker above the
 * grid, and the two filters combine.
 *
 * The picked owner is in the address, `?owner=<username>`, so a link keeps it:
 * /u/<username>/ redirects here with it (`sketch/profile_link.py`). A Guest who
 * arrives that way gets the picker too, so the pick can be cleared. An owner
 * with nothing public is ignored and the page shows everyone.
 *
 * Two tabs lead the page for everyone, Newest and Popular. Popular orders by
 * likes in the last 14 days and holds only what somebody likes. The tab is in
 * the address, `?sort=popular`, so a link keeps it; Newest is the bare address.
 * The search and the owner picker filter either tab.
 *
 * The cards come from `sketch.api.public_prototypes` in batches of 24
 * (`feed.ts`). The next batch loads on its own as the reader nears the end of
 * the grid: no button, no page numbers, and nothing at the end of the list.
 * The search and the owner picker filter on the server, over every public
 * Prototype, not over the cards already loaded.
 */
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Avatar, Button, Combobox, TabButtons, TextInput } from 'frappe-ui'
import FeedCard from '../components/FeedCard.vue'
import FeedCardSkeleton from '../components/FeedCardSkeleton.vue'
import FeedHero from '../components/FeedHero.vue'
import { sessionSettled, signedIn } from '../store'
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
  type FeedSort,
  hasMore,
  key,
  loadFeedOwners,
  loadMoreFeed,
  restartFeed,
  retryFirst,
  retryMore,
} from '../feed'

const items = computed(() => feedItems.value)

/**
 * True until the first batch lands, and until the owner picker's list does too when this reader gets one, so the
 * toolbar and the grid arrive together.
 */
const firstLoad = computed(() => !feedSettled.value || (wantsOwners.value && !feedOwnersSettled.value))

/**
 * The front-door block, and when it is drawn.
 *
 * Both conditions matter. `sessionSettled` keeps it off the screen until the
 * session read has answered, so a signed-in reader never meets a Sign in
 * button that then disappears under the pointer.
 */
const showIntro = computed(() => sessionSettled.value && !signedIn.value)

const route = useRoute()
const router = useRouter()
const query = ref('')

/** The owner the address names, as a username, before anyone has checked they have something public. */
const addressOwner = computed(() => (typeof route.query.owner === 'string' ? route.query.owner : ''))

/**
 * The people list is read for a signed-in reader, who gets the picker, and for anyone whose address names an owner:
 * it is what says whether that owner has anything public.
 */
const wantsOwners = computed(() => signedIn.value || Boolean(addressOwner.value))

/** The owner the address names, when they have anything public. Anyone else in `?owner=` is ignored. */
const picked = computed(() =>
  addressOwner.value ? (feedOwners.value.find((one) => one.username === addressOwner.value) ?? null) : null,
)

const owner = computed(() => picked.value?.username ?? null)

/** The tab, from the address: `?sort=popular`, else Newest. Anything else in `sort` is Newest too. */
const sort = computed<FeedSort>(() => (route.query.sort === 'popular' ? 'popular' : 'newest'))
const sortTabs = [
  { label: 'Newest', value: 'newest' },
  { label: 'Popular', value: 'popular' },
]
/** Picking a tab replaces `?sort=`; Newest drops it. Other parameters stay. */
const sortModel = computed<FeedSort>({
  get: () => sort.value,
  set: (value) => {
    const { sort: _drop, ...rest } = route.query
    router.replace({ query: value === 'popular' ? { ...rest, sort: value } : rest })
  },
})

/** The address is the pick: picking replaces `?owner=`, and clearing drops it. Other parameters stay. */
function setOwner(username: string | null): void {
  const { owner: _drop, ...rest } = route.query
  router.replace({ query: username ? { ...rest, owner: username } : rest })
}

const cameWithOwner = ref(false)
watch(picked, (one) => {
  if (one) cameWithOwner.value = true
}, { immediate: true })

/**
 * The toolbar shows to a signed-in reader whenever there is anything public, and to a Guest who came with an owner
 * in the address. That Guest keeps it after clearing the pick, so it does not vanish under the pointer. Any other
 * signed-out visitor gets the hero and the grid only. "Anything public" is the owner list, not the cards on screen,
 * so a search that matches nothing keeps its own search box.
 *
 * A first load that failed keeps the toolbar too: nobody knows yet whether anything is public, and the search is a way
 * to try again. So does a people list that failed, with the picker disabled. `holdToolbar` keeps it through a retry,
 * which clears the failure before its answer is in.
 */
const holdToolbar = ref(false)
const showFilters = computed(
  () =>
    (signedIn.value || cameWithOwner.value) &&
    (feedOwners.value.length > 0 || feedOwnersFailed.value || feedLoadFailed.value || holdToolbar.value),
)

const pickedCount = computed(() => {
  const count = picked.value?.count ?? 0
  return `${count} public ${count === 1 ? 'prototype' : 'prototypes'}`
})

/**
 * "Everyone" is a real option, picked while nobody is. The button shows a pick's `label`, so this one's label is
 * "Created by" and the list draws its `listLabel`; the Combobox's one `placeholder` is left to the search box. The
 * search matches `label`. The value cannot be a username, which is `[a-z0-9-]`.
 */
const ANYONE = '__anyone__'
const pickerValue = computed<string>({
  get: () => owner.value ?? ANYONE,
  set: (value) => setOwner(value === ANYONE ? null : value),
})

const ownerOptions = computed(() => [
  { label: 'Created by', listLabel: 'Everyone', value: ANYONE },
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
  setOwner(null)
}

/**
 * Typing waits for a pause before it asks the server; picking an owner asks at once. Either starts again from the
 * first batch. A Guest has no toolbar, so their search is always empty.
 */
const TYPING_MS = 300
let typing: number | undefined

function applyFilters(): void {
  window.clearTimeout(typing)
  const wanted = wantedFilters()
  const shown = feedFilters.value
  if (wanted.search === shown.search && wanted.owner === shown.owner && wanted.sort === shown.sort && feedSettled.value)
    return
  restartFeed(wanted).then(fillViewport)
}

function wantedFilters(): { search: string; owner: string | null; sort: FeedSort } {
  return { search: showFilters.value ? query.value.trim() : '', owner: owner.value, sort: sort.value }
}

watch(query, () => {
  window.clearTimeout(typing)
  typing = window.setTimeout(applyFilters, TYPING_MS)
})
watch(owner, applyFilters)
watch(sort, applyFilters)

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

onMounted(async () => {
  if (sentinel.value) observe(sentinel.value)
  // The people list runs beside the first batch, except when the address names an owner: that batch is filtered by
  // them, so it waits to learn whether they have anything public.
  const people = wantsOwners.value ? loadFeedOwners() : undefined
  if (addressOwner.value) await people
  // Back on the screen with the filters the address names: what was loaded stays when it answers the same ones.
  const wanted = wantedFilters()
  const shown = feedFilters.value
  if (!feedSettled.value || wanted.search !== shown.search || wanted.owner !== shown.owner || wanted.sort !== shown.sort)
    restartFeed(wanted).then(fillViewport)
  else fillViewport()
})

onUnmounted(() => {
  observer?.disconnect()
  window.clearTimeout(typing)
})

// The session can answer after the screen mounts, and a reader who turns out to be signed in gets the picker's list.
watch(signedIn, (yes) => {
  if (yes && !feedOwnersSettled.value) loadFeedOwners()
})
</script>

<template>
  <!--
    No PageHeader. The gallery has one because it carries a title and the New
    prototype action; this page has neither, so for a signed-in reader the grid
    starts at the same `pt-6` the gallery body uses and the top bar's rule is
    the only line above it.

    The Guest hero (`FeedHero.vue`), over the grid, so the prototypes stay the
    point of the page: at 1440x900 the first row starts in the top half.
  -->
  <FeedHero v-if="showIntro" />

  <div class="px-3 pb-10 sm:px-5" :class="showIntro ? '' : 'pt-6'">
    <!--
      The toolbar. The tabs lead it for everyone, as the gallery's do (`PrototypesScreen.vue`). Signed in (or arrived
      with an owner picked) and whenever anything is public, the filters sit at its other end: a search by title, then an
      owner picker (avatar, name, and how many they have public), all 28px. On a phone each takes its own line.
    -->
    <div class="mb-4 flex flex-col gap-2 sm:flex-row sm:items-center">
      <TabButtons v-model="sortModel" class="self-start" :options="sortTabs" size="sm" />
      <div v-if="showFilters" class="flex flex-col gap-2 sm:ml-auto sm:flex-row">
        <TextInput v-model="query" class="w-full sm:w-64" aria-label="Search prototypes" placeholder="Search prototypes">
          <template #prefix><span class="lucide-search size-4 text-ink-gray-5" aria-hidden="true" /></template>
        </TextInput>
        <Combobox
          v-model="pickerValue"
          :disabled="feedOwnersFailed"
          class="w-full sm:w-52"
          :class="owner ? '' : '!text-ink-gray-4'"
          :options="ownerOptions"
          placeholder="Search people"
          trigger="button"
        >
          <!-- While nobody is picked the button reads "Created by" in the muted grey of a prompt (`:class` above). -->
          <template #item-prefix="{ item }">
            <Avatar v-if="item.username" :image="item.image" :label="item.label" size="sm" />
          </template>
          <!-- The list grows to its longest name, so a long one is cut here or the list runs off a phone. -->
          <!--
            "Everyone" has no avatar, and its words start where the avatars do. frappe-ui still draws its prefix box,
            empty, and the row's 8px gap after it, so `-ml-2` takes that gap back. Only the list draws this slot; the
            button shows its pick's label on its own.
          -->
          <template #item-label="{ item }">
            <span class="block max-w-60 truncate leading-tighter" :class="item.username ? '' : '-ml-2'" :title="item.listLabel ?? item.label">
              {{ item.listLabel ?? item.label }}
            </span>
          </template>
          <template #item-suffix="{ item }">
            <span v-if="item.count" class="text-xs tabular-nums text-ink-gray-5">{{ item.count }}</span>
          </template>
        </Combobox>
      </div>
    </div>

    <!-- Whose prototypes these are, and how many they have public, while an owner is picked. -->
    <div v-if="picked && !firstLoad" class="mb-4 flex min-w-0 items-center gap-3">
      <Avatar :image="picked.user_image" :label="picked.full_name" size="2xl" />
      <div class="min-w-0">
        <h2 class="truncate text-lg-semibold text-ink-gray-8">{{ picked.full_name }}</h2>
        <p class="mt-0.5 text-p-sm text-ink-gray-5">{{ pickedCount }}</p>
      </div>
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

    <!-- Popular with nothing liked yet: what makes something show up here, and the way back to everything. -->
    <div
      v-else-if="!items.length && !filtered && feedFilters.sort === 'popular'"
      class="flex flex-col items-center justify-center gap-3 py-16 text-center"
    >
      <span class="grid size-12 place-items-center rounded-full bg-surface-gray-2 text-ink-gray-5">
        <span class="lucide-heart size-6" aria-hidden="true" />
      </span>
      <div class="flex flex-col items-center gap-1">
        <p class="text-base-medium text-ink-gray-8">Nothing popular yet</p>
        <p class="max-w-sm text-p-sm text-ink-gray-5">Like a prototype you enjoy and it shows up here.</p>
      </div>
      <Button class="mt-1" label="Show newest" variant="subtle" @click="sortModel = 'newest'" />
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
