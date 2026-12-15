/**
 * The value of a person's row in the feed's "Created by" picker.
 *
 * The Combobox's search matches an option's label or its value, and the label is the name the button shows. So the
 * value carries what else a person is found by: their username, then their GitHub login after an "@", as
 * `ana @alima-dev`. Typing "alima" or "@alima" finds them; many people share a name. A username is `[a-z0-9-]`, so
 * it never holds the space, and `usernameOf` reads it back.
 */
export interface PickerOwner {
  username: string
  github?: string | null
}

export function pickerValueOf(owner: PickerOwner): string {
  return owner.github ? `${owner.username} @${owner.github}` : owner.username
}

export function usernameOf(value: string): string {
  return value.split(' ')[0]
}
