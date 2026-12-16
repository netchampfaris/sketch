# Cards, boards and grids

## When to use

- **Board**: things move through a few ordered stages and people care which
  stage each is in (a pipeline, an application process, an order's fulfilment,
  a content calendar). Columns are stages; dragging a card changes its stage.
- **Grid of cards**: each item is recognised by a picture or preview (files,
  photos, recipes, rooms, products).
- Otherwise, a list. A card costs three times a row's height.

## The decisions

- **Board**: `flex min-h-0 flex-1 gap-3 overflow-x-auto px-3 pt-5 pb-5
  sm:px-5`, on a route whose shell does not scroll (`DesktopShell
  :scroll="false"`, see app-shell.md), so columns reach the bottom.
- **Column**: `flex w-56 shrink-0 grow max-w-80 flex-col rounded-6
  bg-surface-gray-1`: up to five stages fit a laptop screen before the board
  scrolls sideways. Cards sit in its own vertical `ScrollArea`
  (`viewport-class="space-y-2 px-2 pb-2"`). In dark mode the column drops its
  fill and takes a border (`dark:bg-transparent dark:border`).
- **Column header**: a status dot, the stage name in `text-base-medium`, the
  count in `text-ink-gray-5`, and a ghost `lucide-plus` on the right to add
  straight into that stage.
- **Card**: `group rounded-6 border bg-surface-elevation-1 p-3
  hover:shadow-sm`. Its edge is the border; the fill is only there so it
  reads on the gray column. No shadow at rest, on any screen size.
- **Card content in three short lines**: who or what (a small square logo or
  avatar plus the name in `text-base-medium text-ink-gray-9`), the number
  that matters (`text-base-semibold text-ink-gray-8`) with one category as an
  outline `Badge`, then the owner (avatar and name) and the next date
  (`lucide-calendar size-3.5` plus `text-sm text-ink-gray-5`).
- **Card actions appear on hover**: a ghost `lucide-ellipsis` at
  `opacity-0 group-hover:opacity-100`, always visible on touch
  (`[@media(hover:none)]:opacity-100`).
- **Drag**: the card leaves a dashed slot (`border-2 border-dashed
  border-outline-gray-2 bg-surface-gray-2`) and a lifted copy follows the
  pointer, tilted (`rotate-2 scale-[1.02] shadow-xl`). On touch, a drag starts
  after a 250ms hold so a swipe still scrolls.
- **Grid cards**: `rounded-5 border p-3`, a preview filling the top edge to
  edge, then the name and one line of meta. Two columns on a phone.

## Excerpt: a card's body

Adapted from the sales pipeline (`DealCard.vue`):

```vue
<div class="flex items-center gap-2">
  <Avatar :label="deal.org" :image="logo(deal.org)" size="sm" shape="square" />
  <span class="flex-1 truncate text-base-medium text-ink-gray-9">{{ deal.org }}</span>
  <Button variant="ghost" icon="lucide-ellipsis" label="Deal options" class="opacity-0 transition group-hover:opacity-100 [@media(hover:none)]:opacity-100" />
</div>
<div class="mt-2 flex items-center justify-between">
  <span class="text-base-semibold text-ink-gray-8">{{ money(deal.amount) }}</span>
  <Badge variant="outline" :label="deal.tag" />
</div>
<div class="mt-3 flex items-center justify-between">
  <span class="flex items-center gap-1.5">
    <Avatar :label="owner.name" :image="owner.image" size="sm" />
    <span class="text-sm text-ink-gray-6">{{ owner.name }}</span>
  </span>
  <span class="flex items-center gap-1 text-sm text-ink-gray-5">
    <span class="lucide-calendar size-3.5" aria-hidden="true" />
    {{ dueText(deal) }}
  </span>
</div>
```

A `HoverCard` on the owner shows their role and open count after 300ms: detail
on demand instead of a fourth line.

## States

- **First use**: the columns stay, empty, and the first column holds the one
  empty state (`text-base-medium` title, a solid "New deal" button).
- **Many items**: the column header count is the real total; the column
  scrolls, the page does not.
- **Long text**: names `truncate` on one line; the card never grows a fourth line.
- **Loading**: three `Skeleton class="h-24 rounded-6"` cards per column.

## On a phone

Columns become `max-md:w-[85vw]`: one column and a peek of the next, scrolling
sideways, with Board and List as a `TabButtons` under the header. Cards keep
their border.

## Make it yours

The stages, what the card's three lines say, which number is the bold one,
and whether a stage colour shows. Keep the column, the card and its edge.

## Pitfalls

- A board for things that have no stages, only categories: use a grouped list.
- Every field of the record on the card: three lines, the rest on the record
  page.
- Coloured card backgrounds per stage: the dot in the column header is enough.
