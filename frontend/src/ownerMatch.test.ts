// Run with `yarn test` (Node's own runner; Node 22.6+ strips the types).
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { pickerValueOf, usernameOf } from './ownerMatch.ts'

/** The Combobox's own match (frappe-ui `matchesByLabelOrValue`): a case-blind substring of the label or the value. */
function matches(option: { label: string; value: string }, typed: string): boolean {
  const query = typed.toLowerCase()
  return option.label.toLowerCase().includes(query) || option.value.toLowerCase().includes(query)
}

const ana = { label: 'Ana Lima', value: pickerValueOf({ username: 'ana', github: 'Alima-Dev' }) }
const other = { label: 'Ana Lima', value: pickerValueOf({ username: 'ana-2', github: null }) }

test('a person is found by their GitHub login, with or without the @', () => {
  assert.equal(matches(ana, 'alima'), true)
  assert.equal(matches(ana, '@alima-d'), true)
  assert.equal(matches(other, 'alima'), false)
})

test('the name and the username still find them', () => {
  assert.equal(matches(ana, 'lim'), true)
  assert.equal(matches(other, 'ana-2'), true)
})

test('the value reads back as the username, with or without a login', () => {
  assert.equal(ana.value, 'ana @Alima-Dev')
  assert.equal(usernameOf(ana.value), 'ana')
  assert.equal(usernameOf(other.value), 'ana-2')
})
