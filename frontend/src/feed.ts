/**
 * The /feed listing, read in batches (`sketch.api.public_prototypes`).
 *
 * The first batch is 24 cards. The screen asks for the next one as the reader
 * nears the end of the list, with the cursor the last batch handed back, so a
 * Prototype published mid-scroll never repeats or skips a card. A search or
 * an owner starts again from the first batch, on the server, over every
 * public Prototype.
 *
 * Module state, not screen state, so leaving /feed and coming back keeps what
 * was loaded, the way the single listing did before.
 *
 * Plain `fetch`, not `useCall`: a batch that lands after the filters changed
 * must be dropped, and `generation` is what says so. `watchSession` still sees
 * every request, because it wraps `window.fetch` itself.
 */
import { ref } from 'vue'
import { method } from './store'
import type { PublicFeedPage, PublicOwner, PublicPrototype } from './types'

export const BATCH = 24

export interface FeedFilters {
  search: string
  owner: string | null
}

/** The cards loaded so far, in feed order. */
export const feedItems = ref<PublicPrototype[]>([])
/** The filters `feedItems` answers. The screen's inputs can run ahead of them while a batch is out. */
export const feedFilters = ref<FeedFilters>({ search: '', owner: null })
/** True once the first answer landed, either way. It latches, so a re-read never swaps the grid for skeletons. */
export const feedSettled = ref(false)
/** True while a first batch for new filters is out. The old cards stay until it lands. */
export const feedRestarting = ref(false)
/** True while a later batch is out: the grid draws placeholder cards at its end. */
export const feedLoadingMore = ref(false)
/** True when the last request failed after the first load: the grid ends in "Couldn't load more". */
export const feedFailed = ref(false)

/** Everyone with something public, and their true totals. */
export const feedOwners = ref<PublicOwner[]>([])
export const feedOwnersSettled = ref(false)

let next: string | null = null
let generation = 0
/** The request "Try again" repeats: the first batch for new filters, or the next batch. */
let retry: () => Promise<void> = () => loadMoreFeed()

export function hasMore(): boolean {
  return Boolean(next) && !feedFailed.value
}

/**
 * The first batch for `filters`, replacing what is shown.
 *
 * The first load of the screen fails the way the single listing did: the
 * list stays empty. A restart that fails keeps the old cards out of sight
 * and ends the grid in the retry row instead, because those cards answer
 * other filters.
 */
export async function restartFeed(filters: FeedFilters): Promise<void> {
  const mine = ++generation
  const first = !feedSettled.value
  feedRestarting.value = true
  feedLoadingMore.value = false
  feedFailed.value = false
  try {
    const page = await readPage(filters, '')
    if (mine !== generation) return
    feedItems.value = page.items
    next = page.next
  } catch {
    if (mine !== generation) return
    feedItems.value = []
    next = null
    feedFailed.value = !first
    retry = () => restartFeed(filters)
  } finally {
    if (mine === generation) {
      feedFilters.value = filters
      feedRestarting.value = false
      feedSettled.value = true
    }
  }
}

/** The batch after the last card. A no-op at the end of the list, while one is out, or after a failure. */
export async function loadMoreFeed(): Promise<void> {
  if (!hasMore() || feedLoadingMore.value || feedRestarting.value) return
  const mine = generation
  const filters = feedFilters.value
  feedLoadingMore.value = true
  try {
    const page = await readPage(filters, next!)
    if (mine !== generation) return
    // The cursor already keeps batches apart. The key check is for a card a
    // second tab's write moved, so the grid never holds two of one.
    const seen = new Set(feedItems.value.map(key))
    feedItems.value = [...feedItems.value, ...page.items.filter((item) => !seen.has(key(item)))]
    next = page.next
  } catch {
    if (mine !== generation) return
    feedFailed.value = true
    retry = loadMoreFeed
  } finally {
    if (mine === generation) feedLoadingMore.value = false
  }
}

/** "Try again": the request that failed, once more. */
export function retryFeed(): Promise<void> {
  feedFailed.value = false
  return retry()
}

export async function loadFeedOwners(): Promise<void> {
  try {
    feedOwners.value = await read<PublicOwner[]>('public_owners', new URLSearchParams())
  } catch {
    // The picker is a filter, not the page. Without it the reader still has the grid and the search.
  } finally {
    feedOwnersSettled.value = true
  }
}

export function key(item: PublicPrototype): string {
  return `${item.username}/${item.slug}`
}

function readPage(filters: FeedFilters, cursor: string): Promise<PublicFeedPage> {
  const query = new URLSearchParams({ limit: String(BATCH) })
  if (cursor) query.set('cursor', cursor)
  if (filters.search) query.set('search', filters.search)
  if (filters.owner) query.set('owner', filters.owner)
  return read<PublicFeedPage>('public_prototypes', query)
}

async function read<T>(name: string, query: URLSearchParams): Promise<T> {
  const response = await fetch(`${method(name)}?${query}`, { credentials: 'same-origin' })
  if (!response.ok) throw new Error(`The server answered ${response.status}.`)
  return (await response.json()).data as T
}
