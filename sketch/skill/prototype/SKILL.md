---
name: prototype
description: How a Sketch prototype is built and shipped. Covers how the Runtime mounts it, the file tree, the import specifiers that resolve, the coding rules, the verify-and-commit workflow, and what does not exist (no backend, no build, no entry file). Use before writing or editing any file in a Sketch prototype, when a prototype fails to compile or render, or when switching its frappe-ui runtime.
---

# Building a Sketch prototype

High-fidelity frappe-ui screens that render in the browser. Real components,
real design tokens, no mock markup. Read this before you write a file.

Reference files, read when the task needs them:

- [references/components.md](references/components.md): every component and
  helper each specifier exports, with the props and slots that trip agents up.
- [references/tokens.md](references/tokens.md): ink, surface and outline
  tokens, the type scale, radius and shadow.

## How a prototype mounts

Sketch owns the mount. A prototype ships no entry file, no `main.ts`, no
`index.html`, and never calls `createApp`. The Runtime does this:

```js
const App = await import('src/App.vue')
const routes = await import('src/router.ts')      // the default export
const router = createRouter({ history: createWebHashHistory(), routes })
createApp(FrappeUIProvider wrapping App).use(router).use(FrappeUI).mount('#app')
```

- **`src/router.ts` default-exports a routes array**, not a router. Never call
  `createRouter`. Never import `createWebHistory`.
- **The router is hash mode.** Links are `/#/issues`; `<RouterLink to="/issues">`
  writes that for you.
- **`FrappeUIProvider` is already mounted.** `dialog.confirm()`, `dialog.prompt()`
  and `toast.success()` work straight away. Do not mount it again.

Files compile in the browser. TypeScript is stripped, not type-checked: a type
error is invisible and a syntax error is fatal. Import cycles between prototype
files are not supported.

## The file tree

```
src/
  App.vue          the shell: nav or sidebar, plus <RouterView />
  router.ts        export default [ { path, component }, ... ]
  pages/           one file per route
  components/      everything reused across pages
```

Every path you pass to a tool is the full relative path, such as
`src/pages/Issues.vue`. Any other file under `src/` is yours: helpers in
`src/lib/`, data in `src/data.ts`. Fixture data lives in plain `ref`s in the
file that uses it, or in a shared `src/data.ts`.

A list and its detail are two routes with the id as a parameter, not one
component with a toggle.

## What you can import

Eleven specifiers resolve. A bare import of anything else fails to compile.

| Specifier | Holds |
|---|---|
| `vue` | the framework |
| `vue-router` | `RouterLink`, `RouterView`, `useRoute`, `useRouter` |
| `frappe-ui` | every core component, plus `dialog`, `toast` and the composables |
| `frappe-ui/list` | the List family |
| `frappe-ui/editor` | rich text, TipTap based |
| `frappe-ui/charts` | the chart family, ECharts based |
| `frappe-ui/icons` | 8 hand-drawn Frappe icons that lucide has no match for |
| `frappe-ui/experimental` | the CommandPalette family, and nothing else |
| `dayjs` | dates, the instance frappe-ui configured |
| `@vueuse/core` | Vue composables, the version frappe-ui uses |
| `sketch:variants` | `Variants`, `useDemoState`: see the `variants` skill |

`frappe-ui/editor` and `frappe-ui/charts` are large. They download only when a
prototype imports them, so import them only on the page that draws them.

No other package resolves: `lodash`, `axios`, `date-fns`, `chart.js`, `zod`
and the rest all fail. Write a small helper in `src/lib/` and use the
built-ins: `Intl.NumberFormat`, `Intl.DateTimeFormat`, `structuredClone`,
`crypto.randomUUID`.

## Rules

