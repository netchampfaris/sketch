// Run with `yarn test` (Node's own runner; Node 22.6+ strips the types).
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { confirms, deleteAccountLines } from './deleteAccount.ts'

const NOTHING = {
  username: 'mia',
  prototypes: 0,
  shared_prototypes: 0,
  shared_people: 0,
  comments_elsewhere: 0,
  variants_elsewhere: 0,
  adopted_variants_elsewhere: 0,
}

test('an empty account says account and token only', () => {
  assert.deepEqual(deleteAccountLines(NOTHING), [
    'This deletes your account and token.',
    "This can't be undone.",
  ])
})

test('every count fills its sentence', () => {
  const preview = { ...NOTHING, prototypes: 12, shared_prototypes: 3, shared_people: 5, comments_elsewhere: 4 }
  assert.deepEqual(deleteAccountLines(preview), [
    'This deletes your 12 prototypes, including 3 shared with 5 people, and your token.',
    "Your comments and adopted variants on other people's prototypes stay, shown as Deleted user.",
    "This can't be undone.",
  ])
})

test('one of each reads singular', () => {
  const preview = { ...NOTHING, prototypes: 1, shared_prototypes: 1, shared_people: 1 }
  assert.equal(deleteAccountLines(preview)[0], 'This deletes your 1 prototype, including 1 shared with 1 person, and your token.')
})

test('nothing shared leaves the shared part out', () => {
  assert.equal(deleteAccountLines({ ...NOTHING, prototypes: 2 })[0], 'This deletes your 2 prototypes, and your token.')
})

test('an adopted variant alone keeps the stays sentence; a hidden one does not', () => {
  assert.equal(deleteAccountLines({ ...NOTHING, adopted_variants_elsewhere: 1, variants_elsewhere: 1 }).length, 3)
  assert.equal(deleteAccountLines({ ...NOTHING, variants_elsewhere: 2 }).length, 2)
})

test('big counts read with a separator', () => {
  const preview = { ...NOTHING, prototypes: 1240, shared_prototypes: 230, shared_people: 1003 }
  assert.equal(
    deleteAccountLines(preview)[0],
    'This deletes your 1,240 prototypes, including 230 shared with 1,003 people, and your token.',
  )
})

test('only the exact username, with or without @, confirms', () => {
  assert.equal(confirms('mia', 'mia'), true)
  assert.equal(confirms('@mia', 'mia'), true)
  for (const typed of ['', 'Mia', ' mia', 'mia ', 'mi', '@@mia', 'miaa']) assert.equal(confirms(typed, 'mia'), false, typed)
  assert.equal(confirms('', ''), false)
})
