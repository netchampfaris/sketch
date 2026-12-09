import { computed, onBeforeUnmount, reactive, ref, watch, type Ref } from 'vue'
import { hasContent, newBrief, promptParts, promptText } from './newPrompt'
import { copyText } from './store'

/**
 * The New prototype dialog's brief, Copy, and where focus lands.
 * `begin` runs each time the dialog opens. `pasted` is the hint after a copy.
 */
export function useNewPrompt(open: Ref<boolean>, begin: () => void, pasted: string) {
  const brief = reactive(newBrief())
  const root = ref<HTMLElement | null>(null)
  const copied = ref(false)
  const justCopied = ref(false)
  let timer: number | undefined
  let focusTimer: number | undefined

  const ready = computed(() => hasContent(brief))
  const text = computed(() => promptText(promptParts(brief)))
  const hint = computed(() => (ready.value && copied.value ? pasted : ''))

  async function copy(): Promise<void> {
    if (!ready.value) return
    try {
      await copyText(text.value)
    } catch {
      // `copyText` has already shown the text to copy by hand.
      return
    }
    copied.value = true
    justCopied.value = true
    window.clearTimeout(timer)
    timer = window.setTimeout(() => (justCopied.value = false), 2000)
  }

  /** Focus lands on the element marked data-first, never on Close. */
  function focusFirst(): void {
    window.clearTimeout(focusTimer)
    focusTimer = window.setTimeout(() => {
      // data-first sits on the field, or on a wrapper around it. data-first="self" keeps focus on the marked element.
      const marked = root.value?.querySelector<HTMLElement>('[data-first]')
      const field = marked?.dataset.first === 'self' ? null : marked?.querySelector<HTMLElement>('textarea, input')
      ;(field ?? marked)?.focus({ preventScroll: true })
    }, 250)
  }

  function reset(): void {
    Object.assign(brief, newBrief())
    copied.value = false
    justCopied.value = false
    begin()
    focusFirst()
  }

  watch(open, (isOpen) => isOpen && reset(), { immediate: true })
  watch(text, () => (copied.value = false))

  onBeforeUnmount(() => {
    window.clearTimeout(timer)
    window.clearTimeout(focusTimer)
  })

  return { brief, root, ready, text, hint, justCopied, copy, focusFirst }
}
