/**
 * A toast that survives one full page load: set before the browser leaves, shown once by `App.vue` on the next boot.
 *
 * Deleting an account ends the session, so the next page has to be a real load, and a toast raised before it would
 * vanish with the old page.
 */
import { toast } from 'frappe-ui'

const KEY = 'sketch_flash'

export function flashAfterReload(message: string): void {
  try {
    sessionStorage.setItem(KEY, message)
  } catch {
    // Storage off: the page still changes, without the toast.
  }
}

export function showFlash(): void {
  let message: string | null = null
  try {
    message = sessionStorage.getItem(KEY)
    sessionStorage.removeItem(KEY)
  } catch {
    return
  }
  if (message) toast.success(message)
}
