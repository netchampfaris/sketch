// Run with `yarn test` (Node's own runner; Node 22.6+ strips the types).
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { formatLikes, likeLabel, likeToggle, type LikeState } from '../../runtime/shared/likes.ts'

test('the number hides at 0 and shortens past 999', () => {
  assert.deepEqual(
    [0, 1, 999, 1000, 1234, 1299, 9999, 12_345, 999_999, 1_000_000, 1_250_000].map(formatLikes),
    ['', '1', '999', '1k', '1.2k', '1.2k', '9.9k', '12k', '999k', '1M', '1.2M'],
  )
})

test('the screen reader hears the action and the count', () => {
  assert.equal(likeLabel({ liked: false, like_count: 12 }, false), 'Like · 12 likes')
  assert.equal(likeLabel({ liked: true, like_count: 1 }, false), 'Unlike · 1 like')
  assert.equal(likeLabel({ liked: false, like_count: 3 }, true), 'Your prototype · 3 likes')
})

/** A server that answers when told to, so a test decides what lands when. */
function server() {
  const calls: { like: boolean; settle: (ok: boolean, count?: number) => void }[] = []
  const send = (like: boolean) =>
    new Promise<LikeState>((resolve, reject) => {
      calls.push({
        like,
        settle: (ok, count = 0) => (ok ? resolve({ liked: like, like_count: count }) : reject(new Error('down'))),
      })
    })
  return { calls, send }
}

const tick = () => new Promise((resolve) => setImmediate(resolve))

test('a press shows at once and the answer sets the count', async () => {
  const state = { liked: false, like_count: 4 }
  const { calls, send } = server()
  const done = likeToggle(state, send, () => assert.fail('no error'))()

  assert.deepEqual(state, { liked: true, like_count: 5 })
  calls[0].settle(true, 7)
  await done
  assert.deepEqual(state, { liked: true, like_count: 7 })
})

test('a failed press goes back and says so once', async () => {
  const state = { liked: true, like_count: 2 }
  const { calls, send } = server()
  let failed = 0
  const done = likeToggle(state, send, () => failed++)()

  assert.deepEqual(state, { liked: false, like_count: 1 })
  calls[0].settle(false)
  await done
  assert.deepEqual(state, { liked: true, like_count: 2 })
  assert.equal(failed, 1)
})

test('presses during a request wait for it, and the last one wins', async () => {
  const state = { liked: false, like_count: 0 }
  const { calls, send } = server()
  const toggle = likeToggle(state, send, () => assert.fail('no error'))
  const first = toggle()
  await toggle() // off again while the like is out
  await toggle() // and on again

  assert.equal(calls.length, 1)
  assert.deepEqual(state, { liked: true, like_count: 1 })
  calls[0].settle(true, 1)
  await first
  assert.deepEqual(state, { liked: true, like_count: 1 })
  assert.equal(calls.length, 1)
})

test('a press that changes the mind mid-request sends once more', async () => {
  const state = { liked: false, like_count: 3 }
  const { calls, send } = server()
  const toggle = likeToggle(state, send, () => assert.fail('no error'))
  const first = toggle()
  await toggle()

  calls[0].settle(true, 4)
  await tick()
  assert.equal(calls.length, 2)
  assert.equal(calls[1].like, false)
  calls[1].settle(true, 3)
  await first
  assert.deepEqual(state, { liked: false, like_count: 3 })
})

test('a failure after a good answer goes back to that answer', async () => {
  const state = { liked: false, like_count: 3 }
  const { calls, send } = server()
  let failed = 0
  const toggle = likeToggle(state, send, () => failed++)
  const first = toggle()
  await toggle()

  calls[0].settle(true, 4)
  await tick()
  calls[1].settle(false)
  await first
  assert.deepEqual(state, { liked: true, like_count: 4 })
  assert.equal(failed, 1)
})
