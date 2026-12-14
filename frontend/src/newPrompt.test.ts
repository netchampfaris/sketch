// Run with `yarn test` (Node's own runner; Node 22.6+ strips the types).
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { answerLines, isAnswered, newBrief, promptParts, promptText, screensLine } from './newPrompt.ts'

const DESIGN = [
  'How to design it:',
  '- Make it look like a finished product, not a demo.',
  '- Realistic content, no lorem ipsum.',
  '- Build each state above so I can switch to it.',
  '- Clear visual hierarchy at every level: page, section, card, row.',
  '- One main action per screen.',
  '- Progressive disclosure: advanced options behind a click.',
  '- frappe-ui components and tokens only.',
  '- Name each option after its idea.',
  '- Check every screen at desktop and phone width, and fix what looks off.',
  '',
  "Use Sketch's MCP tools. Call get_skill first. Commit when done.",
].join('\n')

test('a full run gives every answered line, the design block and the sign-off', () => {
  const brief = Object.assign(newBrief(), {
    idea: 'A leave tracker for a small team',
    who: 'HR managers at a 40-person company',
    job: 'Approve leave without opening each one',
    kinds: ['calendar', 'list', 'other'],
    kindNote: 'A team calendar that shows two weeks at a time.',
  })
  brief.states.push('Error')
  assert.equal(
    promptText(promptParts(brief)),
    [
      'Build: A leave tracker for a small team',
      'For: HR managers at a 40-person company',
      'Job: Approve leave without opening each one',
      'Screens: a list, a calendar, a team calendar that shows two weeks at a time',
      'States: First use, Many items, Long text, Error',
      'Options: Show 2–3 options of the main screen with Variants, so I can compare them.',
      '',
      DESIGN,
    ].join('\n'),
  )
})

test('a skipped answer leaves its line out', () => {
  const brief = Object.assign(newBrief(), { idea: '  A wiki  ' })
  const { lines } = promptParts(brief)
  assert.deepEqual(lines.map((one) => one.label), ['Build', 'States', 'Options'])
  assert.equal(lines[0].value, 'A wiki')
})

test('no states drops the line that builds them', () => {
  const brief = Object.assign(newBrief(), { idea: 'A wiki', states: [] })
  const text = promptText(promptParts(brief))
  assert.ok(!text.includes('States:'))
  assert.ok(!text.includes('Build each state above'))
})

test('"Something else" with nothing typed adds no empty screen', () => {
  assert.equal(screensLine(Object.assign(newBrief(), { kinds: ['list', 'other'] })), 'a list')
})

test('the ready screen marks skipped steps with an empty value', () => {
  const lines = answerLines(Object.assign(newBrief(), { idea: 'A wiki' }))
  assert.deepEqual(lines.map((one) => one.value), ['A wiki', '', '', 'First use, Many items, Long text'])
})

test('Next needs an idea, a role or job, and a screen; the last step always goes on', () => {
  const brief = newBrief()
  assert.equal(isAnswered('what', brief), false)
  assert.equal(isAnswered('who', Object.assign(newBrief(), { job: 'Approve' })), true)
  assert.equal(isAnswered('screens', brief), false)
  assert.equal(isAnswered('handle', brief), true)
})
