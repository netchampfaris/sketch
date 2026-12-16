// Run with `yarn test` (Node's own runner; Node 22.6+ strips the types).
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { sortFromQuery, withSort } from './feedSort.ts'

test('the bare address is Popular, and only `newest` is Newest', () => {
  assert.equal(sortFromQuery(undefined), 'popular')
  assert.equal(sortFromQuery('popular'), 'popular')
  assert.equal(sortFromQuery('newest'), 'newest')
  assert.equal(sortFromQuery('hottest'), 'popular')
  assert.equal(sortFromQuery(''), 'popular')
  assert.equal(sortFromQuery(['newest']), 'popular')
})

test('picking a tab writes only `sort` and keeps the other parameters', () => {
  assert.deepEqual(withSort({ owner: 'kofi' }, 'newest'), { owner: 'kofi', sort: 'newest' })
  assert.deepEqual(withSort({ owner: 'kofi', sort: 'newest' }, 'popular'), { owner: 'kofi' })
  assert.deepEqual(withSort({ sort: 'popular' }, 'popular'), {})
  assert.deepEqual(withSort({}, 'popular'), {})
})
