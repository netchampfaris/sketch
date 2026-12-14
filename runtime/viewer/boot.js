// The Viewer's boot script. Runs inside the Viewer shell's sandboxed iframe, or
// alone for a `check` run. Reads a Prototype's source tree out of the page,
// compiles it in the browser, links it, mounts it, and reports what happened.
// Nothing here acts as anyone: the page holds no credential, and the chrome that
// writes is the shell's (runtime/shell), on Sketch's own origin.
import { createApp, h } from 'vue'
import { createRouter, createWebHashHistory } from 'vue-router'
import { FrappeUI, FrappeUIProvider } from 'frappe-ui'
import { compileSFC, compileTS, toCJS } from 'sketch:compiler'
import { start as startTailwind, stats as twStats } from 'sketch:tailwind'

const t = { boot: performance.now() }
const errors = []
const consoleErrors = []
const warnings = []
// Tags the template compiler could not bind to an import. Some of them are
// registered globally by a plugin, so the check happens after mount.
const candidates = []
let router = null
// The payload readData() returned. `report` needs it to paint the status, and
// `report` also runs from the catch below, where readData() itself is what
// threw, so it stays null until the read succeeds.
let payload = null

// ---------------------------------------------------------------- error trap
// A browser error counts only when it comes from the Prototype's own files: every module runs with its path as its
// sourceURL, so its frames name that path. The rest is not the owner's to fix (an extension, the browser refusing
// the sandbox something, the Runtime's own plumbing), so it goes to consoleErrors and stays off the screen and out
// of the count.
function fromPrototype(...texts) {
  const paths = Object.keys(payload?.files || {})
  return texts.some((text) => typeof text === 'string' && text && paths.some((path) => text.includes(path)))
}

// The first frame in the stack that names a Prototype file, as { file, line }.
function ownFrame(stack) {
  const paths = Object.keys(payload?.files || {})
  for (const frame of String(stack || '').split('\n'))
    for (const path of paths) {
      const at = frame.indexOf(`${path}:`)
      if (at >= 0) return { file: path, line: Number.parseInt(frame.slice(at + path.length + 1), 10) }
    }
  return {}
}

window.addEventListener('error', (e) => {
  const stack = e.error?.stack
  if (!fromPrototype(e.filename, stack)) return consoleErrors.push(`[not the prototype] ${e.message}`)
  const where = ownFrame(`${e.filename}:${e.lineno}\n${stack || ''}`)
  errors.push({ kind: 'runtime', message: e.message, file: where.file || e.filename, line: where.line ?? e.lineno })
})
window.addEventListener('unhandledrejection', (e) => {
  const message = String(e.reason?.message || e.reason)
  if (!fromPrototype(e.reason?.stack)) return consoleErrors.push(`[not the prototype] ${message}`)
  errors.push({ kind: 'rejection', message, ...ownFrame(e.reason?.stack) })
})
const realConsoleError = console.error.bind(console)
console.error = (...args) => {
  consoleErrors.push(args.map(String).join(' '))
  realConsoleError(...args)
}

// -------------------------------------------------------- upload_file stub
// The only endpoint a frappe-ui component calls on its own (ticket 07).
// It goes over XMLHttpRequest, not fetch, so the stub has to sit on XHR.
const UPLOAD = '/api/method/upload_file'
const RealXHR = window.XMLHttpRequest
window.XMLHttpRequest = class extends RealXHR {
  open(method, url, ...rest) {
    this.__stub = String(url).includes(UPLOAD)
    if (this.__stub) return
    return super.open(method, url, ...rest)
  }
  setRequestHeader(...a) {
    if (!this.__stub) return super.setRequestHeader(...a)
  }
  send(body) {
    if (!this.__stub) return super.send(body)
    const file = body instanceof FormData ? body.get('file') : null
    const finish = (url) => {
      const doc = {
        name: 'stub-' + Math.random().toString(36).slice(2, 10),
        file_name: file?.name || 'file',
        file_url: url,
        is_private: 0,
        file_size: file?.size || 0,
      }
      Object.defineProperties(this, {
        readyState: { value: 4, configurable: true },
        status: { value: 200, configurable: true },
        response: { value: JSON.stringify({ message: doc }), configurable: true },
        responseText: { value: JSON.stringify({ message: doc }), configurable: true },
      })
      this.upload?.onprogress?.({ lengthComputable: true, loaded: doc.file_size, total: doc.file_size })
      this.onreadystatechange?.()
      this.dispatchEvent(new ProgressEvent('load'))
    }
    if (file instanceof Blob) {
      const fr = new FileReader()
      fr.onload = () => finish(fr.result)
      fr.readAsDataURL(file)
    } else {
      finish('data:,')
    }
  }
}

// ------------------------------------------------------------------ the data
// The renderer carries the tree inside the page. There is no files endpoint.
const SLOT = 'sketch-data'
const UNFILLED = 'SKETCH_DATA'

function readData() {
  const el = document.getElementById(SLOT)
  if (!el) throw new Error(`No <script id="${SLOT}"> in the page. The Runtime was not stamped.`)
  const raw = (el.textContent || '').trim()
  if (!raw || raw === UNFILLED)
    throw new Error(`The <script id="${SLOT}"> slot is empty. Open a Prototype, not the Runtime.`)
  return JSON.parse(raw)
}

// Sketch owns the theme (decision 84). The preference is light, dark or system, and the order is fixed: the theme
// URL parameter, then the reader's prototype theme (`pref`, which the Viewer shell puts in this frame's URL: saved on
// their account, apart from Sketch's own UI theme, or for a Guest the choice made earlier this visit), then system.
// The renderer resolves the theme parameter and sends null when there is none.
//
// The page sits in an opaque origin, so `localStorage` and `sessionStorage` throw. frappe-ui's `useColorScheme`
// reads and writes `localStorage["theme"]`, and a Prototype may keep its own keys, so the Viewer puts stand-ins there:
// "theme" reads this preference and a write hands it to the shell, which saves it (to the account over the session,
// or to the visit); every other key lives in memory for the page. frappe-ui paints `data-theme` itself on a write, so
// a Prototype's switch applies with no reload.
const THEMES = ['light', 'dark']
const CHOICES = [...THEMES, 'system']
const pick = (value) => (THEMES.includes(value) ? value : null)
const choice = (value) => (CHOICES.includes(value) ? value : null)
const dark = window.matchMedia?.('(prefers-color-scheme: dark)')

