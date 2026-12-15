# Empty, no results and loading

## When to use

Every list, board, grid and panel that can hold nothing, and every screen that
would fetch. Build them with the screen, as demo states (`useDemoState`, the
`variants` skill), using the state names First use, No results, Loading, Many
items and Long text.

## The decisions

- **Name the reason, because each has its own next step.**

  | Reason | Title | Action |
  |---|---|---|
  | First use: nothing exists yet | "No projects yet" | solid gray `lucide-plus` "New project" |
  | No results: search or filters found nothing | `No projects match "launch"` | "Clear search and filters" |
  | Nothing left: everything here is done | "Nothing in Unassigned" | none, or "Show completed" |
  | Gone: the record was deleted or merged | "This project isn't here anymore" | back to the list |

- **Shape**: centred column, `py-16`, an icon in a soft circle
  (`rounded-full bg-surface-gray-2 p-3`, the icon `size-6 text-ink-gray-5`),
  the title in `text-base-medium text-ink-gray-8`, then the one button with
  `mt-2`. The icon matches the reason (`lucide-inbox` first use,
  `lucide-list-filter` no results, `lucide-circle-check` nothing left).
- **The empty state sits where the rows would be**, under the header and
  toolbar, which stay so the person can still filter or create.
- **Words**: what happened, in the product's nouns. No tagline under it. If the
  screen seems to need an explanation, the action button usually says it.
- **Loading is a skeleton of the real layout**: the same row height and the
  same columns, 6 to 8 rows of `Skeleton` bars at the widths text would take,
  with `aria-busy="true"`. Never a centred spinner for a list.
- **Small panels empty quietly**: a side-panel section or a popover with
  nothing shows one gray line ("No notifications") centred in its space.

## Excerpt: an empty state with a reason

Adapted from the support desk (`TicketListEmpty.vue`), one component for every reason:

```vue
<div class="flex flex-col items-center justify-center gap-3 py-16 text-center">
  <div class="rounded-full bg-surface-gray-2 p-3 text-ink-gray-5">
    <span class="size-6" :class="copy.icon" aria-hidden="true" />
  </div>
  <p class="text-base-medium text-ink-gray-8">{{ copy.title }}</p>
  <Button v-if="kind === 'No results'" class="mt-2" label="Clear filters" @click="clearFilters" />
  <Button v-else-if="kind === 'First use'" variant="solid" theme="gray" class="mt-2" icon-left="lucide-plus" label="New ticket" @click="$emit('new')" />
</div>
```

A skeleton that matches the rows (`TicketListFrame.vue`):

```vue
<div v-if="loading" class="space-y-3 px-3" aria-busy="true">
  <div v-for="n in 8" :key="n" class="flex items-center gap-4 py-2">
    <Skeleton class="h-4 w-4" />
    <div class="min-w-0 flex-1 space-y-2">
      <Skeleton class="h-4 w-2/3" />
      <Skeleton class="h-3 w-1/3" />
    </div>
    <Skeleton class="h-5 w-20" />
  </div>
</div>
```

## Many items and Long text

Fill Many items with as many records as the real thing carries (40 records,
not 5) so grouping, sticky headers and scrolling get tested. Long text puts a
real long name and a long title in the data so truncation shows. Both are demo
states, not separate pages.
