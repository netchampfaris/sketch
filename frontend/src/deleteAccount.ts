/**
 * The words of the Delete account dialog, from the counts `sketch.api.delete_account_preview` returns.
 *
 * Pure, so `deleteAccount.test.ts` reads every case without a browser.
 */
import type { DeleteAccountPreview } from './types'

export const CANT_UNDO = "This can't be undone."

/** The sentences the dialog shows, in order. A sentence whose count is 0 is left out. */
export function deleteAccountLines(preview: DeleteAccountPreview): string[] {
  const lines = [whatGoes(preview)]
  if (preview.comments_elsewhere > 0 || preview.adopted_variants_elsewhere > 0) {
    lines.push("Your comments and adopted variants on other people's prototypes stay, shown as Deleted user.")
  }
  lines.push(CANT_UNDO)
  return lines
}

/** True when what was typed is the username, with or without its @. The server takes the same two. */
export function confirms(typed: string, username: string): boolean {
  return Boolean(username) && (typed === username || typed === `@${username}`)
}

function whatGoes(preview: DeleteAccountPreview): string {
  if (preview.prototypes <= 0) return 'This deletes your account and token.'

  const shared =
    preview.shared_prototypes > 0
      ? `, including ${count(preview.shared_prototypes)} shared with ${plural(preview.shared_people, 'person', 'people')}`
      : ''
  return `This deletes your ${plural(preview.prototypes, 'prototype', 'prototypes')}${shared}, and your token.`
}

function plural(n: number, one: string, many: string): string {
  return `${count(n)} ${n === 1 ? one : many}`
}

function count(n: number): string {
  return n.toLocaleString('en-US')
}
