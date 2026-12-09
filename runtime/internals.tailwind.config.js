// Layer 1: precompile the CSS for frappe-ui's own components, so a Prototype
// renders styled at first paint without waiting on the browser engine.
// Full preset here, lucide icon plugin included (it runs in node).
//
// boot.js is scanned too: its status screen (empty, building, needs a fix) is
// drawn before, or instead of, any Prototype, so layer 2 never runs for it and
// every utility on its markup has to be here.
import preset from 'frappe-ui/tailwind'
import { content } from 'frappe-ui/tailwind'
import { fileURLToPath } from 'node:url'

export default {
  presets: [preset],
  content: [...content, fileURLToPath(new URL('./viewer/boot.js', import.meta.url))],
}
