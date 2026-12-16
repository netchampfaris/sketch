// Run with `yarn test` (Node's own runner; Node 22.6+ strips the types).
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { change, delta, deltaCaption, duration, longDate, percent, sourceLabel, sourceOptions } from './reports.ts'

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

test('a change is signed, so it never reads as a total', () => {
  assert.deepEqual(change(75), { text: '+75', tone: 'up' })
  assert.deepEqual(change(-12), { text: '\u221212', tone: 'down' })
  assert.deepEqual(change(0), { text: 'No change', tone: 'flat' })
  assert.equal(change(null), null)
})

test('the source picker lists every source, and keeps a picked one the period lost', () => {
  const sources = [{ source: 'linkedin', visitors: 9, clicked: 2, signed_up: 1, prototype: 0 }]
  assert.deepEqual(
    sourceOptions(sources, '').map((option) => option.value),
    ['', 'linkedin'],
  )
  assert.deepEqual(sourceOptions(sources, 'x').at(-1), { label: 'X', value: 'x', count: 0 })
})

test('the visits date reads as a day', () => {
  assert.equal(longDate('2026-12-16'), '16 Dec 2026')
})

test('a source reads as its name, with Direct and Not known for the two that name no place', () => {
  assert.equal(sourceLabel('direct'), 'Direct')
  assert.equal(sourceLabel('unknown'), 'Not known')
  assert.equal(sourceLabel('linkedin'), 'LinkedIn')
  assert.equal(sourceLabel('github'), 'GitHub')
  assert.equal(sourceLabel('x'), 'X')
  assert.equal(sourceLabel('newsletter'), 'Newsletter')
  assert.equal(sourceLabel('product-hunt'), 'Product Hunt')
  assert.equal(sourceLabel('hn'), 'Hacker News')
  assert.equal(sourceLabel('Other'), 'Other')
  assert.equal(sourceLabel('blog.example.org'), 'blog.example.org')
  assert.deepEqual(
    sourceOptions([{ source: 'unknown', visitors: 3, clicked: 0, signed_up: 0, prototype: 0 }], 'linkedin').map(
      (option) => option.label,
    ),
    ['All sources', 'Not known', 'LinkedIn'],
  )
})
