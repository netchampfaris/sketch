// Browser copy of frappe-ui/tailwind/preset.js.
// Two changes only:
//  - lucideIconsPlugin reads SVG files with node:fs, so it is replaced by
//    iconPackBrowser, which reads the same icons from a bundled JSON map
//  - no `content`; the runtime feeds classes through a virtual file
import themePlugin from 'FUI/tailwind/plugin.js'
import forms from '@tailwindcss/forms'
import typography from '@tailwindcss/typography'
import lucide from './shims/iconPackBrowser.js'
// The preset's own spacing scale: half steps 0.5–19.5 and whole steps 1–128.
import { spacing } from 'FUI/tailwind/tokens.js'

export default {
  darkMode: ['selector', '[data-theme="dark"]'],
  theme: { extend: { spacing } },
  safelist: ['prose', 'prose-v3'],
  plugins: [forms, typography, themePlugin, lucide],
}
