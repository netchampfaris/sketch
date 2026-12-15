// Run with `yarn test` (Node's own runner; Node 22.6+ strips the types).
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { existsSync } from 'node:fs'
import { changes } from './changelog.ts'

const FOLDER = new URL('../../sketch/public/changelog/', import.meta.url)
const fileOf = (url: string) => new URL(url.replace('/assets/sketch/changelog/', '').split('?')[0], FOLDER)

test('every entry has its own id', () => {
  const ids = changes.map((change) => change.id)
  assert.equal(new Set(ids).size, ids.length)
})

test('entries run newest first', () => {
  for (let i = 1; i < changes.length; i++) {
    assert.ok(changes[i - 1].date >= changes[i].date, `${changes[i].id} is newer than ${changes[i - 1].id}`)
  }
})

test('every clip, poster and phone cut exists', () => {
  for (const change of changes) {
    const files = [change.video, change.poster, change.phone?.video, change.phone?.poster].filter(Boolean) as string[]
    for (const file of files) assert.ok(existsSync(fileOf(file)), `${change.id}: ${file} is missing`)
  }
})

test('every feature has a clip, but the one that is only text', () => {
  const textOnly = changes.filter((change) => change.kind === 'feature' && !change.video).map((change) => change.id)
  assert.deepEqual(textOnly, ['profile-pages'])
})
