# Page header, toolbar and filters

## When to use

Every page under the app shell. The header says where you are and holds the
one primary action. The toolbar under it narrows what the page shows.

## The decisions

**Header (`PageHeader`, `min-h-12`):**

- Left: `Breadcrumbs`, one crumb for a top-level page. The crumb is the page's
  title; only a narrow-column page adds a heading (app-shell.md).
- Right: the primary action, `variant="solid" theme="gray"` with a `lucide-plus`
  icon and a verb-plus-noun label ("New project"). One per page.
- A view switch, when the same records have two shapes (board and list), is a
  `TabButtons` beside the primary action, not two pages in the sidebar.

**Toolbar (a row under the header, `pt-5`, `gap-2`):**

- Search first, `w-56`, a `TextInput type="search"` with a `lucide-search`
  prefix. The placeholder says what it searches ("Search projects").
- Then one `Dropdown` button per filter: `variant="subtle"`, an icon for the
  property, the property's name as the label, and `lucide-chevron-down`. When
  a value is chosen the label becomes the value ("Urgent"), so the bar shows
  what is applied without a separate chip row.
- "Clear filters" appears as a ghost button only while a filter is on.
- Sort goes last, on the right: `lucide-arrow-up-down` and the current order
  in words ("Due soonest"), not "Sort".
- **Scope tabs with counts** when the same list is seen from a few angles
  (Assigned to me 7 · Created by me 22 · All 35): `TabButtons` with the count
  in the `#suffix` slot, before the filters.

## Excerpt: a filter button that shows its value

Adapted from the support desk (`TicketToolbar.vue`), with frappe-ui's `Dropdown`:

```vue
<div class="flex items-center gap-2 pt-5">
  <div class="w-56 shrink-0">
    <TextInput v-model="search" type="search" placeholder="Search tickets" aria-label="Search tickets">
      <template #prefix>
        <span class="lucide-search size-4 text-ink-gray-5" aria-hidden="true" />
      </template>
    </TextInput>
  </div>
  <div class="flex min-w-0 flex-1 items-center gap-1">
    <Dropdown v-for="field in filterKeys" :key="field" :options="optionsOf(field)">
      <Button variant="subtle" :icon-left="filterIcon[field]" :label="textOf(field)" icon-right="lucide-chevron-down" class="shrink-0" />
    </Dropdown>
    <Button v-if="activeFilters.length" variant="ghost" label="Clear filters" @click="clearFilters" />
  </div>
  <Dropdown :options="sortOptions" align="end">
    <Button icon-left="lucide-arrow-up-down" :label="sortLabel" class="shrink-0" />
  </Dropdown>
</div>
```

Scope tabs with counts (`TaskScopeTabs.vue`):

```vue
<TabButtons v-model="scope" :options="scopes">
  <template #suffix="{ button }">
    <span class="ml-1.5 tabular-nums text-ink-gray-5">{{ scopeCounts[button.value] }}</span>
  </template>
</TabButtons>
```

## On a phone

The header becomes `PageHeaderMobile`: the page name centred, a ghost icon
button on each side (views or back on the left, new on the right). The toolbar
wraps: search and an icon-only sort share the first line; the filter buttons
get their own line that scrolls sideways (`overflow-x-auto`, padded `p-1` so
focus rings are not clipped).

## Pitfalls

- A "Filters" button that opens a panel of every field: show the three or four
  filters people use as buttons, put the rest in a "More" menu.
- Chips of applied filters under the toolbar: the button label already shows
  the value.
- Two solid buttons in one header.
