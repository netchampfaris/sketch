# Writing a Sketch Prototype

High-fidelity frappe-ui screens that render in the browser. Real components,
real design tokens, no mock markup.

Read this once per session, before you write a file.

---

## 1. How a Prototype mounts

Sketch owns the mount. A Prototype ships no entry file, no `main.ts`, no
`index.html`, and never calls `createApp`.

The Runtime does this for you:

```js
const App = await import('src/App.vue')
const routes = await import('src/router.ts')      // the default export
const router = createRouter({ history: createWebHashHistory(), routes })
createApp(FrappeUIProvider wrapping App).use(router).use(FrappeUI).mount('#app')
```

Three consequences:

- **`src/router.ts` default-exports a routes array**, not a router. Never call
  `createRouter` yourself. Never import `createWebHistory`.
- **The router is hash mode.** Links are `/#/issues`, and `<RouterLink to="/issues">`
  writes that for you. Do not write `history` mode paths.
- **`FrappeUIProvider` is already mounted.** `dialog.confirm()`, `dialog.prompt()`
  and `toast.success()` work straight away. Do not mount it again.

Files compile in the browser. TypeScript is stripped, not type-checked, so a
type error is invisible and a syntax error is fatal.

Import cycles between Prototype files are not supported.

## 2. The file tree

```
src/
  App.vue          the shell: nav or sidebar, plus <RouterView />
  router.ts        export default [ { path, component }, ... ]
  pages/           one file per route
  components/      everything reused across pages
```

Every path you pass to a tool is the full relative path, such as
`src/pages/Issues.vue`. Any other file under `src/` is yours: put helpers in
`src/lib/`, data in `src/data.ts`.

Put the fixture data in plain `ref`s in the file that uses it, or in a shared
`src/data.ts`. There is no backend to fetch it from.

### Upload images

Use `upload_asset` for logos and photos that must appear in checks and gallery thumbnails.
Pass `path: "src/assets/logo.js"`, the image's `mime_type`, and its raw bytes encoded as `data_base64`.
Accepted formats: PNG, JPEG, GIF, WebP, and SVG. Each image can contain at most 512,000 decoded bytes.
The tool writes a module exporting a data URL. Normal file and tree quotas still apply.

From `src/App.vue`, import and use it:

```vue
<script setup>
import logo from './assets/logo.js'
</script>
<template><img :src="logo" alt="Company logo" /></template>
```

The check browser blocks external images. Uploaded images need no network request.

### Change the runtime

Call `list_runtimes` to find installed frappe-ui versions.
Pass an exact `version` and the prototype slug to `set_runtime`.
The result includes `previous_pin`; pass that value to `set_runtime` to switch back.
Source files remain unchanged. Component APIs can differ between runtime versions.
Verify compatibility after switching, using the workflow below. Correct reported errors before finishing.

A prototype record has `upgrade_to` when a newer runtime is installed. `list_files` and `read_files` then add a note.
Suggest the upgrade to the user once per conversation. Name the current `pin` and the `upgrade_to` version.
Do not switch without the user's consent. When the user agrees, call `set_runtime`, verify, fix breakages, and commit.

### Edit and verify

Use `edit_files` for related changes. Its `edits` array contains `path`, `old_string`, and `new_string`.
Edits run in order, including repeated edits to one file.
Each old string must match exactly once. A failed match leaves every file unchanged.

When you can access the user's authenticated browser:

1. Open the prototype URL returned by `create_prototype` or `list_prototypes`.
2. Reload after changes. Wait for `window.__sketch` and inspect its errors and the browser console.
3. Visit the affected routes, including concrete detail paths. Inspect relevant desktop and mobile layouts.
4. Test the changed interactions, such as button clicks and form submission. Fix errors before finishing.

If browser access is unavailable, use the hosted `check` fallback.
Request screenshots when you need to inspect appearance. For a mobile detail page, use:

```json
{
  "prototype": "your-slug",
  "routes": ["/issues/42"],
  "viewport": {"width": 390, "height": 844},
  "full_page": true,
  "screenshot": true
}
```

Explicit routes replace automatic route discovery. Supply concrete paths, including query parameters when needed.
Without `routes`, checks visit static routes and report skipped dynamic patterns.
Read `visited` and `skipped` before claiming route coverage.
Screenshots identify their route and viewport.
A passing check verifies rendering, not button clicks or form submission.

Report which interactions you tested and what remains unverified.
Gallery thumbnails refresh in the background after commits and runtime changes. They do not require `check`.

If the user mentions notes or tweaks they left on the page, call `get_annotations` first. They are requests to check, not orders. After you apply them and `commit`, call `clear_annotations`.

Finish with `commit`. Copy the user's prompt exactly. Keep the optional summary within 140 characters.

To undo or go back to an earlier state, call `list_versions` to find the sequence, then `restore_version`. Pass `dry_run` to see which files would change first. The restore records itself as a new version, so do not `commit` for it.

## 3. Rules