let preference = 'system'

function paintTheme() {
  document.documentElement.dataset.theme = pick(preference) || (dark?.matches ? 'dark' : 'light')
}

function applyTheme(data) {
  const params = new URLSearchParams(location.search)
  preference = pick(data.theme) || pick(params.get('theme')) || choice(params.get('pref')) || 'system'
  paintTheme()
}

// The Prototype chose a theme. The shell saves it and takes the link's theme out of its own URL
// (runtime/shell/theme.ts): this frame holds no credential.
function saveTheme(value) {
  const next = choice(value)
  // frappe-ui writes back what it read when it starts: that is no choice.
  if (!next || next === preference) return
  preference = next
  if (parent !== window) parent.postMessage({ channel: 'sketch-shell', type: 'theme:choose', data: { theme: next } }, '*')
}

// System follows the computer while the page is open.
dark?.addEventListener?.('change', () => {
  if (preference === 'system') paintTheme()
})

function memoryBacking() {
  const memory = new Map()
  return {
    get: (key) => (memory.has(key) ? memory.get(key) : null),
    set: (key, value) => memory.set(key, value),
    remove: (key) => memory.delete(key),
    keys: () => [...memory.keys()],
  }
}

// A Storage over `backing`. With `theme`, the "theme" key is the prototype theme above.
function makeStorage(backing, theme) {
  const own = (key) => theme && key === 'theme'
  const others = () => backing.keys().filter((key) => !own(key))
  return {
    getItem: (key) => (own(String(key)) ? preference : backing.get(String(key))),
    setItem: (key, value) => (own(String(key)) ? saveTheme(String(value)) : backing.set(String(key), String(value))),
    removeItem: (key) => (own(String(key)) ? undefined : backing.remove(String(key))),
    clear: () => others().forEach((key) => backing.remove(key)),
    key: (index) => [...(theme ? ['theme'] : []), ...others()][index] ?? null,
    get length() {
      return others().length + (theme ? 1 : 0)
    },
  }
}

// The real storage, when this page can reach it (a `check` run, which is not sandboxed), else null.
function realStorage(name) {
  try {
    const real = window[name]
    real.getItem('theme')
    return {
      get: (key) => real.getItem(key),
      set: (key, value) => real.setItem(key, value),
      remove: (key) => real.removeItem(key),
      keys: () => Array.from({ length: real.length }, (_, i) => real.key(i)),
    }
  } catch {
    return null
  }
}

// Before any Prototype code runs. The page's origin is opaque, so the real storage is normally out of reach; where it
// is reachable it is Sketch's own, whose "theme" key is Sketch's UI theme, so "theme" is always this page's.
function installStorage() {
  for (const name of ['localStorage', 'sessionStorage']) {
    const store = makeStorage(realStorage(name) ?? memoryBacking(), name === 'localStorage')
    try {
      Object.defineProperty(window, name, { value: store, configurable: true, enumerable: true })
    } catch {
      // A browser that will not let the property go keeps throwing, as it did before.
    }
  }
}
installStorage()

// ------------------------------------------------------------------- chrome
// Sketch's one piece of DOM inside a Viewer: the status screen. It is plain
// nodes styled by the <style> block in viewer.html, because no frappe-ui
// component renders without Vue and the screen mounts none.
//
// Every string a Prototype owns arrives through textContent. A title is user
// input, and this document already carries the whole source tree.
function el(tag, className, text) {
  const node = document.createElement(tag)
  if (className) node.className = className
  if (text !== undefined) node.textContent = text
  return node
}

function icon(name, size) {
  const node = el('span', `${name} ${size} shrink-0`)
  node.setAttribute('aria-hidden', 'true')
  return node
}

// viewer.html ships the constant "Prototype" in <title>. The renderer replaces
// it (sketch/viewer.py head_html), and this keeps the tab right for a document
// served without that step.
function setTitle(data) {
  const title = typeof data.title === 'string' ? data.title.trim() : ''
  if (title) document.title = title
}

// The Viewer shell's frame: the renderer marks its payload `chrome: 'shell'`, and `check`'s `chrome: 'off'`
// (sketch/viewer.py frame_payload).
const inShell = (data) => data.chrome === 'shell'

// A `check` run (the Guest request that carries `sig` in its URL) shows the design alone: Variants reads this and
// draws no canvas, and no agent starts.
const chromeOff = (data) => data.chrome === 'off' || new URLSearchParams(location.search).has('sig')

// The payload says nothing about who is reading, so the status screen takes that from the shell (the agent's `copy`
// message): is this the owner, and is the agent still building. The shell sends it again whenever the agent starts or
// stops, and the screen repaints. In the shell's frame nothing is painted until it says, so no reader sees another
// reader's screen first; `check` and a frame whose shell never answers get a visitor's screen.
let copyHints = null
const ownerCopy = () => Boolean(copyHints?.owner)
const buildingNow = (data) => (copyHints ? Boolean(copyHints.building) : Boolean(data.building))
// How long the frame waits for the shell's word before it paints a visitor's screen. A shell answers in well under
// this; a shell whose agent failed to load never does.
const HINTS_WAIT_MS = 3000

// The statuses that can leave the page empty. `errors` mounted the Prototype,
// but an error thrown while it first rendered leaves #app with nothing in it,
// and the guard in paintStatus keeps any page that did render.
const STATUS_SHAPE = {
  empty: 'empty',
  errors: 'failed',
  'compile-failed': 'failed',
  'link-failed': 'failed',
  'boot-failed': 'failed',
}

// The first few name the mistake. The rest fold under "Show N more", and the copy carries every one.
const SHOWN_ERRORS = 3

const SVG = 'http://www.w3.org/2000/svg'

function svg(tag, attrs, className) {
  const node = document.createElementNS(SVG, tag)
  for (const [k, v] of Object.entries(attrs || {})) node.setAttribute(k, String(v))
  if (className) node.setAttribute('class', className)
  return node
}

