/**
 * The reads every screen shares.
 *
 * Writes are not here. A card owns its own rename, delete and public toggle,
 * so one card's spinner never disables the others. `removeFromShared` is the
 * exception: SharedCard starts it, and PrototypesScreen's list and tab counts
 * read the set it hides, so neither of them can own it.
 */
import { computed, ref, watch } from 'vue'
import { call, toast, useCall } from 'frappe-ui'
import { agentRows } from './agentClients'
import type {
  AgentToken,
  Prototype,
  SharedPrototype,
  SketchSession,
} from './types'

/**
 * How long a toast with Undo stays up. Longer than frappe-ui's 4 seconds: the person reads what happened, looks for the
 * change, then reaches for Undo.
 */
export const UNDO_TOAST_MS = 8000

/** A whitelisted method in `sketch/api.py`. */
export function method(name: string): string {
  return `/api/v2/method/sketch.api.${name}`
}

export const session = useCall<SketchSession>({
  url: method('get_session'),
  immediate: false,
})

export const prototypes = useCall<Prototype[]>({
  url: method('list_prototypes'),
  immediate: false,
  initialData: [],
})

/**
 * Prototypes other people invited this user to. Empty for most users. The
 * gallery's Shared tab holds these and `conversationPrototypes`.
 */
export const sharedPrototypes = useCall<SharedPrototype[]>({
  url: method('shared_prototypes'),
  immediate: false,
  initialData: [],
})

/**
 * Prototypes this user commented on or was mentioned in and neither owns nor edits.
 * They join the gallery's Shared tab.
 */
export const conversationPrototypes = useCall<SharedPrototype[]>({
  url: method('conversations'),
  immediate: false,
  initialData: [],
})

/**
 * Shared cards this person just removed, by prototype id, so the card and the tab counts drop at once instead of
 * after the server's answer. The server keeps the removal (`sketch/shared_list.py`). A name stays here until a read of
 * both lists no longer has it, so a failed or late read never flashes the card back; once it has left, a card that
 * something new brings back later shows again.
 */
export const removingShared = ref(new Set<string>())

function listedAsShared(name: string): boolean {
  return [...(sharedPrototypes.data ?? []), ...(conversationPrototypes.data ?? [])].some((row) => row.name === name)
}

// `data` only changes on a read that succeeded, so this never forgets a name on a failed one.
watch([() => sharedPrototypes.data, () => conversationPrototypes.data], () => {
  for (const name of removingShared.value) if (!listedAsShared(name)) removingShared.value.delete(name)
})

function reloadShared(): Promise<unknown> {
  return Promise.all([sharedPrototypes.reload(), conversationPrototypes.reload()])
}

/**
 * "Remove from Shared": hide this card from the person's All and Shared lists, with Undo on the toast. Access, comments
 * and the owner are untouched.
 */
export function removeFromShared(name: string): void {
  removingShared.value.add(name)
  const removed = sendRemoval(name)
  const toastId = toast.success('Removed from Shared', {
    duration: UNDO_TOAST_MS,
    action: { label: 'Undo', onClick: () => undoRemoval(name, removed) },
  })
  // A failed removal takes its success toast, and the Undo on it, away.
  void removed.then((ok) => ok || toast.dismiss(toastId))
}

/** True once the server kept the removal. On failure the card comes back. */
async function sendRemoval(name: string): Promise<boolean> {
  try {
    await call('sketch.api.remove_from_shared', { name })
  } catch (error) {
    removingShared.value.delete(name)
    toast.error(errorText(error))
    return false
  }
  void reloadShared()
  return true
}

async function undoRemoval(name: string, removed: Promise<boolean>): Promise<void> {
  // Restoring before the removal lands would let the removal win.
  if (!(await removed)) return
  try {
    await call('sketch.api.restore_to_shared', { name })
  } catch (error) {
    toast.error(`Couldn't undo. ${errorText(error)}`)
    return
  }
  await reloadShared()
  removingShared.value.delete(name)
}

/**
 * True once the boot session read has answered, either way.
 *
 * `App.vue` sets it. The top bar reads it to know whether `signedIn` is an
 * answer or an unfilled default, so it can draw the chrome the route implies
 * until the real one is known and never draw the wrong one twice.
 */
export const sessionSettled = ref(false)

