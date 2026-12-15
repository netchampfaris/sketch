# Components by specifier

What each import specifier exports, and the props and slots that agents get
wrong. Pick from here before you write markup of your own.

## Contents

- `frappe-ui`: actions, overlays, inputs, display, layout, helpers
- `frappe-ui/list`
- `frappe-ui/charts`
- `frappe-ui/editor`
- `frappe-ui/experimental`
- `dayjs`
- Added in frappe-ui 1.3.0

## `frappe-ui`

**Actions.** `Button` is the default trigger: `<Button label icon iconLeft
iconRight variant theme size loading disabled />`. `size` runs `xs | sm | md |
lg`. Pass `route` for in-app navigation or `href` for an external URL. A
primary action is `variant="solid" theme="gray"`. A destructive one is
`theme="red"`. `Dropdown` is a menu anchored to its first child:
`<Dropdown :options="[{ label, icon, onClick }]"><Button icon="lucide-ellipsis" /></Dropdown>`.

**Overlays.** `Dialog` with `v-model:open`, plus `title`, `message`, `icon`,
`theme`, `size`, `actions`, `dismissible`. Each action's `onClick` receives
`{ close }`. `bare` drops the chrome. `Popover` for anchored content, slots
`#trigger` and `#default`. `Tooltip` for a hover hint only, never for anything
clickable. `HoverCard` for a rich hover preview. `ContextMenu` for right-click.
For a command palette, use `CommandPalette` from `frappe-ui/experimental`, not
a bare `Dialog`.

**Inputs.** `FormControl` is the default wrapper: `type="text" | "textarea" |
"select" | "checkbox"`. Underneath sit `TextInput`, `Textarea`, `Password`,
`Select`, `MultiSelect` (`v-model` is an array), `Combobox` (`v-model` plus
`v-model:query`), `Checkbox`, `Switch`, `Radio`, `RadioGroup`, `Slider`,
`Rating`, `Duration`, `DatePicker`, `TimePicker`, `DateTimePicker`,
`DateRangePicker` (`v-model` is a two-item array). `FileUploader` works:
Sketch stubs the upload endpoint, so it reports progress and returns a file.

**Display.** `Badge` for a status pill, same `variant` axis as `Button`.
`Alert` for an inline notice: `title`, `description`, `theme`,
`primary-action`, `secondary-action`, `dismissible`; a `description` or a
second action switches it to the stacked layout. `Avatar` builds initials from
`label` when there is no `image`. `Progress`, `Spinner`, `LoadingIndicator`,
`LoadingText`, `Skeleton`, `Divider`, `Breadcrumbs`, `KeyboardShortcut`,
`Tabs` with `v-model` for page sections (parts: `TabList`, `TabTrigger`,
`TabPanel`), `TabButtons` for an inline segmented
control, `Tree` for hierarchy, `Icon`, `ScrollArea` for any scroll region you
own.

**Layout.** `DesktopShell` with slots `#rail`, `#sidebar` and default.
`MobileShell` with default and `#nav`. The Sidebar family: `Sidebar`,
`SidebarHeader`, `SidebarSection`, `SidebarLabel`, `SidebarItem`,
`SidebarCard`, `SidebarCollapseToggle`, plus `SidebarRail` and
`SidebarRailItem`. `PageHeader`, which holds `Breadcrumbs` on every page, and
`PageHeaderBase` (padding free, for two-pane layouts). `MobileNav`,
`MobileNavItem`, `BottomSheet`. The Settings family: `SettingsDialog`,
`SettingsSidebar`, `SettingsNavGroup`, `SettingsNavItem`, `SettingsPanel`,
`SettingsHeader`, `SettingsBody`, `SettingsContent`, `SettingsRow`.

There is no `Card`. Compose a surface directly:
`bg-surface-base rounded-4 border border-outline-gray-1 p-4`.

Legacy, never in new code: `ItemListRow`. Use the List family instead.

