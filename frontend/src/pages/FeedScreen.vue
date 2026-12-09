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
 * The cards come from `sketch.api.public_prototypes` and are the whole set:
 * the server sorts on a stat walk over every public tree, so a page size would
 * save nothing and would hide rows the page no longer has a line to admit to.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Avatar, Button, Combobox, Skeleton, TextInput } from 'frappe-ui'
import FeedCard from '../components/FeedCard.vue'
import FeedHero from '../components/FeedHero.vue'
import { publicPrototypes, sessionSettled, signedIn } from '../store'

const items = computed(() => publicPrototypes.data ?? [])

/**
 * True until the first listing lands. It latches, and it is not a computed
 * over `publicPrototypes.loading`: `reload()` sets that flag back to true on
 * every call, so a computed would swap the grid for skeletons on a re-read.
 */
const settled = ref(false)
const firstLoad = computed(() => !settled.value)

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

/** Owners of what is public, most prototypes first, with how many each has. */
const owners = computed(() => {
  const byName = new Map<string, { username: string; full_name: string; user_image: string; count: number }>()
  for (const item of items.value) {
    const known = byName.get(item.username)
    if (known) known.count += 1
    else byName.set(item.username, { ...item, count: 1 })
  }
  return [...byName.values()].sort((a, b) => b.count - a.count || a.full_name.localeCompare(b.full_name))
})

/** The owner the address names, when they have anything public. Anyone else in `?owner=` is ignored. */
const picked = computed(() => {
  const username = route.query.owner
  return typeof username === 'string' ? (owners.value.find((one) => one.username === username) ?? null) : null
})

const owner = computed(() => picked.value?.username ?? null)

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
 * The toolbar shows whenever there is anything public, to a signed-in reader, and to a Guest who came with an owner
 * in the address. That Guest keeps it after clearing the pick, so it does not vanish under the pointer. Any other
 * signed-out visitor gets the hero and the grid only.
 */
const showFilters = computed(() => items.value.length > 0 && (signedIn.value || cameWithOwner.value))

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
  ...owners.value.map((one) => ({
    label: one.full_name,
    value: one.username,
    username: one.username,
    image: one.user_image,
    count: one.count,
  })),
])

const needle = computed(() => (showFilters.value ? query.value.trim().toLowerCase() : ''))
const visible = computed(() =>
  items.value.filter(
    (item) =>
      (!owner.value || item.username === owner.value) && (!needle.value || item.title.toLowerCase().includes(needle.value)),
  ),
)

const nothingMatches = computed(() => {
  const name = picked.value?.full_name
  if (needle.value && name) return `No prototypes by ${name} match "${query.value.trim()}"`
  if (needle.value) return `No prototypes match "${query.value.trim()}"`
  return `No prototypes by ${name}`
})

function clearFilters(): void {
  query.value = ''
  setOwner(null)
}

watch(
  () => publicPrototypes.isFinished,
  (done) => {
    if (done) settled.value = true
  },
  { immediate: true },
)

onMounted(() => {
  if (!publicPrototypes.isFinished) publicPrototypes.reload()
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
      The toolbar, signed in (or arrived with an owner picked) and whenever anything is public, on the left: a search by title,
      then an owner picker (avatar, name, and how many they have public), both 28px. On a phone each takes its own line.
    -->
    <div v-if="showFilters" class="mb-4 flex flex-col gap-2 sm:flex-row">
      <TextInput v-model="query" class="w-full sm:w-64" aria-label="Search prototypes" placeholder="Search prototypes">
        <template #prefix><span class="lucide-search size-4 text-ink-gray-5" aria-hidden="true" /></template>
      </TextInput>
      <Combobox
        v-model="pickerValue"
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

    <!-- Whose prototypes these are, and how many they have public, while an owner is picked. -->
    <div v-if="picked && !firstLoad" class="mb-4 flex min-w-0 items-center gap-3">
      <Avatar :image="picked.user_image" :label="picked.full_name" size="2xl" />
      <div class="min-w-0">
        <h2 class="truncate text-lg-semibold text-ink-gray-8">{{ picked.full_name }}</h2>
        <p class="mt-0.5 text-p-sm text-ink-gray-5">{{ pickedCount }}</p>
      </div>
    </div>

    <!--
      The placeholder repeats the loaded card's own height and margin classes
      and replaces only the text, so the grid does not resize when the rows
      arrive. The blocks match FeedCard.vue one for one: the picture, then the
      `h-7` and `h-5` rows. Change a row here only with the matching row there.
    -->
    <div v-if="firstLoad" class="grid gap-6 md:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4">
      <div v-for="n in 4" :key="n">
        <Skeleton class="aspect-[16/10] w-full rounded-6" />
        <div class="mt-3 flex h-7 items-center"><Skeleton class="h-4 w-40" /></div>
        <div class="flex h-5 items-center"><Skeleton class="h-3.5 w-56" /></div>
      </div>
    </div>

    <div
      v-else-if="!items.length"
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
      v-else-if="!visible.length"
      class="flex flex-col items-center justify-center gap-3 py-16 text-center"
    >
      <p class="text-base-medium text-ink-gray-8">{{ nothingMatches }}</p>
      <Button label="Clear search" variant="ghost" @click="clearFilters" />
    </div>

    <!--
      The same grid as the gallery: one column on a phone, two from md, three
      from lg, four from 2xl, in the shell's 1240px column.
    -->
    <div v-else class="grid gap-6 md:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-4">
      <FeedCard
        v-for="item in visible"
        :key="`${item.username}/${item.slug}`"
        :prototype="item"
      />
    </div>
  </div>
</template>