/**
 * True once `get_session` has answered with a user.
 *
 * The public routes render for a Guest, so a screen cannot assume a session.
 * `session.error` is not the opposite of this: it stays set after a failed
 * read, and a Guest on /feed is not an error.
 */
export const signedIn = computed(() => Boolean(session.data?.user))

// POST, and `useCall` defaults to GET. The server is POST only: a GET needs no
// CSRF token, so any same-origin document could read this user's permanent MCP
// token with the session cookie (`sketch/api.py` `get_agent_token`).
//
// `initialData` keeps the connection card at full height while the token
// loads. Without it the card collapses and the page jumps (problem C7).
export const agentToken = useCall<AgentToken>({
  url: method('get_agent_token'),
  method: 'POST',
  immediate: false,
  initialData: { token: '', endpoint: '' },
})

/**
 * The agent apps that used this person's token, most recent first, named (`agentClients.ts`). The Agents panel's own
 * read wins once it has answered; until then the boot session's copy keeps the list and the sidebar count from
 * flashing empty.
 */
export const connectedAgents = computed(() => agentRows(agentToken.data?.agents ?? session.data?.agents ?? []))

/**
 * The cookie that carries the path a visitor asked for, across sign-in.
 *
 * The same name and the same rules as `AFTER_LOGIN_COOKIE` in
 * `sketch/www/sketch.py`. The server writes it for a Guest it bounces, this
 * file writes it for a Guest the SPA bounces, and `App.vue` reads it once at
 * boot.
 *
 * `/login?redirect-to=<path>` cannot do this job. Core resolves that value
 * against the Host header, and the tunnel rewrites the Host to
 * `sketch.localhost`, so the visitor comes back to a name no browser reaches.
 * The full reason is in `sketch/www/sketch.py`.
 */
export const AFTER_LOGIN_COOKIE = 'sketch_after_login'

/** How long the cookie lives, in seconds. The server uses the same number. */
const AFTER_LOGIN_MAX_AGE = 600

/**
 * True for a relative path that stays on this site.
 *
 * One leading slash, and no second one. `//evil.example/x` is a
 * scheme-relative URL and a browser reads it as another host. Some browsers
 * read a backslash as a slash, so `/\evil.example` is the same trap.
 *
 * Both sides check: the writer, so nothing unsafe is stored, and the reader,
 * because anyone can edit a cookie.
 */
export function isSafePath(path: string): boolean {
  return (
    path.startsWith('/') && !path.startsWith('//') && !path.startsWith('/\\')
  )
}

/**
 * Write a cookie the server reads too, for the whole site. SameSite=Lax lets it ride the top-level GET back from the
 * provider, and `secure` follows the page's scheme, the same rules as `_set_cookie` in `sketch/www/sketch.py`.
 */
function writeCookie(name: string, value: string, maxAge: number): void {
  const secure = window.location.protocol === 'https:' ? '; secure' : ''
  document.cookie = `${name}=${value}; path=/; max-age=${maxAge}; samesite=lax${secure}`
}

/** A cookie's raw value, still encoded, or undefined when the browser has none by that name. */
function readCookie(name: string): string | undefined {
  const prefix = `${name}=`
  const entry = document.cookie.split('; ').find((one) => one.startsWith(prefix))
  return entry?.slice(prefix.length)
}

/** Remember where to come back to after login. Stores nothing unsafe. */
export function rememberAfterLogin(path: string): void {
  if (!isSafePath(path)) return

  writeCookie(AFTER_LOGIN_COOKIE, encodeURIComponent(path), AFTER_LOGIN_MAX_AGE)
}

/**
 * Read the remembered path and clear the cookie. Returns '' when there is
 * none, or when the value is not a safe relative path.
 *
 * The cookie is cleared either way, so one abandoned sign-in never moves a
 * second visit.
 */
export function takeAfterLogin(): string {
  const raw = readCookie(AFTER_LOGIN_COOKIE)
  document.cookie = `${AFTER_LOGIN_COOKIE}=; path=/; max-age=0`
  if (raw === undefined) return ''

  let path = ''
  try {
    path = decodeURIComponent(raw)
  } catch {
    // A half-written or hand-edited cookie is not a path.
    return ''
  }

  return isSafePath(path) ? path : ''
}

