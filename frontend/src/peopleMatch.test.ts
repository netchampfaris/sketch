// Run with `yarn test` (Node's own runner; Node 22.6+ strips the types).
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { matchesQuery } from './peopleMatch.ts'

const fabian = { username: 'fabian-o', full_name: 'Fabian Ortiz' }
const kofi = { username: 'kofi', full_name: 'Kofi Fasola' }

test('a username that starts with the query fits', () => {
  assert.equal(matchesQuery(fabian, 'fab'), true)
  assert.equal(matchesQuery(fabian, ' @FABIAN '), true)
})

test('a word of the name that starts with the query fits', () => {
  assert.equal(matchesQuery(kofi, 'fas'), true)
  assert.equal(matchesQuery(kofi, 'kofi fa'), true)
})

test('a row from the last search that the longer text no longer names drops out', () => {
  // "fa" answered with both; "fabi" is typed before the next answer arrives.
  assert.equal(matchesQuery(kofi, 'fa'), true)
  assert.equal(matchesQuery(kofi, 'fabi'), false)
  assert.equal(matchesQuery(fabian, 'fabi'), true)
})

test('the middle of a word or username does not fit', () => {
  assert.equal(matchesQuery(fabian, 'bian'), false)
  assert.equal(matchesQuery(kofi, 'sola'), false)
  assert.equal(matchesQuery(kofi, ''), false)
})

test('accents and case are ignored, as the server ignores them', () => {
  assert.equal(matchesQuery({ username: 'fortiz', full_name: 'Fábio Ortiz' }, 'fa'), true)
  assert.equal(matchesQuery({ username: 'jsilva', full_name: 'José Silva' }, 'JOSE'), true)
})