// The pointer from Sketch's logo, in the logo's 64-unit space, and the move that puts its tip at 0,0.
const POINTER =
  'M30.57 30.64A1.625 1.625 0 0 1 32.63 28.52L49.79 34.65L49.85 38.55L43.76 41.26L41.04 47.38L37.12 47.44ZM34.89 32.78L45.95 36.73L41.3 38.8L39.13 43.66Z'
const POINTER_TIP = 'translate(-31.2 -29.2)'

const pointer = (x, y) => {
  const g = svg('g', x === undefined ? {} : { transform: `translate(${x} ${y})` }, x === undefined ? 'pointer' : '')
  g.append(svg('path', { d: POINTER, transform: POINTER_TIP }, 'cursor'))
  return g
}

// "Your agent is building this": a page is drawn part by part, shrinks onto a canvas, and three variants of it branch
// off and fill in. One 10.7 second loop; the styles are in viewer.html (.sk-art). `rest` is the empty page, still,
// for a Prototype nothing has been made in yet. Under reduced motion the loop is its finished frame.
const DOTS = [26, 40, 54, 68, 82, 96, 110, 124, 138, 152, 166, 180, 194].flatMap((x) =>
  [30, 44, 58, 72, 86, 100, 114, 128].map((y) => [x, y]),
)
const BRANCHES = [
  ['stem', 'M82 79H98'],
  ['first', 'M98 79V51A4 4 0 0 1 102 47H116'],
  ['second', 'M98 79H116'],
  ['third', 'M98 79V107A4 4 0 0 0 102 111H116'],
]
// Each card's layout, as [x, y, width, height] from the card's corner.
const CARDS = [
  ['one', 33.5, [[4, 4, 13, 19], [20, 4, 32, 8], [20, 15, 32, 8]]],
  ['two', 65.5, [[4, 4, 48, 5], [4, 12, 14, 11], [21, 12, 14, 11], [38, 12, 14, 11]]],
  ['three', 97.5, [[4, 4, 30, 19], [37, 4, 15, 3], [37, 10, 10, 3], [37, 17, 15, 6]]],
]

function illustration(rest) {
  const art = svg('svg', { viewBox: '0 0 200 142', 'aria-hidden': 'true' }, `sk-art ${rest ? 'resting' : 'moving'}`)
  art.append(svg('rect', { x: 18, y: 9, width: 164, height: 124, rx: 8 }, 'frame'))
  art.append(svg('line', { x1: 18, y1: 25, x2: 182, y2: 25 }, 'frame'))
  for (const cx of [28, 35, 42]) art.append(svg('circle', { cx, cy: 17, r: 2 }, 'dot'))

  if (rest) {
    art.append(svg('rect', { x: 28, y: 40, width: 144, height: 14, rx: 3 }, 'slot'))
    art.append(svg('rect', { x: 28, y: 60, width: 34, height: 58, rx: 3 }, 'slot'))
    art.append(svg('rect', { x: 68, y: 60, width: 104, height: 58, rx: 3 }, 'slot'))
    art.append(pointer(150, 106))
    return art
  }

  // A window of its own, so the page and the canvas stay inside the frame.
  const view = svg('svg', { x: 18.7, y: 25.7, width: 162.6, height: 106.6, viewBox: '18.7 25.7 162.6 106.6' })
  const canvas = svg('g', {}, 'canvas')
  const dots = svg('g', {}, 'dots')
  for (const [cx, cy] of DOTS) dots.append(svg('circle', { cx, cy, r: 0.9 }, 'speck'))
  canvas.append(dots)
  for (const [name, d] of BRANCHES) canvas.append(svg('path', { d, pathLength: 1 }, `branch ${name}`))

  const source = svg('g', {}, 'source')
  source.append(svg('rect', { x: 14, y: 24, width: 172, height: 110, rx: 13 }, 'card'))
  const parts = [
    ['a', 28, 39, 144, 14],
    ['b', 28, 59, 40, 60],
    ['c', 74, 59, 98, 60],
  ]
  for (const [k, x, y, width, height] of parts) source.append(svg('rect', { x, y, width, height, rx: 3 }, `part drawn ${k}`))
  for (const [k, x, y, width, height] of parts) source.append(svg('rect', { x, y, width, height }, `marquee m${k}`))
  canvas.append(source)

  for (const [name, y, blocks] of CARDS) {
    const card = svg('g', {}, `variant ${name}`)
    card.append(svg('rect', { x: 116, y, width: 56, height: 27, rx: 4 }, 'under'))
    card.append(svg('rect', { x: 116, y, width: 56, height: 27, rx: 4 }, 'pending'))
    const finished = svg('g', {}, 'finished')
    finished.append(svg('rect', { x: 116, y, width: 56, height: 27, rx: 4 }, 'tile'))
    for (const [x, by, width, height] of blocks)
      finished.append(svg('rect', { x: 116 + x, y: y + by, width, height, rx: 1.5 }, 'block'))
    card.append(finished)
    canvas.append(card)
  }
  view.append(canvas)
  art.append(view)
  art.append(pointer())
  return art
}

// lucide-wrench, drawn here: the runtime's icon CSS carries the icons frappe-ui uses, and this is not one.
function wrench() {
  const icon = svg('svg', {
    viewBox: '0 0 24 24',
    width: 20,
    height: 20,
    fill: 'none',
    stroke: 'currentColor',
    'stroke-width': 2,
    'stroke-linecap': 'round',
    'stroke-linejoin': 'round',
    'aria-hidden': 'true',
  })
  icon.append(
    svg('path', {
      d: 'M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.106-3.105c.32-.322.863-.22.983.218a6 6 0 0 1-8.259 7.057l-7.91 7.91a1 1 0 0 1-2.999-3l7.91-7.91a6 6 0 0 1 7.057-8.259c.438.12.54.662.219.984z',
    }),
  )
  const circle = el('span', 'sk-status-glyph grid size-10 shrink-0 place-items-center rounded-full bg-surface-amber-2 text-ink-amber-7')
  circle.append(icon)
  return circle
}