/**
 * The session ended while the gallery was open (signed out in another tab, or
 * it expired). Every call after that is refused with the server's own words,
 * "...is not whitelisted", which mean nothing to a person. `watchSession`
 * notices it once, for every call, and App.vue shows "You're signed out." with
 * a Sign in button. Each screen's error text goes through `errorText`, so no
 * dialog shows the refusal underneath it.
 */
export const signedOut = ref(false)
export const SIGNED_OUT = "You're signed out."

/** Frappe sets `user_id` to Guest when a session ends; a signed-out browser may have none at all. */
const guestCookie = () => !/(?:^|;\s*)user_id=(?!Guest(?:;|$))[^;]+/.test(document.cookie)

/** Wraps `fetch` once, at boot: a refused API call from a browser whose session has ended marks it signed out. */
export function watchSession(): void {
  const original = window.fetch.bind(window)
  window.fetch = async (...args: Parameters<typeof fetch>) => {
    const res = await original(...args)
    const url = String(args[0] instanceof Request ? args[0].url : args[0])
    if ((res.status === 401 || res.status === 403) && url.includes('/api/') && session.data && guestCookie()) signedOut.value = true
    return res
  }
}

/** What to say when a call fails: "You're signed out." once the session is gone, else the server's message without its exception name. */
export function errorText(error: unknown): string {
  if (signedOut.value) return SIGNED_OUT
  // `call()` puts the URL and exception class in `.message`; the server's own words are in `.messages`.
  const messages = (error as { messages?: unknown })?.messages
  if (Array.isArray(messages) && typeof messages[0] === 'string' && messages[0]) return messages[0]
  return ((error as Error)?.message ?? '').replace(/^\w*(Error|Exception):\s*/, '') || 'Something went wrong. Try again.'
}

/**
 * Set when the browser leaves for the provider. A second sign-in inside the window goes to /login instead, so a
 * provider that sends the visitor back still signed out cannot loop: GitHub approves an app it knows without a click.
 * The same name and window as `SIGN_IN_TRIED_COOKIE` in `sketch/www/sketch.py`, which clears it once signed in.
 */
const SIGN_IN_TRIED_COOKIE = 'sketch_sign_in_tried'
const SIGN_IN_TRIED_MAX_AGE = 60

/**
 * The server hands out the provider's address, because it carries a single-use state token (`sketch.api.sign_in_url`).
 */
const signInUrl = useCall<string | null, { place?: SignInPlace }>({
  url: method('sign_in_url'),
  method: 'POST',
  immediate: false,
})

/**
 * Which button was pressed. The server counts the press with it (`sign_in_clicked`, `sketch.visits.SIGN_IN_PLACES`)
 * before the browser leaves, so a person who gives up on GitHub's page still shows in Reports. No place: not a press,
 * e.g. a private page opened signed out.
 */
export type SignInPlace = 'feed_hero' | 'top_bar' | 'signed_out'


/**
 * Sign a visitor in and bring them back to where they were: every Sign in button, the feed's "Continue with GitHub",
 * and a private page opened signed out.
 *
 * The provider's own page when the site has exactly one, else /login, which lists what there is. A failed read is not
 * an error to show: /login is the same way in, one page longer.
 */
export async function goToLogin(place?: SignInPlace): Promise<void> {
  rememberAfterLogin(window.location.pathname + window.location.search)
  window.location.href = await signInLocation(typeof place === 'string' ? place : undefined)
}

/**
 * The answer a sign-in still waiting on the server will get. A second click shares it: `signInUrl` aborts the request
 * already in flight when it runs again, so the first click would come back empty and go to /login while the second
 * went to the provider.
 */
let pendingSignIn: Promise<string> | null = null

function signInLocation(place?: SignInPlace): Promise<string> {
  pendingSignIn ??= findSignInLocation(place).finally(() => {
    pendingSignIn = null
  })
  return pendingSignIn
}

async function findSignInLocation(place?: SignInPlace): Promise<string> {
  // A press is asked about even when the loop guard decides, so it is counted either way.
  const tried = readCookie(SIGN_IN_TRIED_COOKIE) !== undefined
  if (tried && !place) return '/login'

  const url = await signInUrl.submit(place ? { place } : {}).catch(() => null)
  if (tried || signInUrl.error || typeof url !== 'string' || !url) return '/login'

  writeCookie(SIGN_IN_TRIED_COOKIE, '1', SIGN_IN_TRIED_MAX_AGE)
  return url
}