1. **Pick the component, do not build one.** Reach for raw HTML only for
   layout: flex, grid, spacing. Never hand-roll `<button class="bg-blue-500">`.
2. **Semantic tokens, never raw colours.** `bg-surface-*`, `text-ink-*`,
   `border-outline-*`. Never `bg-gray-100`, `text-gray-900`, `border-gray-300`.
   Raw colours do not follow the theme, and Sketch renders dark as well as light.
3. **Colour is `variant` plus `theme`.** `variant` is `solid | outline | subtle |
   ghost`. `theme` depends on the component. `Button` takes `gray | blue | green
   | red`. `Badge` takes those plus `amber` and `violet`. `Alert` takes `gray |
   blue | green | amber | red`. `Dialog` takes `blue | green | amber | red`.
   There is no `orange`. There is no `intent`, `kind`, `severity` or
   `appearance` prop.
4. **Two-way state through `v-model`.** Inputs take `v-model`. Overlays take
   `v-model:open`. Comboboxes take `v-model` plus `v-model:query`. Never
   `:value` with `@change`. Never a bare `v-model` on `<Dialog>`.
5. **Use the labelling contract.** Every control accepts `label`, `description`,
   `error` and `required`. Use them. Never a placeholder as a label, never a
   separate `<label>`.
6. **Slot names are fixed.** `#prefix`, `#suffix`, `#trigger`, `#empty`,
   `#header`, `#footer`, `#default`, and per item `#item-prefix` and
   `#item-suffix`. There is no `#icon-left`.
7. **Icons are CSS classes.** `<span class="lucide-rocket size-4" aria-hidden="true" />`.
   Every lucide icon name works. For a component's `icon` prop, pass the string
   `"lucide-rocket"`. Never import an icon as a Vue component from lucide.
8. **Use the imperative helpers for one-shot UI.** `dialog.confirm`,
   `dialog.danger`, `dialog.prompt`, `toast.success`, `toast.error`, `toast.info`.
   Never hand-mount a `<Dialog>` to ask "are you sure?".
9. **Style through `data-slot` and `data-state`, not class injection.** There is
   no `triggerClass` or `contentClass` prop, by design.
10. **Every app shell has a theme switch, built with `useColorScheme`.** Put
    Light, Dark and System where the product would: the user menu in the
    sidebar header, or a settings page. Mark the current one with `selected` and
    a check in the row's `suffix` slot, so the row keeps its icon and the check
    sits on the right and call
    `setColorScheme(value)` on click. Sketch remembers the choice for
    the person (on their account, or for the visit), applies it with no reload,
    and the same choice opens every other prototype. Never render
    `ThemeSwitcher`, never write `data-theme` or `localStorage` yourself. Use
    semantic tokens and both light and dark work with no effort from you.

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

## 4. What you can import

Eleven specifiers resolve. Nothing else does, and a bare import of anything else
fails to compile.

| Specifier | Holds |
|---|---|
| `vue` | the framework |
| `vue-router` | `RouterLink`, `RouterView`, `useRoute`, `useRouter` |
| `frappe-ui` | 129 exports: every core component |
| `frappe-ui/list` | the List family |
| `frappe-ui/editor` | rich text, TipTap based |
| `frappe-ui/charts` | the chart family, ECharts based |
| `frappe-ui/icons` | 8 hand-drawn Frappe icons that lucide has no match for |
| `frappe-ui/experimental` | the CommandPalette family, and nothing else |
| `dayjs` | dates. Same instance frappe-ui uses |
| `@vueuse/core` | Vue composables. Same version frappe-ui uses |
| `sketch:variants` | `Variants`, the switcher for design options |

`frappe-ui/editor` and `frappe-ui/charts` are large. They download only when a
Prototype imports them, so import them only on the page that draws them.

### `frappe-ui`

**Actions.** `Button` is the default trigger: `<Button label icon iconLeft
iconRight variant theme size loading disabled />`. `size` runs `xs | sm | md |
lg`. Pass `route` for in-app navigation or `href` for an external URL and
it renders the right element. A primary action is `variant="solid"
theme="gray"`. A destructive one is `theme="red"`.
`Dropdown` is a menu anchored to its first child: `<Dropdown :options="[{ label,
icon, onClick }]"><Button icon="lucide-ellipsis" /></Dropdown>`.

**Overlays.** `Dialog` with `v-model:open`, plus `title`, `message`, `icon`,
`theme`, `size`, `actions`, `dismissible`. Each action's `onClick` receives
`{ close }`. `bare` drops the chrome. For a command palette, use `CommandPalette`
from `frappe-ui/experimental`, not a bare `Dialog`. `Popover` for arbitrary
anchored content, slots `#trigger` and `#default`. `Tooltip` for a
hover hint only, never for anything clickable. `HoverCard` for a rich hover
preview. `ContextMenu` for right-click.

