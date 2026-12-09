/**
 * The New prototype dialog's brief, and the prompt it copies.
 *
 * Nothing here is shown in the dialog as prompt text: the person answers four
 * questions and copies the result into their own agent, which creates the
 * Prototype over MCP.
 */

export const SIGN_OFF = "Use Sketch's MCP tools. Call get_skill first. Commit when done."

export const STATES = [
  { value: 'First use', meaning: 'Nothing added yet', on: true },
  { value: 'Many items', meaning: 'Hundreds of rows, not five', on: true },
  { value: 'Long text', meaning: 'Names and notes that wrap', on: true },
  { value: 'Loading', meaning: 'While data is arriving', on: false },
  { value: 'Error', meaning: 'When something fails', on: false },
  { value: 'No results', meaning: 'A search finds nothing', on: false },
  { value: 'Limited permissions', meaning: 'Someone who can only view', on: false },
]

export interface Brief {
  idea: string
  who: string
  job: string
  /** Kinds of screen picked in the Screens step (ids from SCREEN_KINDS), and what "something else" means. */
  kinds: string[]
  kindNote: string
  states: string[]
  /** Asks the agent for 2–3 options of the main screen. The dialog always asks. */
  options: boolean
}

export function newBrief(): Brief {
  return {
    idea: '',
    who: '',
    job: '',
    kinds: [],
    kindNote: '',
    states: STATES.filter((one) => one.on).map((one) => one.value),
    options: true,
  }
}

/** All twelve kinds the Screens step offers. "Something else" stays last. Ids match the drawings in ScreenDrawing. */
export const SCREEN_KINDS = [
  { id: 'list', name: 'List', phrase: 'a list' },
  { id: 'detail', name: 'Detail page', phrase: 'a detail page' },
  { id: 'dashboard', name: 'Dashboard', phrase: 'a dashboard' },
  { id: 'form', name: 'Form or wizard', phrase: 'a form or wizard' },
  { id: 'settings', name: 'Settings', phrase: 'a settings page' },
  { id: 'table', name: 'Table', phrase: 'a table' },
  { id: 'board', name: 'Kanban board', phrase: 'a kanban board' },
  { id: 'calendar', name: 'Calendar', phrase: 'a calendar' },
  { id: 'chat', name: 'Chat or inbox', phrase: 'a chat or inbox' },
  { id: 'signin', name: 'Onboarding', phrase: 'a sign-in or onboarding flow' },
  { id: 'landing', name: 'Landing page', phrase: 'a landing page' },
  { id: 'other', name: 'Something else', phrase: '' },
]

/** "a list, a detail page". "Something else" is whatever the person typed for it. */
export function screensLine(b: Brief): string {
  const typed = b.kindNote.trim().replace(/\.$/, '').replace(/^[A-Z](?![A-Z])/, (first) => first.toLowerCase())
  return SCREEN_KINDS.filter((one) => b.kinds.includes(one.id))
    .map((one) => one.phrase || typed)
    .filter(Boolean)
    .join(', ')
}

export interface Line {
  label: string
  value: string
}

export interface PromptParts {
  lines: Line[]
  design: string[]
}

/** The labelled lines of the prompt, then the fixed design block. An empty answer leaves its line out. */
export function promptParts(b: Brief): PromptParts {
  const lines: Line[] = []
  const add = (label: string, value: string) => {
    if (value.trim()) lines.push({ label, value: value.trim() })
  }
  const listed = STATES.filter((one) => b.states.includes(one.value)).map((one) => one.value)
  add('Build', b.idea)
  add('For', b.who)
  add('Job', b.job)
  add('Screens', screensLine(b))
  add('States', listed.join(', '))
  if (b.options) add('Options', 'Show 2–3 options of the main screen with Variants, so I can compare them.')
  return { lines, design: designRules(listed.length > 0, b.options) }
}

function designRules(hasStates: boolean, options: boolean): string[] {
  return [
    'Make it look like a finished product, not a demo.',
    'Realistic content, no lorem ipsum.',
    ...(hasStates ? ['Build each state above so I can switch to it.'] : []),
    'Clear visual hierarchy at every level: page, section, card, row.',
    'One main action per screen.',
    'Progressive disclosure: advanced options behind a click.',
    'frappe-ui components and tokens only.',
    ...(options ? ['Name each option after its idea.'] : []),
    'Check every screen at desktop and phone width, and fix what looks off.',
  ]
}

export function promptText(parts: PromptParts): string {
  const head = parts.lines.map((one) => `${one.label}: ${one.value}`).join('\n')
  const design = parts.design.map((one) => `- ${one}`).join('\n')
  return `${head}\n\nHow to design it:\n${design}\n\n${SIGN_OFF}`
}

/** Copy is allowed once the idea is written. It is the one thing every prompt needs. */
export function hasContent(b: Brief): boolean {
  return Boolean(b.idea.trim())
}

/** One screen of questions each. */
export type Step = 'what' | 'who' | 'screens' | 'handle'

/** Each answer as one line, for the ready screen. An empty value means the step was skipped. */
export function answerLines(b: Brief): { step: Step; label: string; value: string }[] {
  return [
    { step: 'what', label: 'What', value: b.idea.trim() },
    { step: 'who', label: 'Who', value: [b.who.trim(), b.job.trim()].filter(Boolean).join(' · ') },
    { step: 'screens', label: 'Screens', value: screensLine(b).replace(/^./, (first) => first.toUpperCase()) },
    { step: 'handle', label: 'Handles', value: b.states.join(', ') },
  ]
}

/** Whether Next has something to keep. The last step starts with sensible picks, so it always does. */
export function isAnswered(step: Step, b: Brief): boolean {
  if (step === 'what') return Boolean(b.idea.trim())
  if (step === 'who') return Boolean(b.who.trim() || b.job.trim())
  if (step === 'screens') return b.kinds.length > 0
  return true
}

/**
 * The box that takes the idea, on both paths: five rows to start, then as tall as what is typed, until the dialog reaches the
 * screen's edge and the box scrolls. A browser without `field-sizing` keeps the five rows.
 */
export const GROWS =
  '[&_textarea]:[field-sizing:content] [&_textarea]:max-h-[calc(100dvh-22rem)] [&_textarea]:min-h-[7.25rem] [&_textarea]:resize-none'

export const IDEA_EXAMPLE = 'A leave tracker where HR managers can approve requests and see who is out this week'
