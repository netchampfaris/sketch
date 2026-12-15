# From desktop to phone

## Contents

- When to use
- One screen or two
- Shell and header
- Lists
- Menus become sheets
- Selection
- Record pages
- Details that make it feel native

## When to use

Every prototype is checked at 390 wide. Design the phone version of each
screen on purpose; don't let the desktop layout squeeze.

## One screen or two

- **One responsive screen** when the desktop layout is a single column with
  a toolbar (a queue, an inbox): the same component, `max-md:` classes and
  `useMediaQuery('(min-width: 768px)')` for the parts that swap.
- **Two layouts behind one route** when the desktop has panes that make no
  sense on a phone (a board with a side panel, a list beside a record): a small
  page that renders the desktop or the phone component by width.

```vue
<script setup>
import { useMediaQuery } from '@vueuse/core'
import Desktop from './DealsDesktop.vue'
import Phone from './DealsMobile.vue'

const wide = useMediaQuery('(min-width: 768px)')
</script>

<template>
  <Desktop v-if="wide" v-bind="$attrs" />
  <Phone v-else v-bind="$attrs" />
</template>
```

## Shell and header

- `MobileShell`, with a `MobileNav` tab bar on top-level screens only (see
  app-shell.md). A pushed screen hides the tab bar.
- `PageHeaderMobile`: the screen's name centred; one ghost icon button each
  side. Top level: views or menu on the left, new on the right. Pushed screen:
  `lucide-chevron-left` Back on the left, `lucide-ellipsis` on the right, and a
  short title (the id, not the whole subject).

```vue
<PageHeaderMobile :title="view">
  <template #prefix>
    <Button variant="ghost" icon="lucide-panel-left" label="Views" @click="viewsOpen = true" />
  </template>
  <template #suffix>
    <Button variant="ghost" icon="lucide-square-pen" label="New ticket" @click="newOpen = true" />
  </template>
</PageHeaderMobile>
```

## Lists

- Columns collapse into the title cell: title (bold if it needs attention,
  `line-clamp-2`), meta line, then one line with the one or two properties that
  matter most (a deadline badge, a state dot and word) and the time on the
  right. Everything else is on the record page.
- The table header disappears; the toolbar's filters scroll sideways on their
  own line.
- Rows pad (`py-3`) instead of a fixed height, and press in on touch
  (`active:scale-[0.98]` at 100ms) with a rounded fill.

## Menus become sheets

Every `Dropdown` that would open from a small trigger becomes a `BottomSheet`
of rows on a phone: `h-11` rows, a `size-5` icon in gray, the label
`text-lg text-ink-gray-8`, destructive rows in red, groups split by a
`border-t`. Build it from the same `options` array the desktop menu uses, so
the two never drift.

## Selection

No checkboxes at rest. A long press on a row starts selecting with that row
ticked; the checkbox column then slides in on every row (160ms, out in 120ms),
a tap toggles instead of opening, and the header becomes "3 selected" with
Cancel (`lucide-x`) on the left and the bulk actions in a sheet on the right.

## Record pages

One column in reading order: title (`text-lg-semibold`, up to 3 lines), the
key fields as a card (`rounded-5 bg-surface-elevation-1 p-4 shadow-sm`), then
description, sub-items, activity. Field rows are taller (`h-10`). Tabs scroll
sideways with a fade at the right edge. A composer is pinned at the bottom.

## Details that make it feel native

- No tooltips on a phone: a tap would pin them open.
- Actions that appear on hover on desktop are always visible on touch
  (`[@media(hover:none)]:opacity-100`).
- Icon buttons in the header are `size="lg"` (40px, the largest `Button`).
- For the platform fixes (input zoom, viewport height, tap highlight), see
  phone-web.md.