**Inputs.** `FormControl` is the wrapper you want by default: pass
`type="text" | "textarea" | "select" | "checkbox"`. Underneath sit `TextInput`,
`Textarea`, `Password`, `Select`, `MultiSelect` (`v-model` is an array),
`Combobox` (`v-model` plus `v-model:query`), `Checkbox`, `Switch`, `Radio`,
`RadioGroup`, `Slider`, `Rating`, `Duration`, `DatePicker`, `TimePicker`,
`DateTimePicker`, `DateRangePicker` (`v-model` is a two-item array).
`FileUploader` works: Sketch stubs the upload endpoint, so it reports progress
and returns a file.

**Display.** `Badge` for a status pill, same `variant` axis as `Button`.
`Alert` for an inline notice: `title`, `description`, `theme`,
`primary-action`, `secondary-action`, `dismissible`. A `description` or a
second action switches it to the stacked layout. `Avatar` builds initials from
`label` when there is no `image`. `Progress`, `Spinner`, `LoadingIndicator`,
`LoadingText`, `Skeleton`, `Divider`, `Breadcrumbs`, `KeyboardShortcut`,
`Tabs` with `v-model` for page sections, `TabButtons` for an inline
segmented control, `Tree` for hierarchy, `Icon`, `ScrollArea` for any scroll
region you own.

**Layout.** `DesktopShell` with slots `#rail`, `#sidebar` and default.
`MobileShell` with default and `#nav`. The Sidebar family: `Sidebar`,
`SidebarHeader`, `SidebarSection`, `SidebarLabel`, `SidebarItem`,
`SidebarCard`, `SidebarCollapseToggle`, plus `SidebarRail` and
`SidebarRailItem`.
`PageHeader`, which holds `Breadcrumbs` on every page, and `PageHeaderBase`
(padding free, for two-pane layouts).
`MobileNav`, `MobileNavItem`, `BottomSheet`. The Settings family:
`SettingsDialog`, `SettingsSidebar`, `SettingsNavGroup`, `SettingsNavItem`,
`SettingsPanel`, `SettingsHeader`, `SettingsBody`, `SettingsContent`,
`SettingsRow`.

There is no `Card`. Compose a surface directly:
`bg-surface-base rounded-4 border border-outline-gray-1 p-4`.

Legacy, never in new code: `ItemListRow`. Use the List family instead.

**Helpers.** `dialog`, `toast`, `debounce`, `usePageMeta`,
`useKeyboardShortcut`, `vFocus`, `vOnOutsideClick`.

### `frappe-ui/list`

`List`, `ListRow`, `ListCell`, `ListHeader`, `ListHeaderCell`,
`ListHeaderCellSort`, `ListGroup`, `ListRows`. For a long list, use
`<ListRows virtual>`.

Use it for every list. Feed mode has no columns. Table mode takes `:columns`
plus `ListHeader`. `ListGroup` makes a labelled bucket. Selection is
`selectable` plus `v-model:selection`. The active row is `v-model:active`. Row
height is `:row-height`. Sorting is your code: a header cell only draws the
`direction` you hand it.

### `frappe-ui/charts`

`BarChart`, `LineChart`, `AreaChart`, `DonutChart`, `FunnelChart`,
`PercentageBarChart`, `HeatmapChart`, `CalendarHeatmapChart`, `ScatterChart`,
`SankeyChart`, `NumberCard`, plus `ChartCard`,
`ChartContainer`, `ChartLegend`, `ChartTooltip`, `useChart`, `paletteColors`.

Props are flat and name the columns of your rows:

```vue
<BarChart title="Issues per month" :data="rows" x="month" y="count" />
```

`y` takes an array for several series. `splitBy` groups long data. Give the
chart a parent with a height, such as `class="h-80"`, or it draws at zero
height.

### `frappe-ui/editor`

`Editor` is **renderless**: it owns the editor and renders no UI, so put
`EditorContent` in its slot or nothing appears and nothing errors.

```vue
<Editor v-model="content" :extensions="[RichTextKit]">
  <EditorFixedMenu :items="articleToolbar" />
  <EditorContent />
</Editor>
```

`EditorFixedMenu` needs `:items`. It is a required prop, and a bare menu draws
nothing and reports no error.

Kits: `RichTextKit` for a full editor, `InlineKit` for one line, `CommentKit`
for a comment box, `StarterKit` for the base. Chrome: `EditorFixedMenu`,
`EditorBubbleMenu`, `EditorFloatingMenu`, `EditorDropZone`. Toolbars:
`articleToolbar`, `commentToolbar`, `minimalToolbar`, `tableToolbar`.
`format` is `'html' | 'json' | 'markdown'`.

### `frappe-ui/experimental`

Only the CommandPalette family: `CommandPalette`, `CommandPaletteInput`,
`CommandPaletteList`, `CommandPaletteGroup`, `CommandPaletteItem`,
`CommandPaletteEmpty`, `CommandPaletteFooter`. The palette owns the dialog, the
query, the keyboard and the filter; you write the rows. Groups and items go
inside `CommandPaletteList`, the only part that scrolls. The input, the empty
state and the footer are its siblings.

