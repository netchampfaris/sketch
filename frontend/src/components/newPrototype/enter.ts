/** Enter in a text field of the flow: goes on, unless it only finishes a word being composed (IME), which is not an answer. */
export function enter(event: KeyboardEvent, then: () => void): void {
  if (event.isComposing) return
  event.preventDefault()
  then()
}
