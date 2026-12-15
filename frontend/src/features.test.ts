// Run with `yarn test` (Node's own runner; Node 22.6+ strips the types).
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { existsSync, readFileSync } from 'node:fs'
import { features } from './features.ts'

const FOLDER = new URL('../../sketch/public/images/features/', import.meta.url)
const README = readFileSync(new URL('../../README.md', import.meta.url), 'utf8')

/** A WebP file's pixel size, from its first chunk: lossy (VP8), lossless (VP8L) or extended (VP8X). */
function webpSize(file: URL): { width: number; height: number } {
  const b = readFileSync(file)
  assert.equal(b.toString('ascii', 0, 4), 'RIFF')
  assert.equal(b.toString('ascii', 8, 12), 'WEBP')
  const chunk = b.toString('ascii', 12, 16)
  if (chunk === 'VP8X') return { width: 1 + b.readUIntLE(24, 3), height: 1 + b.readUIntLE(27, 3) }
  if (chunk === 'VP8L') {
    const bits = b.readUInt32LE(21)
    return { width: 1 + (bits & 0x3fff), height: 1 + ((bits >> 14) & 0x3fff) }
  }
  if (chunk === 'VP8 ') return { width: b.readUInt16LE(26) & 0x3fff, height: b.readUInt16LE(28) & 0x3fff }
  throw new Error(`${file.pathname}: unknown WebP chunk ${chunk}`)
}

test('every feature has its own id', () => {
  const ids = features.map((feature) => feature.id)
  assert.equal(new Set(ids).size, ids.length)
})

test('every picture exists in both themes, at the size the page reserves for it', () => {
  for (const feature of features) {
    for (const shot of feature.shots) {
      for (const theme of ['light', 'dark']) {
        const file = new URL(`${shot.name}-${theme}.webp`, FOLDER)
        assert.ok(existsSync(file), `${feature.id}: ${shot.name}-${theme}.webp is missing`)
        const size = webpSize(file)
        // Both themes share one box, so the dark file has to have the light file's ratio too.
        assert.ok(
          Math.abs(size.width / size.height - shot.width / shot.height) < 0.01,
          `${shot.name}-${theme}.webp is ${size.width}x${size.height}, features.ts says ${shot.width}x${shot.height}`,
        )
      }
    }
  }
})

test('the README lists the same features, in the same order and words, with the same pictures', () => {
  let from = 0
  for (const feature of features) {
    const block = `**${feature.title}**<br>\n${feature.line}\n`
    const at = README.indexOf(block, from)
    assert.ok(at >= 0, `README is missing, or has out of order: ${feature.title}`)
    from = at + block.length
    for (const shot of feature.shots) {
      for (const theme of ['light', 'dark']) {
        assert.ok(
          README.includes(`sketch/public/images/features/${shot.name}-${theme}.webp`),
          `README does not show ${shot.name}-${theme}.webp`,
        )
      }
    }
  }
})