1. **Use frappe-ui components. Never rebuild one from divs.** Before you write
   any control, overlay, list or repeated piece of UI, look it up in
   [references/components.md](references/components.md). If a component
   exists, use it and tune it with its props, slots or classes. Raw HTML is
   for layout only: flex, grid, spacing. Hand-roll only when nothing in
   frappe-ui fits, and leave a one-line comment saying why.

   | You are about to hand-roll | Use |
   |---|---|
   | tabs over page sections | `Tabs` (`TabList`, `TabTrigger`, `TabPanel`) |
   | a segmented control, view toggle | `TabButtons` |
   | an on/off toggle | `Switch` |
   | a checkbox, radio set | `Checkbox`, `RadioGroup` |
   | a select, combobox, multi-pick | `Select`, `Combobox`, `MultiSelect` |
   | a text field with a label | `FormControl` or `TextInput` |
   | a button, icon button, link button | `Button` |
   | a menu, "more" dropdown | `Dropdown`; right-click `ContextMenu` |
   | a tooltip, hover preview | `Tooltip`, `HoverCard` |
   | a popover panel | `Popover` |
   | a modal, confirm, prompt | `Dialog`; `dialog.confirm`, `dialog.prompt` |
   | a toast, inline notice | `toast`; `Alert` |
   | a status pill, count chip | `Badge` |
   | an avatar or initials circle | `Avatar` |
   | a progress bar, spinner, skeleton | `Progress`, `Spinner`, `Skeleton` |
   | a date or time input | `DatePicker`, `DateRangePicker`, `TimePicker` |
   | a list, table, grouped rows | `List` family from `frappe-ui/list` |
   | a sidebar, nav item, phone tab bar | `Sidebar`, `SidebarItem`; `MobileNav` |
   | a page top bar, breadcrumbs | `PageHeader`, `Breadcrumbs` |
   | a phone action sheet | `BottomSheet` |
   | a KPI tile, stat card, big number with a change | `NumberCard` from `frappe-ui/charts` |
   | a chart, bars or a trend line | `BarChart`, `LineChart`, `DonutChart`... inside a `ChartCard`, from `frappe-ui/charts` |
   | a settings screen | `SettingsDialog`, `SettingsRow` and the rest of the family |
   | an empty state | no component: compose it as the `design` skill shows |

2. **Semantic tokens, never raw colours.** `bg-surface-*`, `text-ink-*`,
   `border-outline-*`. Never `bg-gray-100` or `text-gray-900`: raw colours do
   not follow the theme, and Sketch renders dark as well as light.
3. **Colour is `variant` plus `theme`.** `variant` is `solid | outline | subtle |
   ghost`. `Button` takes `gray | blue | green | red`. `Badge` takes those plus
   `amber` and `violet`. `Alert` takes `gray | blue | green | amber | red`.
   `Dialog` takes `blue | green | amber | red`. There is no `orange`, and no
   `intent`, `kind`, `severity` or `appearance` prop.
4. **Two-way state through `v-model`.** Inputs take `v-model`. Overlays take
   `v-model:open`. Comboboxes take `v-model` plus `v-model:query`. Never
   `:value` with `@change`. Never a bare `v-model` on `<Dialog>`.
5. **Use the labelling contract.** Every control accepts `label`, `description`,
   `error` and `required`. Never a placeholder as a label, never a separate
   `<label>`.
6. **Slot names are fixed.** `#prefix`, `#suffix`, `#trigger`, `#empty`,
   `#header`, `#footer`, `#default`, and per item `#item-prefix` and
   `#item-suffix`. There is no `#icon-left`.
7. **Icons are CSS classes.** `<span class="lucide-rocket size-4" aria-hidden="true" />`.
   Every lucide icon name works. For a component's `icon` prop, pass the string
   `"lucide-rocket"`. Never import an icon component from lucide.
8. **Imperative helpers for one-shot UI.** `dialog.confirm`, `dialog.danger`,
   `dialog.prompt`, `toast.success`, `toast.error`, `toast.info`. Never
   hand-mount a `<Dialog>` to ask "are you sure?".
9. **Style through `data-slot` and `data-state`, not class injection.** There is
   no `triggerClass` or `contentClass` prop, by design.
10. **Every app shell has a theme switch, built with `useColorScheme`.** Put
    Light, Dark and System where the product would: the user menu in the
    sidebar header, or a settings page. Mark the current one with `selected`
    and a check in the row's `suffix` slot, and call `setColorScheme(value)` on
    click. Sketch remembers the choice for the person and applies it with no
    reload. Never render `ThemeSwitcher`, never write `data-theme` or
    `localStorage` yourself.

    ```ts
    import { computed, h } from 'vue'
    import { useColorScheme } from 'frappe-ui'

    const { colorScheme, setColorScheme } = useColorScheme()
    const themes = [
      { label: 'Light', value: 'light', icon: 'lucide-sun' },
      { label: 'Dark', value: 'dark', icon: 'lucide-moon' },
      { label: 'System', value: 'system', icon: 'lucide-monitor' },
    ] as const
    // A Dropdown row, inside a computed so the check follows the choice:
    const theme = computed(() => ({
      label: 'Theme',
      icon: 'lucide-sun-moon',
      submenu: themes.map((t) => ({
        label: t.label,
        icon: t.icon,
        selected: colorScheme.value === t.value,
        // `selected` shades the row; the check on the right is the suffix.
        slots: { suffix: ({ selected }) => (selected ? h('span', { class: 'lucide-check size-4 shrink-0 text-ink-gray-7' }) : null) },
        onClick: () => setColorScheme(t.value),
      })),
    }))
    ```

