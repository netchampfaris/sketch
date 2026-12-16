/**
 * The feed's tab and its place in the address. Popular is the bare `/feed`; Newest is `?sort=newest`.
 * An old link's `?sort=popular`, and any other value, opens Popular.
 */
export type FeedSort = 'popular' | 'newest'

/** The tab an address's `sort` names. */
export function sortFromQuery(value: unknown): FeedSort {
  return value === 'newest' ? 'newest' : 'popular'
}

/** The address query for `sort`, every other parameter kept. Popular drops `sort`. */
export function withSort<Query extends Record<string, unknown>>(query: Query, sort: FeedSort): Query {
  const { sort: _drop, ...rest } = query
  return (sort === 'newest' ? { ...rest, sort } : rest) as Query
}
