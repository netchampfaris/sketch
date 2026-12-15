// The heart on a feed card and in the Viewer: its words, its number, and the optimistic toggle both share
// (sketch/likes.py is the server's half). Pure, so `frontend/src/likes.test.ts` reads every case without a browser.

export type LikeState = { liked: boolean; like_count: number }

export const LIKE_FAILED = "Couldn't save your like. Try again."

/** The number beside the heart: nothing at 0, 999 as is, 1,234 as 1.2k, 12,345 as 12k, 1,250,000 as 1.2M. Rounds down, never up. */
export function formatLikes(count: number): string {
  if (!(count > 0)) return ''
  if (count < 1000) return String(Math.floor(count))
  const [unit, size] = count < 1_000_000 ? ['k', 1000] : ['M', 1_000_000]
  const value = count / size
  // One decimal under 10 (1.2k), none above (12k); a trailing .0 goes (1k, not 1.0k).
  const shown = value < 10 ? Math.floor(value * 10) / 10 : Math.floor(value)
  return `${String(shown).replace(/\.0$/, '')}${unit}`
}

/** What a screen reader hears: "Like · 12 likes", "Unlike · 1 like", or the owner's "Your prototype · 3 likes". */
export function likeLabel(state: LikeState, own: boolean): string {
  const count = `${state.like_count} ${state.like_count === 1 ? 'like' : 'likes'}`
  if (own) return `Your prototype · ${count}`
  return `${state.liked ? 'Unlike' : 'Like'} · ${count}`
}

/**
 * A toggle for one heart. Each press flips `state` at once and the server is told after.
 *
 * Presses that land while a request is out only flip the heart; when the answer comes the toggle sends again if the
 * heart no longer matches it, so the last press wins and the server never sees two requests for one heart at once.
 * The server's answer is the truth for the count. A request that fails puts the heart back as the server last had it
 * and calls `failed` once.
 */
export function likeToggle(
  state: LikeState,
  send: (like: boolean) => Promise<LikeState>,
  failed: () => void,
): () => Promise<void> {
  let busy = false
  return async () => {
    const confirmed = { liked: state.liked, like_count: state.like_count }
    flip(state)
    if (busy) return
    busy = true
    let last = confirmed
    try {
      for (;;) {
        const want = state.liked
        last = await send(want)
        if (state.liked === want) break
      }
      Object.assign(state, last)
    } catch {
      Object.assign(state, last)
      failed()
    } finally {
      busy = false
    }
  }
}

function flip(state: LikeState): void {
  state.liked = !state.liked
  state.like_count = Math.max(0, state.like_count + (state.liked ? 1 : -1))
}
