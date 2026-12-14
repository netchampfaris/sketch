import type { Directive } from 'vue'

const stops = new WeakMap<HTMLElement, () => void>()

/**
 * Marks an element as clicked with a pointer, so a focus ring that returns to it by itself
 * (a menu closing, a dialog closing) stays hidden. Any key press clears the mark, so keyboard focus still gets its ring.
 * The rule that hides the ring is `[data-pointer]:focus-visible` in `style.css`.
 */
export const vPointerFocus: Directive<HTMLElement> = {
  mounted(el) {
    const mark = (): void => el.setAttribute('data-pointer', '')
    const clear = (): void => el.removeAttribute('data-pointer')
    el.addEventListener('pointerdown', mark)
    document.addEventListener('keydown', clear, true)
    stops.set(el, () => {
      el.removeEventListener('pointerdown', mark)
      document.removeEventListener('keydown', clear, true)
    })
  },
  beforeUnmount(el) {
    stops.get(el)?.()
    stops.delete(el)
  },
}
