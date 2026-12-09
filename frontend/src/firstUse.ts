/**
 * The gallery's first use: until the first prototype is open, My prototypes is a short guided column instead of a
 * grid (`FirstUseConnect.vue`).
 *
 * - Not connected: no agent has reached /mcp. The connect card.
 * - Waiting: "Copy prompt" was clicked and still no agent. The card, and a waiting line under it.
 * - Connected, nothing built: no step. The gallery's ordinary empty state, "Create your first prototype".
 * - Building: the only prototype is still being written. Either the agent made it over MCP and has not committed yet
 *   (`committed` false), or this person is watching their first one and the agent has written since its last commit.
 *   Either only while the agent wrote in the last half hour (`building`), so a build it abandoned does not spin forever.
 * - Arrival: the first prototype the person watched being built is committed. Its card with Open, until it is opened
 *   or removed.
 *
 * Arrival needs to know that this person watched the build, and that they have not opened it yet. The server keeps
 * neither, so the browser does, per user: "watching" from the first Not connected, Waiting or Building step, "done"
 * once Open was clicked, once the gallery holds more than that one prototype, or once the person made one by hand with
 * New prototype (`madeByHand`): that one was not built by the agent. The connected empty state does not start the
 * watch either. Without the mark a person who has had one prototype for weeks would be greeted as new.
 */
import { computed, ref, watch, type Ref } from 'vue'
import type { ConnectStep, Prototype } from './types'

export type FirstUseStep = 'Not connected' | ConnectStep

type Mark = 'watching' | 'done'

export interface FirstUseInput {
  /** The person's own prototypes. */
  items: Ref<Prototype[]>
  /** How many prototypes are shared with them. */
  sharedCount: Ref<number>
  /** An agent has reached /mcp, or they have a prototype of their own. */
  connected: Ref<boolean>
  /** True until the first list lands. */
  firstLoad: Ref<boolean>
  /** True from "Copy prompt" until the agent arrives. */
  waiting: Ref<boolean>
  /** The signed-in user, which keys the mark. */
  user: Ref<string>
}

function readMark(key: string): Mark | null {
  try {
    const value = window.localStorage.getItem(key)
    return value === 'watching' || value === 'done' ? value : null
  } catch {
    return null
  }
}

function writeMark(key: string, value: Mark): void {
  try {
    window.localStorage.setItem(key, value)
  } catch {
    // A blocked store only means the arrival may not show again after a reload.
  }
}

export function useFirstUse({ items, sharedCount, connected, firstLoad, waiting, user }: FirstUseInput) {
  const markKey = computed(() => `sketch-first-use:${user.value}`)
  const mark = ref<Mark | null>(null)
  watch(markKey, (key) => (mark.value = readMark(key)), { immediate: true })

  function setMark(value: Mark): void {
    mark.value = value
    writeMark(markKey.value, value)
  }

  const empty = computed(() => !items.value.length && !sharedCount.value)

  /** The person's only prototype, while nothing is shared with them. */
  const only = computed(() => (items.value.length === 1 && !sharedCount.value ? items.value[0] : null))

  const step = computed<FirstUseStep | null>(() => {
    // Until the session says who this is, the mark cannot be read, and a step now would write it under no user.
    if (firstLoad.value || !user.value) return null
    if (empty.value) return connected.value ? null : waiting.value ? 'Waiting' : 'Not connected'
    const first = only.value
    if (!first) return null
    if (first.building && (!first.committed || mark.value === 'watching')) return 'Building'
    return mark.value === 'watching' ? 'Arrival' : null
  })

  /** The connect card is on screen: the only time the page may read the token, because reading it mints one. */
  const cardShown = computed(() => step.value === 'Not connected' || step.value === 'Waiting')

  watch(
    () => step.value === 'Not connected' || step.value === 'Waiting' || step.value === 'Building',
    (watching) => {
      if (watching && !mark.value) setMark('watching')
    },
    { immediate: true },
  )

  // More than the one prototype: the first one is no longer an arrival, so a later delete must not bring it back.
  watch(
    () => !firstLoad.value && items.value.length + sharedCount.value > 1,
    (more) => {
      if (more && mark.value === 'watching') setMark('done')
    },
    { immediate: true },
  )

  /** Open the first prototype in a new tab, like every other way into the Viewer, and end the arrival. */
  function open(): void {
    const first = only.value
    if (!first) return
    setMark('done')
    window.open(first.viewer_path, '_blank', 'noopener')
  }

  /** A prototype made with New prototype is the person's own work, not an arrival. */
  function madeByHand(): void {
    if (mark.value !== 'done') setMark('done')
  }

  return { step, only, cardShown, open, madeByHand }
}
