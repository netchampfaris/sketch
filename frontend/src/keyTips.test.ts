// Run with `yarn test` (Node's own runner; Node 22.6+ strips the types).
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { STORE_KEY, TIP_AT, createKeyTips } from '../../runtime/shell/keyTips.ts'

/** A browser's storage in memory. */
const memory = () => {
  const data = new Map<string, string>()
  return { getItem: (k: string) => data.get(k) ?? null, setItem: (k: string, v: string) => void data.set(k, v) }
}

test('the 3rd mouse click on a tab earns its tip, once', () => {
  const tips = createKeyTips(memory())
  assert.deepEqual([1, 2, 3, 4, 5].map(() => tips.clickedTab('note')), [false, false, true, false, false])
  assert.equal(TIP_AT, 3)
})

test('each tool counts its own clicks', () => {
  const tips = createKeyTips(memory())
  for (const m of ['note', 'comment', 'note', 'comment'] as const) tips.clickedTab(m)
  assert.equal(tips.clickedTab('note'), true)
  assert.equal(tips.clickedTab('comment'), true)
  assert.equal(tips.clickedTab('tweak'), false)
})

test('a tool used by key never gets a tip, even with clicks already counted', () => {
  const tips = createKeyTips(memory())
  tips.clickedTab('tweak')
  tips.clickedTab('tweak')
  tips.usedKey('tweak')
  assert.equal(tips.clickedTab('tweak'), false)
  assert.equal(tips.clickedTab('tweak'), false)
})

test('what was counted survives a reload, and the tip stays once', () => {
  const store = memory()
  createKeyTips(store).clickedTab('comment')
  createKeyTips(store).clickedTab('comment')
  assert.equal(createKeyTips(store).clickedTab('comment'), true)
  assert.equal(createKeyTips(store).clickedTab('comment'), false)
})

test('the toolbar counts as opened from the first time, per browser', () => {
  const store = memory()
  assert.equal(createKeyTips(store).opened(), false)
  createKeyTips(store).markOpened()
  assert.equal(createKeyTips(store).opened(), true)
})

test('storage that holds junk, or refuses, breaks nothing', () => {
  const store = memory()
  store.setItem(STORE_KEY, '{"opened":"yes","clicks":{"note":"x","tweak":-2},"keyed":["note","nope"],"tipped":5}')
  const tips = createKeyTips(store)
  assert.equal(tips.opened(), false)
  assert.equal(tips.clickedTab('note'), false)
  const broken = createKeyTips({ getItem: () => { throw new Error('denied') }, setItem: () => { throw new Error('denied') } })
  assert.equal(broken.opened(), false)
  assert.equal(broken.clickedTab('note'), false)
  const none = createKeyTips(null)
  none.markOpened()
  assert.equal(none.opened(), false)
})
