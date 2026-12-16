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
 * Two orders over the same Prototypes, the screen's two tabs: Popular, the
 * default, by likes, and Newest. Newest pages by cursor, Popular by offset
 * (`sketch/feed.py`). Popular's order moves as people like things, so a card
 * can come round twice; the key check in `loadMoreFeed` drops the second.
 *
 * Plain `fetch`, not `useCall`: a batch that lands after the filters changed
 * must be dropped, and `generation` is what says so. `watchSession` still sees
 * every request, because it wraps `window.fetch` itself.
 */
import { ref } from 'vue'
import { method } from './store'
import type { PublicFeedPage, PublicOwner, PublicPrototype } from './types'
import type { LikeState } from '../../runtime/shared/likes'
import type { FeedSort } from './feedSort'

export const BATCH = 24

export interface FeedFilters {
  search: string
  owner: string | null
  sort: FeedSort
}

/** The cards loaded so far, in feed order. */
export const feedItems = ref<PublicPrototype[]>([])
/** The filters `feedItems` answers. The screen's inputs can run ahead of them while a batch is out. */
export const feedFilters = ref<FeedFilters>({ search: '', owner: null, sort: 'popular' })
/** True once the first answer landed, either way. It latches, so a re-read never swaps the grid for skeletons. */
export const feedSettled = ref(false)
/** True while a first batch for new filters is out. The old cards stay until it lands. */
export const feedRestarting = ref(false)
/** True while a later batch is out: the grid draws placeholder cards at its end. */
export const feedLoadingMore = ref(false)
/** True when a later batch failed: the cards stay, and the grid ends in "Couldn't load more". */
export const feedFailed = ref(false)
/** True when a first batch failed, on arrival or after a filter change: the page shows the error empty state. */
export const feedLoadFailed = ref(false)

/** Everyone with something public, and their true totals. */
export const feedOwners = ref<PublicOwner[]>([])
export const feedOwnersSettled = ref(false)
/** True when the people list failed to load: the picker stays in its place, disabled, until a load succeeds. */
export const feedOwnersFailed = ref(false)

let next: string | null = null
let generation = 0
/** The first batch in flight, so a second ask for the same filters joins it. */
let restarting: { filters: FeedFilters; done: Promise<void> } | null = null
/** The first batch that failed, for the error empty state's "Try again". */
let failedFilters: FeedFilters = { search: '', owner: null, sort: 'popular' }

export function hasMore(): boolean {
  return Boolean(next) && !feedFailed.value
}

/**
 * The first batch for `filters`, replacing what is shown.
 *
 * A first batch that fails, on arrival or for new filters, empties the list
 * and sets `feedLoadFailed`: the old cards answer other filters, and an empty
 * list must not read as "nothing is public".
 */
export function restartFeed(filters: FeedFilters): Promise<void> {
  // The same filters already on their way: one read answers both callers, so a screen that asks twice while it starts
  // up (the address names an owner, then the list that confirms them lands) does not read the first batch twice.
  if (restarting && sameFilters(restarting.filters, filters)) return restarting.done
  const done = startFeed(filters).finally(() => {
    if (restarting?.done === done) restarting = null
  })
  restarting = { filters, done }
  return done
}

function sameFilters(one: FeedFilters, other: FeedFilters): boolean {
  return one.search === other.search && one.owner === other.owner && one.sort === other.sort
}

async function startFeed(filters: FeedFilters): Promise<void> {
  const mine = ++generation
  feedRestarting.value = true
  feedLoadingMore.value = false
  feedFailed.value = false
  feedLoadFailed.value = false
  try {
    const page = await readPage(filters, '')
    if (mine !== generation) return
    feedItems.value = page.items
    next = page.next
    // The server answers again, so the people list it could not give earlier may come now.
    if (feedOwnersFailed.value) loadFeedOwners()
  } catch {
    if (mine !== generation) return
    feedItems.value = []
    next = null
    feedLoadFailed.value = true
    failedFilters = filters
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
  } finally {
    if (mine === generation) feedLoadingMore.value = false
  }
}

/** The inline row's "Try again": the later batch that failed, once more. */
export function retryMore(): Promise<void> {
  feedFailed.value = false
  return loadMoreFeed()
}

/** The error empty state's "Try again": the first batch again, behind the first-load placeholders. */
export function retryFirst(): Promise<void> {
  feedSettled.value = false
  return restartFeed(failedFilters)
}

export async function loadFeedOwners(): Promise<void> {
  try {
    feedOwners.value = await read<PublicOwner[]>('public_owners', new URLSearchParams())
    feedOwnersFailed.value = false
  } catch {
    // The picker is a filter, not the page. Without it the reader still has the grid and the search.
    feedOwnersFailed.value = true
  } finally {
    feedOwnersSettled.value = true
  }
}

export function key(item: PublicPrototype): string {
  return `${item.username}/${item.slug}`
}

function readPage(filters: FeedFilters, cursor: string): Promise<PublicFeedPage> {
  // `sort` always, because the API's own default is Newest.
  const query = new URLSearchParams({ limit: String(BATCH), sort: filters.sort })
  if (cursor) query.set('cursor', cursor)
  if (filters.search) query.set('search', filters.search)
  if (filters.owner) query.set('owner', filters.owner)
  return read<PublicFeedPage>('public_prototypes', query)
}

/**
 * Like or unlike one Prototype, and the server's word on it after. `useCall` would abort a second heart's request
 * when a first is still out, so this is a plain POST with the CSRF token `call` would send.
 */
export async function sendLike(name: string, like: boolean): Promise<LikeState> {
  const response = await fetch(method(like ? 'like' : 'unlike'), {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', 'X-Frappe-CSRF-Token': csrfToken() },
    body: JSON.stringify({ prototype: name }),
  })
  if (!response.ok) throw new Error(`The server answered ${response.status}.`)
  return (await response.json()).data as LikeState
}

/** The token `sketch/www/sketch.py` puts on `window`, the one frappe-ui's own calls send. */
function csrfToken(): string {
  const token = (window as { csrf_token?: string }).csrf_token
  return token && token !== '{{ csrf_token }}' ? token : ''
}

async function read<T>(name: string, query: URLSearchParams): Promise<T> {
  const response = await fetch(`${method(name)}?${query}`, { credentials: 'same-origin' })
  if (!response.ok) throw new Error(`The server answered ${response.status}.`)
  return (await response.json()).data as T
}