// The title and the line under it. aria-live, so a screen reader hears "building" turn into "needs a fix".
function words(title, text, wide) {
  const box = el('div', 'mt-5')
  box.setAttribute('aria-live', 'polite')
  box.append(el('h1', 'text-xl-semibold text-ink-gray-9', title))
  box.append(el('p', `mx-auto mt-2 text-p-base text-ink-gray-6 ${wide ? 'text-balance' : 'max-w-sm'}`, text))
  return box
}

// A frappe-ui Button, as markup: the subtle gray and ghost gray variants at the default size.
const BUTTON = 'inline-flex h-7 shrink-0 items-center justify-center gap-2 rounded-4 px-2 text-base transition-colors'
const SUBTLE = 'bg-surface-gray-2 text-ink-gray-8 hover:bg-surface-gray-3 active:bg-surface-gray-4'
const GHOST = 'bg-transparent text-ink-gray-8 hover:bg-surface-gray-3 active:bg-surface-gray-4'

function button(variant, label, iconName) {
  const node = el('button', `${BUTTON} ${variant === 'subtle' ? SUBTLE : GHOST}`)
  node.type = 'button'
  setButton(node, label, iconName)
  return node
}

function setButton(node, label, iconName) {
  node.replaceChildren(...(iconName ? [icon(iconName, 'size-4')] : []), el('span', '', label))
}

// "src/pages/About.vue:12". A long path wraps after a slash, and none of it is hidden.
function whereNode(error) {
  const where = el('p', 'sk-where font-mono text-xs text-ink-gray-5')
  const parts = String(error.file).split('/')
  parts.forEach((part, at) => {
    if (at) where.append(document.createTextNode('/'), document.createElement('wbr'))
    where.append(document.createTextNode(part))
  })
  if (Number.isFinite(error.line)) where.append(document.createTextNode(`:${error.line}`))
  return where
}

function errorRow(error) {
  const row = el('li', 'sk-error px-4 py-3')
  if (error.file) row.append(whereNode(error))
  // A Vue error carries a code frame after its first line. The frame keeps its line breaks and its caret, in mono.
  const message = shownMessage(error)
  const cut = message.indexOf('\n')
  const head = cut === -1 ? message : message.slice(0, cut)
  const frame = cut === -1 ? '' : message.slice(cut).replace(/^\n+/, '')
  row.append(el('p', `sk-message ${error.file ? 'mt-1 ' : ''}break-words text-p-base text-ink-gray-8`, head))
  if (frame) row.append(el('pre', 'sk-frame mt-2 whitespace-pre-wrap break-words font-mono text-xs text-ink-gray-6', frame))
  return row
}

const messageOf = (error) => String(error.message || 'No message.')

// The row already says the file above, so what repeats it is dropped from what is shown: the compiler's
// "Error transforming <that file>: " lead-in, and the line a Vue code frame opens with, which is that file's path. Another
// file's name stays, and the text copied for the agent is never shortened.
function shownMessage(error) {
  let message = messageOf(error)
  if (!error.file) return message
  const lead = `Error transforming ${error.file}: `
  if (message.startsWith(lead) && message.length > lead.length) message = message.slice(lead.length)
  const lines = message.split('\n')
  if (lines.length > 1) message = lines.filter((line, at) => at === 0 || line.trim() !== error.file).join('\n').replace(/\n{3,}/g, '\n\n')
  return message
}

// What the owner pastes to their agent. Every error, not only the ones on the screen.
function errorsForAgent(data, list) {
  const title = typeof data.title === 'string' ? data.title.trim() : ''
  const slug = typeof data.slug === 'string' ? data.slug : ''
  const name = [title && `"${title}"`, slug && `(${slug})`].filter(Boolean).join(' ')
  const ask = list.length === 1 ? 'Please fix this error and commit:' : `Please fix these ${list.length} errors and commit:`
  const lines = list.map((error) => {
    if (!error.file) return `- ${messageOf(error)}`
    const where = Number.isFinite(error.line) ? `${error.file}:${error.line}` : error.file
    return `- ${where}: ${messageOf(error)}`
  })
  return `My Sketch prototype ${name} doesn't open. ${ask}\n\n${lines.join('\n')}`
}

async function copyText(text) {
  try {
    await navigator.clipboard.writeText(text)
    return
  } catch {
    // A frame the browser keeps from the clipboard API: the old way still works inside a click.
  }
  const area = el('textarea')
  area.value = text
  area.setAttribute('readonly', '')
  area.style.cssText = 'position:fixed;opacity:0;pointer-events:none'
  document.body.append(area)
  area.select()
  try {
    document.execCommand('copy')
  } finally {
    area.remove()
  }
}

