/** Enter in a text field (the new-prototype flow, the Settings name): acts, unless it only finishes a word being composed (IME), which is not an answer. */
export function enter(event: KeyboardEvent, then: () => void): void {
  if (event.isComposing) return
  event.preventDefault()
  then()
}