```vue
<CommandPalette v-model:open="open" @select="run">
  <CommandPaletteInput placeholder="Search commands" />
  <CommandPaletteList>
    <CommandPaletteGroup label="Pages">
      <CommandPaletteItem :value="page">Inbox</CommandPaletteItem>
    </CommandPaletteGroup>
  </CommandPaletteList>
  <CommandPaletteEmpty>No matches</CommandPaletteEmpty>
  <CommandPaletteFooter><KeyboardShortcut combo="Enter" /> to run</CommandPaletteFooter>
</CommandPalette>
```

It registers no shortcut. Add it yourself with `useKeyboardShortcut({ combo:
'Mod+K', allowInInput: true, handler: () => (open.value = true) })`. Items
filter on the text they render; `keywords` adds aliases. A pick closes the
palette; call `event.preventDefault()` in `select` to keep it open. The API is
unstable and can change in any release. Full docs:
https://ui.frappe.io/docs/experimental/commandpalette

### `dayjs`

The instance frappe-ui already configured. These plugins are applied:
`relativeTime`, `localizedFormat`, `updateLocale`, `isToday`, `duration`,
`utc`, `timezone`, `advancedFormat`, `customParseFormat`. Never call `.extend`,
and never import `dayjs/plugin/...`.

```ts
import dayjs from 'dayjs'
dayjs().format('DD MMM YYYY')
dayjs(row.modified).fromNow()        // "3 days ago"
```

### `sketch:variants`

When the user asks for variants, options, alternatives or versions of anything,
use `<Variants>`. Never build a switcher. Each named slot is one option. Sketch adds the
pill, the URL and the Keep button.

The default is recorded on the tag: `<Variants name="Leave card" default="timeline">`
shows `timeline` when nothing is picked. With no `default`, the first slot is the
default, so a new set puts the current design first. Sketch writes `default` when
the owner picks Make default; leave it as it is. Options show in the order they
first appeared, oldest first, whatever their order in the file, so never reorder
slots to change the default: set or change `default` instead.

```vue
<script setup>
import { Variants } from 'sketch:variants'
</script>

<template>
  <Variants name="Leave card">
    <template #compact>…</template>
    <template #detailed>…</template>
    <template #timeline>…</template>
  </Variants>
</template>
```

- Make 2 to 4 options. Name each slot after its idea (`compact`, `timeline`),
  never `a`, `b` or `v1`.
- Give each set a `name` that says what it is ("Leave card", "Inbox layout").
  It is unique on a page.
- A set covers the smallest part that differs. A whole page is fine when the
  whole page differs.
- When the part repeats (a card in a list, a row in a table, an item in a
  board), put the set inside the component that renders one item
  (`src/components/DealCard.vue`), so every copy follows the pick: Sketch counts
  every copy of one `<Variants>` tag as one set. Never wrap a single copy in the
  page: the others would stay on the old design.
- For options of a dialog, put the set inside the dialog's component and make
  each slot a frappe-ui `Dialog`. The canvas shows each one as a tile, and the
  pill lists the set while the dialog is closed. A `Popover`, a `Dropdown` or a
  hand-made overlay does not show in a tile. Never put the dialog behind a
  `v-if` that starts false: toggle `v-model:open` instead.
- When a note says "Keep …", replace the `<Variants>` block with the kept
  slot's content, delete the other slots and any code only they used, then
  commit.
- Every `<Variants>` set must render on some page. If a change removes a
  set's component from every page, delete the set and its unused files too.
- Add a new option as a new slot anywhere in the set; it shows last because it
  is the newest. It never becomes the default unless the user asks.
