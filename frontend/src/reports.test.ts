// Run with `yarn test` (Node's own runner; Node 22.6+ strips the types).
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { delta, deltaCaption, duration, funnelRows, longDate, percent, sourceOptions } from './reports.ts'

test('a share of nothing is 0%, and a sliver is <1%', () => {
  assert.equal(percent(3, 0), '0%')
  assert.equal(percent(0, 40), '0%')
  assert.equal(percent(1, 400), '<1%')
  assert.equal(percent(12, 40), '30%')
})

test('a card compares with the period before, except on all time', () => {
  const summary = { visitors: 30, signed_in: 4, first_prototype: 2, came_back: 1 }
  assert.equal(delta('visitors', { summary, previous: { ...summary, visitors: 18 } }), 12)
  assert.equal(delta('visitors', { summary, previous: null }), null)
  assert.equal(deltaCaption(7), 'vs previous 7 days')
  assert.equal(deltaCaption(0), '')
})

test('durations read the way a person says them', () => {
  assert.equal(duration(null), '—')
  assert.equal(duration(0), 'under a minute')
  assert.equal(duration(42), '42 min')
  assert.equal(duration(120), '2 h')
  assert.equal(duration(185), '3 h 5 min')
  assert.equal(duration(3 * 24 * 60), '3 days')
})

test('the funnel shares are of the top step, and no bar runs past the track', () => {
  const rows = funnelRows([
    { step: 'Visited', count: 50 },
    { step: 'Signed in', count: 10 },
    { step: 'Came back', count: 0 },
  ])
  assert.deepEqual(
    rows.map((row) => [row.share, row.width]),
    [['100%', 100], ['20%', 20], ['0%', 0]],
  )
  const flipped = funnelRows([
    { step: 'Visited', count: 2 },
    { step: 'Signed in', count: 8 },
  ])
  assert.ok(flipped.every((row) => row.width <= 100))
  assert.deepEqual(funnelRows([{ step: 'Visited', count: 0 }])[0], { step: 'Visited', count: 0, width: 0, share: '0%' })
})

test('the source picker lists every source, and keeps a picked one the period lost', () => {
  const sources = [{ source: 'linkedin', visitors: 9, clicked: 2, signed_up: 1, prototype: 0 }]
  assert.deepEqual(
    sourceOptions(sources, '').map((option) => option.value),
    ['', 'linkedin'],
  )
  assert.deepEqual(sourceOptions(sources, 'x').at(-1), { label: 'x', value: 'x', count: 0 })
})

test('the visits date reads as a day', () => {
  assert.equal(longDate('2026-12-16'), '16 Dec 2026')
})