/**
 * End the session, then send the browser to the public feed, which carries the way back in.
 *
 * `logout` is POST only, so `call` is the right door: it posts, and it adds
 * the CSRF token that `sketch/www/sketch.py` puts on `window`. The path comes
 * from the session, never from a literal here.
 *
 * A silent failure would leave the user signed in on the public feed, so the
 * browser only moves after the server answers. On an error the user stays put
 * and reads a toast.
 */
export async function logout(): Promise<void> {
  const url = session.data?.logout_url
  if (url) {
    try {
      await call(url)
    } catch {
      toast.error('Could not sign out. Try again.')
      return
    }
  }
  window.location.href = '/feed'
}

/**
 * Save a file the server sends, under the name given.
 *
 * `fetch`, not a link and not `window.open`. A download that fails has to say
 * so: an `<a href>` to a whitelisted method answers a JSON error page, and
 * the user reads a traceback in a stray tab instead of a message. Here the
 * failure is an exception the caller reports.
 *
 * Rejects on any answer that is not 200, and on a network error. The caller
 * shows the message.
 */
export async function downloadFile(url: string, filename: string): Promise<void> {
  const response = await fetch(url, { credentials: 'same-origin' })
  if (!response.ok) throw new Error(`The server answered ${response.status}.`)

  const objectUrl = URL.createObjectURL(await response.blob())
  const anchor = document.createElement('a')
  anchor.href = objectUrl
  anchor.download = filename
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  // Not in this task. The click only starts the download; the browser reads
  // the blob after the handler returns, and a revoke before that cancels it.
  setTimeout(() => URL.revokeObjectURL(objectUrl), 1000)
}

/**
 * Take one Prototype's whole tree away as one zip.
 *
 * Both cards call this: the gallery card names a slug and means its own, the
 * feed card names a username too and means somebody else's public one. The
 * server reads the same pair (`sketch.api.export_prototype`).
 *
 * The server names the file as well, and both name it after the slug, because
 * that is the one part of a Prototype that never changes.
 *
 * The toast reports the name to look for. A browser can hide its download
 * shelf, and then nothing else on screen says the file arrived. Nothing is
 * thrown: the caller's only job is its own busy flag.
 */
export async function downloadPrototypeZip(slug: string, username = ''): Promise<void> {
  const filename = `${slug}.zip`
  const query = new URLSearchParams({ slug })
  if (username) query.set('username', username)

  try {
    await downloadFile(`${method('export_prototype')}?${query}`, filename)
    toast.success(`Downloaded ${filename}`)
  } catch (error) {
    toast.error(`Could not export. ${(error as Error).message}`)
  }
}

/**
 * The textarea fallback for a browser with no async clipboard.
 *
 * `execCommand('copy')` returns false instead of throwing when the write is
 * refused, so the boolean is the only failure signal there is. The field is
 * removed in `finally`: an exception used to leave an invisible textarea in
 * the DOM, and every later copy added another one.
 */
function copyWithTextarea(text: string): boolean {
  const field = document.createElement('textarea')
  field.value = text
  field.style.position = 'fixed'
  field.style.opacity = '0'
  document.body.appendChild(field)
  try {
    field.select()
    return document.execCommand('copy')
  } finally {
    document.body.removeChild(field)
  }
}

/**
 * Put text on the clipboard. Falls back to a hidden textarea on http.
 *
 * Rejects when the text did not reach the clipboard, after showing the text
 * so the user can select it by hand. A silent failure was worse than no copy
 * at all: the user believed the token was on the clipboard, pasted whatever
 * was there before into an agent config, and blamed the token.
 *
 * `navigator.clipboard.writeText` rejects on a denied permission, on a
 * document that is not focused, and on any page the browser does not treat as
 * a secure context. None of that is visible to the caller otherwise.
 *
 * The rejection is the contract, not a leak: every caller awaits this and
 * then reports success, so swallowing the error would put a green "Copied"
 * toast next to the red one. `toast` de-duplicates on `id`, so a burst of
 * failed copies replaces one message instead of stacking (DESIGN.md >
 * Toasts).
 */
export async function copyText(text: string): Promise<void> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text)
      return
    }
    if (!copyWithTextarea(text)) throw new Error('execCommand("copy") was refused')
  } catch (error) {
    toast.error(`Could not copy. Select this and copy it by hand: ${text}`, {
      id: 'copy-text',
    })
    throw error
  }
}