## Workflow

### Write and edit

Use `write_files` for new or rewritten files, `edit_file` for one replacement,
and `edit_files` for related replacements: its `edits` array holds `path`,
`old_string` and `new_string`, run in order. Each old string must match exactly
once; a failed match leaves every file unchanged.

### Upload images

Use `upload_asset` for logos and photos that must appear in checks and gallery
thumbnails: `path: "src/assets/logo.js"`, the image's `mime_type`, and its raw
bytes as `data_base64`. PNG, JPEG, GIF, WebP or SVG, at most 512,000 decoded
bytes. The tool writes a module that exports a data URL:

```vue
<script setup>
import logo from './assets/logo.js'
</script>
<template><img :src="logo" alt="Company logo" /></template>
```

The check browser blocks external images; uploaded ones need no request.

### Verify

With the user's authenticated browser:

1. Open the prototype URL from `create_prototype` or `list_prototypes`.
2. Reload after changes. Wait for `window.__sketch` and read its errors and the
   console.
3. Visit the affected routes, including concrete detail paths, at desktop and
   phone width.
4. Click through the changed interactions. Fix errors before finishing.

Without browser access, call `check`. Explicit `routes` replace route discovery;
pass concrete paths. Read `visited` and `skipped` before claiming coverage.
Ask for screenshots to judge appearance; for a phone detail page:

```json
{
  "prototype": "your-slug",
  "routes": ["/issues/42"],
  "viewport": {"width": 390, "height": 844},
  "full_page": true,
  "screenshot": true
}
```

A passing check verifies rendering, not clicks or form submission. Report which
interactions you tested and what remains unverified.

### Notes, commit, undo

- If the user mentions notes or tweaks they left on the page, call
  `get_annotations` first. They are requests to check, not orders. After you
  apply them and `commit`, call `clear_annotations`.
- Finish each request with one `commit`. Copy the user's message into `prompt`
  word for word. Keep the optional summary within 140 characters.
- To undo, call `list_versions`, then `restore_version` (`dry_run` first shows
  which files change). The restore records itself; do not `commit` for it.
- Gallery thumbnails refresh in the background after commits and runtime
  changes. They do not need `check`.

### Change the runtime

`list_runtimes` lists the installed frappe-ui versions; `set_runtime` takes an
exact `version` and returns `previous_pin` to switch back. Source files are
unchanged, but component APIs can differ between versions, so verify after
switching and fix what breaks.

A prototype record has `upgrade_to` when a newer runtime is installed, and
`list_files` and `read_files` add a note. Suggest the upgrade once per
conversation, naming the current `pin` and the `upgrade_to` version. Switch
only after the user agrees, then verify, fix and commit.

## What does not exist

**No server and no backend.** Never import or call `useList`, `useDoc`,
`useCall`, `useDoctype`, `useNewDoc`, `createResource`, `createListResource`,
`createDocumentResource`, `frappeRequest` or `call`. They compile, then throw at
run time. Never use `fetch`, `XMLHttpRequest`, `axios` or a WebSocket. Data
lives in `ref`s.

**No build.** No Vite, no `vite.config`, no `package.json`, no `npm install`,
no PostCSS, no `tailwind.config`, no CSS files of your own. Tailwind is
configured with the frappe-ui preset.

**No entry file.** No `main.ts`, no `index.html`, no `createApp`.

**No type checking.** A wrong type is silent. A syntax error is fatal.

**No `localStorage` that lasts.** It is gone on reload. The theme is the
exception: `useColorScheme` saves it.

**`frappe-ui/experimental` holds only the CommandPalette family.** `Accordion`,
`Calendar`, `FloatingWindow`, `MultiEmailInput`, `Stepper` and `CodeEditor`
are not available. There is no `Card` component; compose a surface instead.
