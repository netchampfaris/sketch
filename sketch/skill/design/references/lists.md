# Lists and tables

## Contents

- When to use which
- Row anatomy
- Columns and alignment
- Grouping
- Selection and bulk actions
- Keyboard
- States
- On a phone
- Make it yours

## When to use which

- **Table rows** (`List` with `:columns` and a `ListHeader`): the person
  compares records on the same few properties (status, owner, date) and acts
  on many. Support queues, task lists, file browsers, bookings, members.
- **Feed rows** (no columns, two or three lines): the person reads each item
  in turn and the properties differ from item to item. Inboxes, notifications,
  activity.
- **Grouped rows**: the person works through the list in an order the data
  already has (by status, by day, by project). Group, don't add a filter.

## Row anatomy

- **The title line carries the weight.** `text-base` in `text-ink-gray-7`; an
  item that needs attention (unread, new, assigned to me) goes
  `text-base-semibold text-ink-gray-9`. Weight, not colour, says "new".
- **A meta line under it** in `text-sm text-ink-gray-5`: the id, who, where,
  joined by ` · `. It replaces columns nobody sorts by.
- **Row height `h-14` for two lines**, `h-10` to `h-11` for one. Phone rows
  pad instead (`py-3`) so they can wrap.
- **Done items fade, they don't vanish**: title in `text-ink-gray-5`.
- **Truncate, then let the record page show it all.** `truncate` on every
  text cell, `min-w-0` on its flex parent.

Adapted from the support desk's ticket row (`TicketRows.vue`):

```vue
<ListCell>
  <div class="min-w-0 flex-1">
    <div
      class="truncate"
      :class="ticket.unread ? 'text-base-semibold text-ink-gray-9' : 'text-base text-ink-gray-7'"
    >
      {{ ticket.subject }}
    </div>
    <div class="mt-1 truncate text-sm text-ink-gray-5">
      #{{ ticket.id }} · {{ ticket.contact.name }} · {{ ticket.contact.company }}
    </div>
  </div>
</ListCell>
```

## Columns and alignment

- **One flexible column, the rest fixed.** `['minmax(0,1fr)', '11rem',
  '6.5rem', '6.5rem', '5rem', '4rem']`: the title takes the slack, every
  property keeps its width so values line up down the page.
- **Numbers and times right-aligned with `tabular-nums`**, in
  `text-sm text-ink-gray-5`. Sizes, amounts, "2h", "Dec 6".
- **A property is an icon and a word, not a coloured pill** (see
  status-and-colour.md). The icon makes the column scannable; the word makes
  it readable.
- **An empty value keeps its shape**: a dashed avatar circle for "unassigned",
  so the column does not jump.
- **The header is sticky** (`sticky top-0 z-10 bg-surface-base`) and names
  only the columns; no header on a feed.
- **A row's actions hide in a trailing `lucide-ellipsis` ghost button**, the
  same column on every row.

```ts
const columns = {
  base: ['minmax(0,1fr)'],
  md: ['minmax(0,1fr)', '11rem', '6.5rem', '6.5rem', '5rem', '4rem'],
}
```

The object form gives the phone one track; cells that don't fit get
`max-md:hidden` and their content moves to a line inside the title cell.

## Grouping

The group header is a full-width ghost button: a chevron that turns, the
group's icon, its name in `text-base-medium text-ink-gray-8`, and its count in
`text-ink-gray-5`. A divider stays under a collapsed group so it still reads
as a section. A group that needs attention (Overdue) tints only its icon red.

```vue
<span class="flex w-full items-center">
  <span class="lucide-chevron-down size-4 shrink-0 text-ink-gray-5" :class="!isOpen(group) && '-rotate-90'" aria-hidden="true" />
  <span class="ml-4 size-4 shrink-0" :class="[group.icon, group.tone === 'danger' ? 'text-ink-red-5' : 'text-ink-gray-6']" aria-hidden="true" />
  <span class="ml-3 text-base-medium text-ink-gray-8">{{ group.label }}</span>
  <span class="ml-2 text-base tabular-nums text-ink-gray-5">{{ group.tasks.length }}</span>
</span>
```

## Selection and bulk actions

- Checkboxes come from `selectable` plus `v-model:selection` on `List`.
- **The bulk bar floats at the bottom centre** while something is selected:
  `fixed bottom-6`, `rounded-6 bg-surface-elevation-2 p-1 shadow-xl`, holding
  "3 selected" in `text-base-medium tabular-nums`, then ghost buttons with
  icons (Assign, Set status, Close) and a ghost `lucide-x` to clear. It enters
  with a 150ms rise and fade. It never pushes the list.

```vue
<div class="pointer-events-none fixed inset-x-0 bottom-6 flex justify-center px-3 sm:pl-56">
  <div role="toolbar" aria-label="Selected tickets" class="pointer-events-auto flex max-w-full items-center gap-1 overflow-x-auto rounded-6 bg-surface-elevation-2 p-1 shadow-xl">
    <span class="shrink-0 px-3 text-base-medium tabular-nums text-ink-gray-8">{{ count }} selected</span>
    <Button variant="ghost" icon-left="lucide-user-plus" label="Assign" />
    <Button variant="ghost" icon-left="lucide-circle-dot" label="Set status" />
    <Button variant="ghost" icon="lucide-x" aria-label="Clear selection" @click="selection = []" />
  </div>
</div>
```

## Keyboard

A list people work through all day takes `J`/`K` to move, `Enter` to open,
`X` to select and `Escape` to clear, registered with `useKeyboardShortcut`
(`description` and `group` set, so a shortcuts dialog can list them). The
keyboard row is drawn `bg-surface-gray-3`; it hides again when the mouse moves.

## States

First use, No results and Loading follow empty-and-loading.md: the header and
toolbar stay, the empty state or 8 skeleton rows sit where the rows would be.
Many items: 40 rows, not 5, so the sticky header and scrolling get tested.
Long text: the title truncates on one line; the record page shows it all.

## On a phone

Rows become stacked blocks: title (two lines allowed, `line-clamp-2`), meta
line, then one line of the two properties that matter most as small badges or
icon-and-word, with the time on the right. Selection starts with a long press
and the count replaces the header title. See phone-layouts.md.

## Make it yours

Which columns exist and which one leads, what the meta line says, how rows
group. Keep the row heights, the alignment and the one flexible column.