function fixOwner(box, data) {
  const one = errors.length === 1
  box.append(
    words(
      'Prototype needs a fix',
      one
        ? "Copy the error for your agent. This page reloads when it's fixed."
        : "Copy the errors for your agent. This page reloads when they're fixed.",
      true,
    ),
  )

  const label = one ? 'Copy error' : `Copy ${errors.length} errors`
  const actions = el('div', 'mt-5 flex flex-wrap items-center justify-center gap-2')
  const copy = button('subtle', label, 'lucide-copy')
  copy.classList.add('sk-copy')
  let timer = 0
  copy.addEventListener('click', async () => {
    await copyText(errorsForAgent(data, errors))
    // "Copied" is shorter than the label: hold the width so the row does not shift while it shows.
    if (!timer) copy.style.minWidth = `${copy.getBoundingClientRect().width}px`
    setButton(copy, 'Copied', 'lucide-check')
    clearTimeout(timer)
    timer = setTimeout(() => {
      timer = 0
      setButton(copy, label, 'lucide-copy')
      copy.style.minWidth = ''
    }, 2000)
  })

  // The errors sit behind a disclosure, closed until the owner opens it.
  const list = el('ul', 'sk-status-list divide-y divide-outline-gray-2')
  list.id = 'sk-errors'
  const errorBox = el('div', 'mt-6 w-full rounded-5 bg-surface-gray-1 text-left')
  errorBox.hidden = true
  errorBox.append(list)

  const rest = errors.length - SHOWN_ERRORS
  let open = false
  let all = false
  const fill = () => list.replaceChildren(...errors.slice(0, all ? errors.length : SHOWN_ERRORS).map(errorRow))
  fill()

  const closedLabel = one ? 'Show error' : `Show ${errors.length} errors`
  const openLabel = one ? 'Hide error' : 'Hide errors'
  const disclose = button('ghost', '')
  disclose.classList.add('sk-disclose')
  // The button hugs its label, so it narrows a little when it opens and the row shifts sideways by that much.
  const setDisclose = (isOpen) =>
    disclose.replaceChildren(
      icon(isOpen ? 'lucide-chevron-up' : 'lucide-chevron-down', 'size-4'),
      el('span', '', isOpen ? openLabel : closedLabel),
    )
  setDisclose(false)
  disclose.setAttribute('aria-controls', list.id)
  disclose.setAttribute('aria-expanded', 'false')

  const more = button('ghost', `Show ${rest} more`)
  more.classList.add('sk-more', 'mt-2')
  more.style.display = 'none'
  more.setAttribute('aria-controls', list.id)
  more.setAttribute('aria-expanded', 'false')

  disclose.addEventListener('click', () => {
    open = !open
    errorBox.hidden = !open
    more.style.display = !open || rest <= 0 ? 'none' : ''
    setDisclose(open)
    disclose.setAttribute('aria-expanded', String(open))
  })
  more.addEventListener('click', () => {
    all = !all
    fill()
    setButton(more, all ? 'Show less' : `Show ${rest} more`)
    more.setAttribute('aria-expanded', String(all))
  })

  actions.append(copy, disclose)
  box.append(actions, errorBox, more)
}

// Which screen a status shows: first use, the agent still building, or a fix to make.
const screenKey = (shape, data) => (shape === 'empty' ? 'first-use' : buildingNow(data) ? 'building' : 'fix')

// The screen for each key, as [the box's width, what goes in it].
function screenFor(key, data) {
  const owner = ownerCopy()
  if (key === 'first-use')
    return [
      'max-w-md',
      (box) => {
        box.append(illustration(true))
        box.append(
          owner
            ? words('No pages yet', "Ask your agent to build one. It opens here when it's ready.")
            : words('No pages yet', "Its owner hasn't built anything yet."),
        )
      },
    ]
  if (key === 'building')
    return [
      'max-w-md',
      (box) => {
        box.append(illustration(false))
        box.append(
          owner
            ? words('Your agent is building this', "This page opens it when it's ready.")
            : words('This prototype is being built', 'Refresh this page in a few minutes.'),
        )
      },
    ]
  return [
    'max-w-[480px]',
    (box) => {
      box.append(wrench())
      if (owner) fixOwner(box, data)
      else box.append(words("This prototype can't open right now", 'Its owner needs to fix it. Try again later.', true))
    },
  ]
}

// `report` used to write window.__sketch and post a message and nothing else,
// so an empty tree and a failed build both left a white page. A new user's
// first URL is a freshly created Prototype, so white was the first thing Sketch
// showed them.
function paintStatus(status, data) {
  const shape = STATUS_SHAPE[status]
  if (!shape) return

  const root = document.getElementById('app')
  // startTailwind runs after the mount and can still throw, and that reports
  // boot-failed. The Prototype is on the screen by then, and a working page is
  // worth more than the message.
  if (!root || root.firstElementChild) return

  const key = screenKey(shape, data)
  const [width, fill] = screenFor(key, data)
  const box = el('div', `sk-status-box flex w-full ${width} flex-col items-center text-center`)
  fill(box)
  // The owner's needs-a-fix block hangs from a fixed top: opening the list must not move the buttons just clicked.
  const anchored = key === 'fix' && ownerCopy()
  const screen = el('div', `sk-status flex min-h-full justify-center px-4 sm:px-6 ${anchored ? 'items-start pb-16 pt-24 sm:pt-32' : 'items-center py-16'}`)
  screen.dataset.screen = key
  screen.dataset.reader = ownerCopy() ? 'owner' : 'visitor'
  screen.append(box)
  root.append(screen)
}