**Helpers.** `dialog`, `toast`, `debounce`, `usePageMeta`,
`useKeyboardShortcut`, `useColorScheme`, `vFocus`, `vOnOutsideClick`.

## `frappe-ui/list`

`List`, `ListRow`, `ListCell`, `ListHeader`, `ListHeaderCell`,
`ListHeaderCellSort`, `ListGroup`, `ListRows`. For a long list, use
`<ListRows virtual>`.

Use it for every list. Feed mode has no columns. Table mode takes `:columns`
plus `ListHeader`. `ListGroup` makes a labelled bucket. Selection is
`selectable` plus `v-model:selection`. The active row is `v-model:active`. Row
height is `:row-height`. Sorting is your code: a header cell only draws the
`direction` you hand it.

## `frappe-ui/charts`

`BarChart`, `LineChart`, `AreaChart`, `DonutChart`, `FunnelChart`,
`PercentageBarChart`, `HeatmapChart`, `CalendarHeatmapChart`, `ScatterChart`,
`SankeyChart`, `NumberCard`, plus `ChartCard`, `ChartContainer`,
`ChartLegend`, `ChartTooltip`, `useChart`, `paletteColors`.

Props are flat and name the columns of your rows:

```vue
<BarChart title="Issues per month" :data="rows" x="month" y="count" />
```

`y` takes an array for several series. `splitBy` groups long data. Give the
chart a parent with a height, such as `class="h-80"`, or it draws at zero
height.

## `frappe-ui/editor`

`Editor` is **renderless**: it owns the editor and renders no UI, so put
`EditorContent` in its slot or nothing appears and nothing errors.

```vue
<Editor v-model="content" :extensions="[RichTextKit]">
  <EditorFixedMenu :items="articleToolbar" />
  <EditorContent />
</Editor>
```

`EditorFixedMenu` needs `:items`. A bare menu draws nothing and reports no
error.

Kits: `RichTextKit` for a full editor, `InlineKit` for one line, `CommentKit`
for a comment box, `StarterKit` for the base. Chrome: `EditorFixedMenu`,
`EditorBubbleMenu`, `EditorFloatingMenu`, `EditorDropZone`. Toolbars:
`articleToolbar`, `commentToolbar`, `minimalToolbar`, `tableToolbar`.
`format` is `'html' | 'json' | 'markdown'`.

## `frappe-ui/experimental`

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

It registers no shortcut. Add it with `useKeyboardShortcut({ combo: 'Mod+K',
allowInInput: true, handler: () => (open.value = true) })`. Items filter on the
text they render; `keywords` adds aliases. A pick closes the palette; call
`event.preventDefault()` in `select` to keep it open. The API is unstable and
can change in any release: https://ui.frappe.io/docs/experimental/commandpalette

## `dayjs`

The instance frappe-ui already configured, with `relativeTime`,
`localizedFormat`, `updateLocale`, `isToday`, `duration`, `utc`, `timezone`,
`advancedFormat` and `customParseFormat` applied. Never call `.extend`, and
never import `dayjs/plugin/...`.

```ts
import dayjs from 'dayjs'
dayjs().format('DD MMM YYYY')
dayjs(row.modified).fromNow()        // "3 days ago"
```

## Added in frappe-ui 1.3.0

Only on a prototype pinned to 1.3.0 or later (`list_runtimes`, the record's
`pin`).

- `Spinner` takes `label`.
- `DesktopShell` takes `navSide`: `'left'` or `'right'`.
- `DatePicker` and `DateRangePicker` take `weekStart`. `DatePicker`,
  `DateTimePicker` and `DateRangePicker` take `naturalLanguage`, on by
  default: "next friday" parses.
- `SettingsRow` has a `#description` slot.
- A control with `error` set draws a red border. `truncate` clips only
  horizontally.
- CSS hooks: `--menu-max-width` (utility `menu-max-w-*`) for `Dropdown` and
  `ContextMenu`, and `--toast-offset-bottom` to lift toasts over a bottom bar.