- Asked for more like one option ("more like Compact", "three takes on the
  timeline one"), add them as new slots and record which option each came from
  in `branches`, `child: parent`:
  `<Variants name="Deal card" default="compact" branches="with-avatars: compact, one-line: compact">`.
  The canvas draws them as that option's branches. An option that isn't a take
  on an existing one gets no entry. Never invent lineage for old options.

Making good options:

- Asked for options with no direction, pick one thing to vary (layout, density,
  emphasis, type or wording) and make each option a clearly different take on
  it. Never vary only colour or copy. When the user says what to vary, vary
  that. In a later round, refine the chosen direction; don't start a new one.
- Use the page's real data, as many items as it really carries. No lorem
  ipsum, no three-row lists.
- Every option clears the same floor: reachable by keyboard with visible
  focus, readable contrast, nothing clipped at phone width, truncated text
  reachable in full.
- Loading, empty, error and permission are component states (see States), not
  options.
- Don't name a favourite. Asked, say what each option is good for and what it
  costs.

#### Demo states

Personas, roles, workflow phases and data states (empty, full, error) are not
variants. Use `useDemoState`, which returns a writable ref of the chosen label.
The first option is the default.

A demo state is a condition of the product, never a design choice. When the
options are different designs of one thing (a layout, a style, a card's look,
its footer), they are a `<Variants>` set in the component that draws it.

```ts
// Wrong: design options as a demo state
const footer = useDemoState('Course card footer', ['Icons', 'Text', 'Price right'])
// Right: <Variants name="Course card footer"> with #icons, #text, #price-right
```

```vue
<script setup>
import { useDemoState } from 'sketch:variants'
const phase = useDemoState('Cycle phase', ['Self', '360', 'Manager', 'Results'])
</script>
```

- Never build a switcher, a persona menu or a phase pill. Sketch shows the
  states in a pill of their own, stacked under the Variants pill.
- Declare a persona or role once, in `App.vue`, and nowhere else. A component
  that needs it reads it there (pass it down or `provide` it). Declare a phase
  in the page that uses it.
- A page's state is that page's own: the same name on two pages is two values,
  unless `App.vue` declares it the same way; then it is the app-wide one.
- The pill marks a persona row with a person icon. A state named Role, View as,
  Persona or User is one; for any other name pass `{ kind: 'role' }` as the
  third argument (`{ kind: 'state' }` turns it off).
- A demo flow can move it, for example `phase.value = '360'` on submit.
- A long list of options goes in groups: pass an object instead of an array, and
  the pill shows a heading for each group. The first option of the first group
  is the default.

```ts
const state = useDemoState('State', {
  Data: ['Default', 'Loading', 'Empty', 'Error'],
  Access: ['Read-only'],
})
```

- A third argument `{ of: 'Supplier card/Compact' }` says the states belong to
  one option of a `<Variants>` set: the set's `name`, a slash, the option's
  label. They show on the canvas under that option and never in the pill. See
  States below.

```ts
const state = useDemoState('State', ['Default', 'Loading', 'Empty'], { of: 'Supplier card/Compact' })
```

#### States

A state is a branch the code already has, drawn so the user can see it beside
the others on the canvas.

1. Take them from the branches in the code: data (loading, empty, error, one
   item, many items, long text), access (a role or permission check), feature
   (a limit reached, a locked feature). A state the code cannot reach is not a
   state. Do not add a branch to show one.
2. Name each in the product's words: "Payment failed", not "Error 2".
3. One switch for each independent thing: State, Alert, Access. Never a cross
   product. Combine two only where the code branches on the pair. Group a long
   list with the object form above.
4. Use data shaped like the real thing: real names, amounts and counts a user
   actually has. Never "Test item".
5. Loading is a state that holds still until it is switched. Never resolve it
   on a timer.
6. Do not build states for every option while exploring. Build an option's
   states only when a note asks ("Build the states for Supplier card · Compact"):
   declare them inside that option's code with `{ of: 'Supplier card/Compact' }`.

### Anything else

No other package resolves. `lodash`, `axios`, `date-fns`, `chart.js`, `zod` and
the rest all fail to compile.

Instead: write a small helper in `src/lib/`, and use the built-ins.
`Intl.NumberFormat` formats currency and numbers. `Intl.DateTimeFormat` and
`dayjs` cover dates. `structuredClone` copies. `crypto.randomUUID` makes ids.

## 5. Tokens

Semantic tokens flip with the theme. Raw palette classes do not.

**Ink, for text and icons.**
`text-ink-{base | gray-1..9 | red|green|amber|blue|cyan|pink|violet|orange|purple|teal|yellow-1..9 | blue-link}`

| Token | Role |
|---|---|
| `ink-gray-9` | page default, strongest values, unread titles, KPI figures |
| `ink-gray-8` | titles, headings, primary content |
| `ink-gray-7` | secondary values, table cells, descriptions |
| `ink-gray-6` | field labels, form icons |
| `ink-gray-5` | timestamps, counts, captions, meta |
| `ink-gray-4` | ids with `tabular-nums`, decorative glyphs |

`text-ink-blue-link` for links. `text-ink-red-5` for error and negative.
`text-ink-green-5` for success and positive.

**Surface, for backgrounds.**
`bg-surface-{base | gray-1..10 | <colour>-1..10 | sidebar | elevation-1..3}`.
`base` is the page. `gray-1` and `gray-2` are subtle and hover. `gray-3` is
pressed. `sidebar` is the sidebar. `elevation-2` is a dialog body.
`elevation-3` is a selected row. `red-2`, `green-2`, `amber-2` and `blue-2` are
tinted banners.

**Outline, for borders and rings.**
`border-outline-{base | gray-1..9 | <colour>-1..10 | elevation-1..2}`.
`gray-1` and `gray-2` are the default borders. Focus rings are global and
automatic: never add your own.

Ink and surface chromatic ramps do not share numeric steps. Do not swap the
number across categories.

**Type.** Two parallel scales, same pixel sizes, different line heights.
`text-*` is tight, for single-line labels: headings, button text, badges, table
cells, stat values, "2h ago". `text-p-*` is loose, for anything that wraps:
paragraphs, descriptions, helper text.

| Class | Size | Use |
|---|---|---|
| `text-2xs` / `text-p-2xs` | 11px | micro labels, tiny captions |
| `text-xs` / `text-p-xs` | 12px | captions, meta |
| `text-sm` / `text-p-sm` | 13px | secondary labels and paragraphs |
| `text-base` / `text-p-base` | 14px | body, the default |
| `text-md` / `text-p-md` | 15px | dense section labels |
| `text-lg` / `text-p-lg` | 16px | section subheads |
| `text-xl` / `text-p-xl` | 17px | card and panel titles |
| `text-2xl` | 18px | page titles |
| `text-3xl` | 20px | prominent page titles |

Composites such as `text-base-semibold` and `text-lg-semibold` read better than
a size plus a weight. Letter spacing is tuned: do not override it.

**Never uppercase a heading.** No `uppercase`, no faked all-caps with
`tracking-wider`. Frappe UIs use sentence case: "Recent activity", not "RECENT
ACTIVITY". Separate a quiet section label with size and colour, such as
`text-sm text-ink-gray-5`.

**Radius.** `rounded-1` 4px for tags. `rounded-4` 8px for inputs, buttons and
list items, the default. `rounded-5` 10px for cards. `rounded-6` 12px for
dialogs. `rounded-full` for avatars and status dots.

**Shadow.** `shadow-sm` cards. `shadow-md` popovers. `shadow-lg` dialogs.
`shadow-xl` floating panels.

## 6. Design language

**Principles.**

1. Gray first. Ink-gray on surface-base. Colour only where it carries meaning.
   The primary button is `solid` plus `gray`.
2. Hierarchy through ink, not boxes. Use the ink ladder, the type scale, and
   `divide-y divide-outline-gray-1`. A border must earn its place.
3. One primary action per screen, usually in the page header. Everything else
   is `subtle` or `ghost`.
4. Dense but breathable. 13 to 14px body, 40 to 60px rows, 48px header,
   generous padding at the bottom of a scroll area.
5. Alignment over flow. A repeating trailing element, such as a badge or a
   timestamp, gets a fixed-width column, not a ragged flex row.
6. Icons support a label, they do not replace it. Icon-only buttons are for
   universal actions only.
7. At most one accent per screen.

**Screen shapes.**

| Shape | Composition |
|---|---|
| Feed list | `List` in feed mode, rows `h-15`, title plus a meta line |
| Data table | `List` with `:columns` and `ListHeaderCellSort`, `:row-height="40"` to `60` |
| Two pane | Split panes under a `PageHeaderBase` |
| Board | `ScrollArea orientation="horizontal"`, columns on `bg-surface-gray-1`, cards on `bg-surface-elevation-1` |
| Compose | Focused page, no sidebar, `Editor` plus `EditorFixedMenu`, prose column `max-w-[770px]` |
| Detail plus meta | Content column, then a right panel `w-[20rem] shrink-0 border-l` of label and control rows |
| Settings | `SettingsDialog`, nav groups, then `space-y-11 pt-6` sections of `SettingsRow` |
| Dashboard | Centred `max-w-4xl space-y-6`, KPI strip as `divide-x divide-outline-gray-2` |

A list and its detail are two routes with the id as a parameter, not one
component with a toggle.

The top bar holds `Breadcrumbs` on every page: one crumb on a page opened from
the sidebar, the parent first on a nested one. Never a plain title or a heading
there.

**Geometry.** Sidebar `14rem`. Page header `min-h-12`. Gutters `px-3 sm:px-5`,
the same pair on header and body. Reading pages `max-w-[940px]` centred, prose
`max-w-[770px]`, dashboards `max-w-4xl`. Stacks: sections `space-y-6`, form
fields `space-y-4`, sidebar nav `space-y-0.5`, inline actions `gap-2`. Page top
`pt-5`, scroll-area bottom `pb-10` or more.

**Colour with meaning.** Status and unread dots `bg-surface-{red,amber,blue,green}-7`.
Negative `text-ink-red-5`, positive `text-ink-green-5`. Map status badge themes
in one lookup: `({ open: 'blue', closed: 'gray', error: 'red', done: 'green' })[s] ?? 'gray'`.
Not encoding state, sign, severity or unread? Then it is gray.

**Icons.** `size-4` default, `size-3.5` inline meta, `size-5` a mobile row
leading icon, `size-2` a status dot.

**Empty, loading and hover states are part of the screen**, not a follow-up.
Every list gets an empty state. Every screen that "loads" gets a skeleton.

Loading, with no server: a screen that loads is shown through a Loading state
(`useDemoState`), never a timer. The state holds the skeleton still until it is
switched, so the skeleton and the empty state are both real and both visible.

```ts
const view = useDemoState('State', ['Default', 'Loading', 'Empty'])
const loading = computed(() => view.value === 'Loading')
const rows = computed(() => (view.value === 'Empty' ? [] : ISSUES))
```

Empty state:

```vue
<div class="flex flex-col items-center justify-center gap-3 py-16 text-center">
  <div class="rounded-full bg-surface-gray-2 p-3 text-ink-gray-5">
    <span class="lucide-inbox size-6" aria-hidden="true" />
  </div>
  <p class="text-base text-ink-gray-7">No issues yet</p>
  <p class="text-sm text-ink-gray-5">Create one to get started.</p>
  <Button variant="solid" theme="gray" icon-left="lucide-plus" label="New issue" class="mt-2" />
</div>
```

## 7. Whole files

### `src/router.ts`

```ts
import Issues from './pages/Issues.vue'
import IssueDetail from './pages/IssueDetail.vue'

export default [
  { path: '/', component: Issues },
  { path: '/issues/:id', component: IssueDetail, props: true },
]
```

### `src/App.vue`

```vue
<script setup lang="ts">
import { RouterView } from 'vue-router'
import { DesktopShell, Sidebar, SidebarHeader, SidebarItem, ScrollArea } from 'frappe-ui'
</script>

<template>
  <div class="h-screen w-full bg-surface-base text-ink-gray-9">
    <DesktopShell>
      <template #sidebar>
        <Sidebar width="14rem" class="border-r">
          <SidebarHeader title="Tracker" subtitle="Acme" />
          <ScrollArea class="min-h-0 flex-1" viewport-class="px-2 pt-0.5 pb-10">
            <div class="space-y-0.5">
              <SidebarItem label="Issues" icon="lucide-circle-dot" route="/" />
            </div>
          </ScrollArea>
        </Sidebar>
      </template>
      <RouterView />
    </DesktopShell>
  </div>
</template>
```

### `src/pages/Issues.vue`: a list page with a form in a Dialog

```vue
<script setup lang="ts">
import { computed, ref } from 'vue'
import { Badge, Breadcrumbs, Button, Dialog, FormControl, PageHeader, toast } from 'frappe-ui'
import { useDemoState } from 'sketch:variants'
import {
  List,
  ListHeader,
  ListHeaderCell,
  ListHeaderCellSort,
  ListRows,
  ListRow,
  ListCell,
} from 'frappe-ui/list'
import dayjs from 'dayjs'

type Issue = { name: string; title: string; status: string; modified: string }

const items = ref<Issue[]>([
  { name: '1', title: 'Sidebar collapses on reload', status: 'open', modified: '2026-08-24' },
  { name: '2', title: 'Empty state is missing', status: 'done', modified: '2026-08-21' },
])

// No server. Loading and Empty are states of the page, held until switched.
const view = useDemoState('State', ['Default', 'Loading', 'Empty'])
const loading = computed(() => view.value === 'Loading')
const rows = computed(() => (view.value === 'Empty' ? [] : items.value))

// Sort state is app code. The header cell only draws the direction you pass.
const direction = ref<'asc' | 'desc'>('desc')
function toggleSort() {
  direction.value = direction.value === 'asc' ? 'desc' : 'asc'
  const factor = direction.value === 'desc' ? -1 : 1
  items.value = [...items.value].sort((a, b) => factor * a.modified.localeCompare(b.modified))
}

const themeFor = (s: string) =>
  ({ open: 'blue', done: 'green', error: 'red' })[s] ?? 'gray'

const showNew = ref(false)
const form = ref({ title: '', status: 'open' })

function create() {
  items.value.unshift({
    name: String(items.value.length + 1),
    ...form.value,
    modified: dayjs().format('YYYY-MM-DD'),
  })
  showNew.value = false
  form.value = { title: '', status: 'open' }
  toast.success('Issue created')
}
</script>

<template>
  <PageHeader>
    <Breadcrumbs :items="[{ label: 'Issues' }]" />
    <Button
      variant="solid"
      theme="gray"
      icon-left="lucide-plus"
      label="New issue"
      class="ml-auto"
      @click="showNew = true"
    />
  </PageHeader>

  <div class="px-3 pt-5 pb-10 sm:px-5">
    <List :columns="['minmax(0,1fr)', '8rem', '8rem']" :row-height="44">
      <ListHeader>
        <ListHeaderCell>Title</ListHeaderCell>
        <ListHeaderCell>Status</ListHeaderCell>
        <ListHeaderCellSort :direction="direction" class="justify-end" @click="toggleSort">
          Updated
        </ListHeaderCellSort>
      </ListHeader>
      <ListRows :items="rows" v-slot="{ item }">
        <ListRow :route="`/issues/${item.name}`">
          <ListCell>
            <span class="truncate text-base text-ink-gray-8">{{ item.title }}</span>
          </ListCell>
          <ListCell>
            <Badge :label="item.status" :theme="themeFor(item.status)" variant="subtle" />
          </ListCell>
          <ListCell class="justify-end">
            <span class="text-sm text-ink-gray-5">{{ dayjs(item.modified).fromNow() }}</span>
          </ListCell>
        </ListRow>
      </ListRows>
    </List>

    <div v-if="!loading && !rows.length" class="flex flex-col items-center gap-3 py-16 text-center">
      <div class="rounded-full bg-surface-gray-2 p-3 text-ink-gray-5">
        <span class="lucide-inbox size-6" aria-hidden="true" />
      </div>
      <p class="text-base text-ink-gray-7">No issues yet</p>
      <p class="text-sm text-ink-gray-5">Create one to get started.</p>
    </div>
  </div>

  <Dialog v-model:open="showNew" title="New issue">
    <div class="space-y-4">
      <FormControl v-model="form.title" label="Title" required />
      <FormControl
        v-model="form.status"
        type="select"
        label="Status"
        :options="[
          { label: 'Open', value: 'open' },
          { label: 'Done', value: 'done' },
        ]"
      />
      <div class="flex justify-end gap-2 pt-2">
        <Button label="Cancel" @click="showNew = false" />
        <Button variant="solid" theme="gray" label="Create" @click="create" />
      </div>
    </div>
  </Dialog>
</template>
```

### `src/pages/IssueDetail.vue`

`props: true` in the route hands the URL parameter in as a prop.

```vue
<script setup lang="ts">
import { Badge, Breadcrumbs, PageHeader } from 'frappe-ui'

defineProps<{ id: string }>()
</script>

<template>
  <PageHeader>
    <Breadcrumbs :items="[{ label: 'Issues', route: { path: '/' } }, { label: `#${id}` }]" />
  </PageHeader>

  <div class="mx-auto max-w-[940px] px-3 pt-5 pb-10 sm:px-5">
    <div class="flex items-center gap-3">
      <h1 class="text-2xl text-ink-gray-9">Sidebar collapses on reload</h1>
      <Badge label="open" theme="blue" variant="subtle" />
    </div>
    <p class="mt-3 text-p-base text-ink-gray-7">
      Collapsing the sidebar and reloading brings it back expanded.
    </p>
  </div>
</template>
```

## 8. What does not exist

**There is no server and no backend.** Never import or call `useList`,
`useDoc`, `useCall`, `useDoctype`, `useNewDoc`, `createResource`,
`createListResource`, `createDocumentResource`, `frappeRequest` or `call`.
They are exported from `frappe-ui`, so they compile, and then they throw at
run time. Data lives in `ref`s.

Never use `fetch`, `XMLHttpRequest`, `axios`, or a WebSocket. There is nothing
to talk to.

**There is no build.** No Vite, no `vite.config`, no plugins, no
`package.json`, no `npm install`, no PostCSS, no `tailwind.config`, no CSS
files of your own. Tailwind is already configured with the frappe-ui preset.

**There is no entry file.** No `main.ts`, no `index.html`, no `createApp`.
See section 1.

**There is no type checking.** TypeScript annotations are stripped and thrown
away. A wrong type is silent. A syntax error is fatal.

**There is no `localStorage` that lasts.** It works for the page and is gone
on reload. The theme is the exception: `useColorScheme` saves it. See rule 10.

**`frappe-ui/experimental` holds only the CommandPalette family.**
`Accordion`, `Calendar`, `FloatingWindow`, `MultiEmailInput`, `Stepper` and
`CodeEditor` are not available.

## 9. Adding a variant to someone else's prototype

`list_prototypes` marks a prototype `role: "editor"` when its owner invited you.
Its `slug` is `<owner>/<slug>`: pass that as `prototype` everywhere. You can add
your take on a part of it. You cannot change the owner's page.

What you can do there:

- Read every file (`list_files`, `read_files`) and run `check`.
- Write, edit and delete files **only under `src/variants/@<your username>/`**.
  Sketch refuses any other path. Files are `.vue`, `.ts` or `.js`; no CSS files.
- `commit` with the user's message. Your commits carry your name. Use
  `list_versions` to see your own.
- Nothing else: no notes, tweaks, default, name, runtime or restore. Those are the
  owner's.

One variant is one `.vue` component with a `<variant>` tag. The tag says where the
option goes. Sketch adds it next to the owner's options and labels it "Made by
you". It starts as an extra option, and a mistake in it shows in its own option only.

When the owner makes your variant the default, it moves into their files
(`src/variants/adopted/`) and is no longer in your folder. Only they can change it
from then on. To try another take, add a new variant.

```vue
<!-- src/variants/@arohi/kpi-strip-compact.vue -->
<variant set="KPI strip" name="Compact" />

<script setup>
import { Badge } from 'frappe-ui'
</script>

<template>
  <div class="flex gap-4 text-p-sm">…</div>
</template>
```

- `set="KPI strip"` adds an option to the owner's existing `<Variants name="KPI strip">`.
  The component is standalone: copy the sample data it needs into your file. Read the
  owner's file first and match its look.
- `component="src/components/KpiStrip.vue"` starts a set around that component, for a
  part that has no variants yet. The owner's original becomes option 1 and stays the
  default; your component replaces it where it is used and receives the same props
  and slots, so keep its interface.
- `name` is the option's label ("Compact"), up to 60 characters.
- `from="compact"` when your variant is a take on one existing option, named by its
  slot or variant value: `<variant set="KPI strip" name="Dense" from="compact" />`.
- No `<style>` block: use Tailwind classes. Import from `frappe-ui` and from your own
  folder. You may import the owner's components to reuse them, never change them.
- A file without a `<variant>` tag is a helper your variants can import.
- Keep to 30 small files. Delete a variant with `delete_file`.