// -------------------------------------------------------------- module link
const EXT = ['', '.ts', '.js', '.vue', '/index.ts', '/index.js']
// Matches `from '…'`, `import '…'`, `import('…')`, `export … from '…'`.
const SPEC = /(\bfrom\s+|\bimport\s*\(\s*|\bimport\s+)(['"])([^'"\n]+)\2/g
// `import <clause> from '<specifier>'`, for the named-export check.
const NAMED_IMPORT = /\bimport\s+([^'";]+?)\s+from\s*(['"])([^'"\n]+)\2/g

function normalize(base, spec) {
  const parts = base.split('/').slice(0, -1)
  for (const seg of spec.split('/')) {
    if (seg === '.' || seg === '') continue
    if (seg === '..') parts.pop()
    else parts.push(seg)
  }
  return parts.join('/')
}

function resolve(files, base, spec) {
  if (!spec.startsWith('.')) return null // bare specifier: the import map owns it
  const target = normalize(base, spec)
  for (const ext of EXT) if (files[target + ext] !== undefined) return target + ext
  return null
}

// Every bare specifier the tree imports, so they load before the registry runs.
function bareSpecifiers(compiled) {
  const out = new Set()
  for (const code of Object.values(compiled))
    for (const m of code.matchAll(SPEC)) if (!m[3].startsWith('.')) out.add(m[3])
  return [...out]
}

// The names a file imports from each bare specifier. ESM checks these at link
// time; the registry runs CommonJS, so the check is here instead.
function namedImports(code) {
  const out = []
  for (const m of code.matchAll(NAMED_IMPORT)) {
    if (m[3].startsWith('.')) continue
    const inner = m[1].match(/\{([^}]*)\}/)
    if (!inner) continue
    for (const part of inner[1].split(',')) {
      const name = part.trim().split(/\s+as\s+/)[0].trim()
      if (name && !name.startsWith('type ')) out.push({ specifier: m[3], name })
    }
  }
  return out
}

// -------------------------------------------------------------- the registry
// Each module runs once, into its own exports object, and that object is
// registered before the body runs. An import cycle therefore sees the partly
// filled exports, the way Node and a bundler resolve one.
function makeRegistry(files, factories, bare, wrap) {
  const modules = new Map()
  const styles = new Map()

  function inject(path) {
    if (!styles.has(path)) {
      const el = document.createElement('style')
      el.dataset.sketchCss = path
      el.textContent = files[path]
      document.head.append(el)
      styles.set(path, Object.freeze({ __esModule: true, default: path }))
    }
    return styles.get(path)
  }

  function load(path) {
    const found = modules.get(path)
    if (found) return found.exports
    const module = { exports: {} }
    modules.set(path, module)
    factories[path](module.exports, (spec) => request(path, spec), module)
    return module.exports
  }

  function request(from, spec) {
    if (!spec.startsWith('.')) {
      if (bare.has(spec)) return bare.get(spec)
      throw new Error(`Cannot resolve "${spec}" from ${from}`)
    }
    const hit = resolve(files, from, spec)
    if (!hit) throw new Error(`Cannot resolve "${spec}" from ${from}`)
    if (hit.endsWith('.css')) return inject(hit)
    if (!factories[hit]) throw new Error(`Cannot import "${spec}" from ${from}: not a module`)
    return wrap ? wrap(hit, load(hit)) : load(hit)
  }

  // An import from a module the registry does not hold (a tag drawn on its own, catalogOf).
  load.request = request
  return load
}

// ------------------------------------------------------- teammates' variants
// src/variants/@name/ is a teammate's folder, written only by that person's agent. src/variants/adopted/ holds the
// ones the owner made the default; src/variants/adopted.json says who made each and which one leads its set.
const GUEST = /^src\/variants\/@[a-z0-9-]+\//
const ADOPTED = /^src\/variants\/adopted\/.+\.vue$/
const REGISTRY = 'src/variants/adopted.json'
const authorOf = (path) => path.split('/')[2].slice(1)

function adoptedRows(files) {
  try {
    const rows = JSON.parse(files[REGISTRY] || '{}')
    return rows && typeof rows === 'object' ? rows : {}
  } catch {
    return {}
  }
}

// `<variant set="KPI strip" name="Compact" />` or `<variant component="src/components/KpiStrip.vue" name="Compact" />`.
// The author is the folder the file is in, never a word in the file.
function variantsOf(data, compiled, blocks, skip, loader) {
  const adopted = adoptedRows(data.files || {})
  const out = []
  for (const path of Object.keys(compiled)) {
    if (!path.endsWith('.vue')) continue
    let author = ''
    let lead = false
    if (GUEST.test(path)) author = authorOf(path)
    else if (ADOPTED.test(path)) {
      author = String(adopted[path]?.author || '')
      lead = Boolean(adopted[path]?.default)
      if (!data.authors?.[author]) continue
    } else continue

    const tag = (blocks[path] || []).find((b) => b.type === 'variant')
    if (!tag) continue
    const text = (k) => (typeof tag.attrs[k] === 'string' ? tag.attrs[k].trim() : '')
    const [name, set, component] = [text('name'), text('set'), text('component')]
    if (!name || Boolean(set) === Boolean(component)) {
      skip(path, '<variant> needs name="…" and exactly one of set="…" or component="…".')
      continue
    }
    if (component && (!component.endsWith('.vue') || compiled[component] === undefined || GUEST.test(component))) {
      skip(path, `${component} is not a component of this prototype.`)
      continue
    }
    // `from`: the option this one is a take on, which the canvas draws it as a branch of.
    out.push({ value: path.slice('src/variants/'.length, -'.vue'.length), label: name, author, set, component, from: text('from'), lead, load: () => loader(path) })
  }
  return out
}

// Every `<Variants>` tag the owner wrote, as the compiler read it (runtime-entry/compiler.js variantsIn), which files
// each file imports, and every path the source writes as text. The canvas lists each tag once, whether or not a page
// draws it, and fills a route's params from a path it links to (runtime/variants/hosts.ts).
const PATH_TEXT = /(['"`])(\/[^'"`\s$]*)\1/g
function catalogOf(view, owned, variants) {
  const tags = []
  const imports = {}
  const paths = new Set()
  for (const [file, code] of Object.entries(owned)) {
    for (const v of variants[file] ?? []) tags.push({ file, ...v })
    imports[file] = [...code.matchAll(SPEC)].flatMap((m) => (m[3].startsWith('.') ? [resolve(view, file, m[3])].filter(Boolean) : []))
    for (const m of view[file].matchAll(PATH_TEXT)) paths.add(m[2])
  }
  return { tags, imports, paths: [...paths] }
}

// One tag drawn on its own: its file with the template cut down to the tag, so nothing around it (a closed dialog or
// popover, a v-if, a tab nobody opened, another set's option) keeps it from drawing. The script, imports and styles are
// the file's own. A v-if, v-else or v-show on the tag itself goes too.
async function isolate(view, load, tag) {
  const src = view[tag.file]
  const [from, to] = tag.at
  let el = src.slice(from, to)
  for (const [a, b] of [...tag.shownIf].sort((x, y) => y[0] - x[0])) el = el.slice(0, a - from) + el.slice(b - from)
  const r = await compileSFC(tag.file, src.slice(0, tag.template[0]) + el + src.slice(tag.template[1]))
  if (r.errors.length) throw new Error(r.errors[0].message)
  const cjs = toCJS(tag.file, r.code)
  if (cjs.errors.length) throw new Error(cjs.errors[0].message)
  const module = { exports: {} }
  new Function('exports', 'require', 'module', cjs.code)(module.exports, (spec) => load.request(tag.file, spec), module)
  return module.exports.default
}

// ------------------------------------------------------------------- run it
async function run() {
  const data = readData()
  payload = data
  // Chrome.vue reads this: in the shell's frame the Demo pill is the shell's to draw (runtime/shell/DemoPill.vue).
  document.documentElement.dataset.sketchChrome = chromeOff(data) ? 'off' : 'shell'
  applyTheme(data)
  setTitle(data)
  const files = data.files || {}

  // A brand-new Prototype has no files until a recipe or the agent writes one.
  if (!Object.keys(files).length) return report('empty')

  // The Runtime owns the mount, so it needs these two files by name. Say which
  // one is missing, rather than failing later on an undefined import.
  const missing = []
  if (files['src/App.vue'] === undefined) missing.push('src/App.vue')
  if (files['src/router.ts'] === undefined && files['src/router.js'] === undefined)
    missing.push('src/router.ts')
  for (const file of missing)
    errors.push({
      kind: 'precondition',
      file,
      message: `${file} is missing. The Runtime imports it to mount the Prototype.`,
    })
  if (errors.length) return report('link-failed')

  // 1. compile every file. A teammate's file (src/variants/@name/) is compiled apart: a mistake in it is a warning
  //    and the file is skipped, so it can never fail the owner's page. Its styles are dropped.
  t.compileStart = performance.now()
  const compiled = {}
  const blocks = {}
  const variants = {}
  const view = { ...files }
  let css = ''
  const guests = new Set(Object.keys(files).filter((p) => GUEST.test(p)))
  const skip = (path, message) => {
    delete compiled[path]
    delete view[path]
    warnings.push({ kind: 'variant-skipped', file: path, message: `Skipped, so it is not an option. ${message}` })
  }
  const said = (list) => list.map((e) => (Number.isFinite(e.line) ? `Line ${e.line}: ` : '') + e.message).join(' ')
  for (const [path, source] of Object.entries(files)) {
    const guest = guests.has(path)
    if (guest && !data.authors?.[authorOf(path)]) {
      skip(path, `${authorOf(path)} is not a Sketch user.`)
      continue
    }
    if (path.endsWith('.vue')) {
      const r = await compileSFC(path, source)
      if (guest && r.errors.length) {
        skip(path, said(r.errors))
        continue
      }
      errors.push(...r.errors.map((e) => ({ kind: 'compile', ...e })))
      for (const m of (r.code || '').matchAll(/_resolveComponent\(\s*"([^"]+)"/g))
        candidates.push({ file: path, tag: m[1] })
      compiled[path] = r.code
      blocks[path] = r.blocks || []
      variants[path] = r.variants || []
      if (!guest) css += r.css
    } else if (path.endsWith('.ts') || path.endsWith('.js')) {
      const r = compileTS(path, source)
      if (guest && r.errors.length) {
        skip(path, said(r.errors))
        continue
      }
      errors.push(...r.errors.map((e) => ({ kind: 'compile', ...e })))
      compiled[path] = r.code
    } else if (guest) {
      delete view[path]
    }
  }
  t.compileEnd = performance.now()
  if (errors.length) return report('compile-failed')

  // 2. link. Relative specifiers resolve inside the tree; bare ones load
  //    through the import map, once, before any module body runs.
  const bare = new Map()
  const load1 = async (spec) => {
    // A namespace object carries no __esModule, so sucrase's default-import
    // interop would wrap it again. Copy it and mark it.
    bare.set(spec, Object.freeze({ ...(await import(spec)), __esModule: true }))
  }
  const owned = Object.fromEntries(Object.entries(compiled).filter(([p]) => !guests.has(p)))
  for (const spec of bareSpecifiers(owned)) {
    try {
      await load1(spec)
    } catch (e) {
      errors.push({ kind: 'resolve', message: `Cannot resolve "${spec}". ${String(e?.message || e)}` })
    }
  }
  for (const [path, code] of Object.entries(owned)) {
    for (const m of code.matchAll(SPEC))
      if (m[3].startsWith('.') && !resolve(view, path, m[3]))
        errors.push({ kind: 'resolve', file: path, message: `Cannot resolve "${m[3]}"` })
    for (const { specifier, name } of namedImports(code)) {
      const ns = bare.get(specifier)
      if (ns && !(name in ns))
        errors.push({ kind: 'resolve', file: path, message: `"${specifier}" has no export named "${name}"` })
    }
  }
  if (errors.length) return report('link-failed')

  // A teammate's files link the same way, and the ones that do not are skipped, one at a time and then whatever
  // imported them.
  const badBare = new Set()
  const guestCode = () => Object.fromEntries(Object.entries(compiled).filter(([p]) => guests.has(p)))
  for (const spec of bareSpecifiers(guestCode()))
    if (!bare.has(spec))
      try {
        await load1(spec)
      } catch {
        badBare.add(spec)
      }
  for (let changed = true; changed; ) {
    changed = false
    for (const [path, code] of Object.entries(guestCode())) {
      let why = ''
      for (const m of code.matchAll(SPEC)) {
        const bad = m[3].startsWith('.') ? !resolve(view, path, m[3]) : badBare.has(m[3])
        if (bad) why = `Cannot resolve "${m[3]}".`
      }
      for (const { specifier, name } of namedImports(code)) {
        const ns = bare.get(specifier)
        if (ns && !(name in ns)) why = `"${specifier}" has no export named "${name}".`
      }
      if (why) {
        skip(path, why)
        changed = true
      }
    }
  }

  const factories = {}
  for (const [path, code] of Object.entries(compiled)) {
    const cjs = toCJS(path, code)
    if (guests.has(path) && cjs.errors.length) {
      skip(path, said(cjs.errors))
      continue
    }
    errors.push(...cjs.errors.map((e) => ({ kind: 'compile', ...e })))
    if (cjs.errors.length) continue
    factories[path] = new Function('exports', 'require', 'module', `${cjs.code}\n//# sourceURL=${path}`)
  }
  if (errors.length) return report('link-failed')

  // The variants teammates made, and the ones the owner adopted: options of the set each one names. They
  // load on first use, inside a boundary (runtime/variants/Variants.vue).
  const extras = variantsOf(data, compiled, blocks, skip, (path) => load(path).default)
  if (extras.length && !bare.has('sketch:variants')) {
    try {
      await load1('sketch:variants')
    } catch (e) {
      extras.length = 0
      warnings.push({ kind: 'variant-skipped', message: `The variants could not load. ${String(e?.message || e)}` })
    }
  }
  const targets = new Set(extras.map((e) => e.component).filter(Boolean))
  const wrapped = new Map()
  // A component a teammate made a variant for becomes a set whose first option is the component itself.
  const wrap = (path, mod) => {
    if (!targets.has(path) || !mod.default) return mod
    if (!wrapped.has(path))
      wrapped.set(
        path,
        Object.freeze({ ...mod, __esModule: true, default: bare.get('sketch:variants').wrapComponent(mod.default, path) }),
      )
    return wrapped.get(path)
  }
  const load = makeRegistry(view, factories, bare, wrap)
  // When each option first appeared, so every set shows its options oldest first (sketch/variant_order.py).
  bare.get('sketch:variants')?.registerSeen?.(data.variant_seen)
  bare.get('sketch:variants')?.registerCatalog?.(catalogOf(view, owned, variants), (tag) => isolate(view, load, tag))
  if (extras.length)
    bare.get('sketch:variants').registerExtras(extras, data.authors || {}, (extra, err) =>
      warnings.push({
        kind: 'variant-failed',
        file: `src/variants/${extra.value}.vue`,
        message: `This option did not load. ${String(err?.message || err)}`,
      }),
    )

  // 3. styles before mount, so first paint is styled
  if (css) {
    const el = document.createElement('style')
    el.id = 'sfc-styles'
    el.textContent = css
    document.head.append(el)
  }

  // 4. mount. The Runtime owns the mount and the router; a Prototype ships
  //    src/App.vue and src/router.ts and no entry file.
  t.mountStart = performance.now()
  const App = load('src/App.vue').default
  const routes = load(files['src/router.ts'] !== undefined ? 'src/router.ts' : 'src/router.js').default
  router = createRouter({ history: createWebHashHistory(), routes })
  // FrappeUIProvider mounts the imperative dialog and toast surfaces. Without
  // it `dialog.confirm()` and `toast.success()` do nothing and report no
  // error, so the Runtime mounts it rather than trusting every Prototype to.
  // It renders no wrapper element of its own.
  // A Prototype that imports `sketch:variants` gets the Demo pill and the canvas beside its App. The canvas draws
  // that App in frames, so it is handed the component. It is inside the provider, so its toasts and dialogs work.
  const Chrome = bare.get('sketch:variants')?.Chrome
  const app = createApp(() => h(FrappeUIProvider, null, { default: () => [h(App), Chrome && h(Chrome, { shell: App })] }))
  app.config.errorHandler = (err, _i, info) =>
    errors.push({ kind: 'vue', message: String(err?.message || err), info })
  app.use(router).use(FrappeUI)

  // Production Vue drops "Failed to resolve component". Rebuild it: every
  // globally registered name is on the app context once the plugins are in.
  const camel = (n) => n.replace(/-(\w)/g, (_, c) => c.toUpperCase())
  const pascal = (n) => camel(n)[0].toUpperCase() + camel(n).slice(1)
  const known = new Set(['RouterView', 'RouterLink'])
  for (const n of Object.keys(app._context.components)) known.add(pascal(n))
  for (const { file, tag } of candidates) {
    if (known.has(pascal(tag))) continue
    warnings.push({
      kind: 'unresolved-component',
      file,
      message: `<${tag}> is not imported or registered. A production build renders nothing for it.`,
    })
  }
  await router.isReady()
  // check walks the routes through this, not through the DOM.
  window.__sketchGoto = async (path) => {
    await router.push(path)
    await nextPaint()
  }
  app.mount('#app')
  await nextPaint()
  t.mounted = performance.now()

  // 5. Tailwind layer 2 for the Prototype's own utilities
  t.twStart = performance.now()
  await startTailwind()
  await nextPaint()
  t.twDone = performance.now()

  report('ok')
}

// The shell's frame talks to the shell through the agent, whatever the status: an empty or broken tree
// still needs its route, theme and status copy. It is a separate module, loaded after the first paint, so
// it cannot slow or break it, and a failure to load it is a warning and nothing more. A Prototype never
// imports it, and the import map names it for this file alone.
async function startShellAgent(status) {
  try {
    const { startAgent } = await import('sketch:agent')
    startAgent({
      status,
      routes: router ? [...new Set(router.getRoutes().map((r) => r.path))] : [],
      router,
      files: (payload && payload.files) || {},
      repaint: (hints) => {
        copyHints = hints
        document.querySelector('.sk-status')?.remove()
        paintStatus(status, payload || {})
      },
    })
  } catch (e) {
    console.warn('[sketch] the shell agent did not load:', e)
  }
}

const round = (n) => (Number.isFinite(n) ? Math.round(n * 10) / 10 : null)

function nextPaint() {
  return new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))
}

function report(status) {
  // A Vue error after a clean mount still means the Prototype is broken.
  if (status === 'ok' && errors.length) status = 'errors'
  const result = {
    status,
    errors,
    warnings,
    routes: router ? [...new Set(router.getRoutes().map((r) => r.path))] : [],
    consoleErrors,
    timings: {
      compileMs: round(t.compileEnd - t.compileStart),
      mountMs: round(t.mounted - t.mountStart),
      tailwindMs: round(t.twDone - t.twStart),
      totalMs: round((t.twDone || performance.now()) - t.boot),
    },
    tailwind: twStats,
  }
  window.__sketch = result
  // Every caller passes through here, including the run().catch below, so one
  // call covers every status that leaves the page empty. It runs before the
  // message, because `check` screenshots as soon as the message arrives.
  const shell = payload && inShell(payload) && !chromeOff(payload)
  const paint = () => {
    try {
      paintStatus(status, payload || {})
    } catch {
      // The result is the contract `check` reads, and console.error is captured
      // into it above. A DOM failure must take down neither.
    }
  }
  // In the shell's frame the screen waits for the shell to say who is reading (`repaint` above), so nobody sees
  // another reader's screen first. A shell that never says gets a visitor's screen.
  if (!shell) paint()
  else if (STATUS_SHAPE[status]) setTimeout(() => copyHints || paint(), HINTS_WAIT_MS)
  parent.postMessage({ type: 'sketch:check', result }, '*')
  if (shell) startShellAgent(status)
  return result
}

run().catch((e) => {
  errors.push({ kind: 'boot', message: String(e?.message || e), stack: e?.stack })
  report('boot-failed')
})
