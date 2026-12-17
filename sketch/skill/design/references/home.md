# Personal home

## When to use

The first page of an app people use for their own work: where they stand
today, what needs them, what is next. Every number leads to an action. If
people come to see how a team or a business is doing, build `dashboard.md`.

## The decisions

- **Narrow column** `max-w-3xl`, no charts, no icon-tile page header: a
  greeting and the date open it. Something shared about today (who is out)
  can sit on the right of the greeting.
- **One strip of 2 to 4 numbers in one bordered box**, cells divided by
  hairlines. Each cell: a label, the number, one subtle button that acts on
  it. The buttons sit at the foot (`mt-auto`), so they line up.
- **Sections titled with their count** and, only when there are more rows
  than shown, a ghost "View all" on the right. At most 5 rows each.
- **Rows**: a face or icon, a title, a gray meta line, and on the right when
  it is due, amber when close. `mt-12` between sections: the gap is the divider.

## Excerpt

```vue
<script setup lang="ts">
import { Avatar, Badge, Button } from 'frappe-ui'

const today = new Date().toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' })
const stats = [
  { label: 'Open tasks', value: 7, action: 'View tasks', icon: 'lucide-list-checks' },
  { label: 'Hours this week', value: '22h 30m', action: 'Log time', icon: 'lucide-clock' },
  { label: 'Overdue', value: 2, action: 'Review', icon: 'lucide-alarm-clock' },
]
const reviews = [
  { id: 1, title: 'Homepage copy, version 3', who: 'Priya Nair', meta: 'Website refresh', due: 'Today', soon: true },
  { id: 2, title: 'Q4 budget for the events team', who: 'Tom Berg', meta: 'Finance', due: 'Tomorrow', soon: true },
  { id: 3, title: 'New supplier contract', who: 'Ana Lima', meta: 'Procurement', due: 'Fri' },
]
const reviewTotal = 14
</script>

<template>
  <div class="mx-auto w-full max-w-3xl px-3 pt-8 pb-10 sm:px-5">
    <h1 class="text-lg-semibold text-ink-gray-9">Good morning, Maya</h1>
    <p class="mt-1 text-p-base text-ink-gray-5">{{ today }}</p>

    <div class="mt-4 flex flex-col divide-y divide-outline-gray-1 rounded-5 border border-outline-gray-1 sm:flex-row sm:divide-x sm:divide-y-0">
      <div v-for="s in stats" :key="s.label" class="flex min-w-0 flex-1 flex-col px-4 py-3.5">
        <div class="truncate text-sm text-ink-gray-5">{{ s.label }}</div>
        <div class="mt-1.5 text-2xl-semibold tabular-nums text-ink-gray-9">{{ s.value }}</div>
        <div class="mt-auto pt-3"><Button :label="s.action" :icon-left="s.icon" /></div>
      </div>
    </div>

    <section class="mt-12">
      <div class="mb-2 flex min-h-8 items-center gap-2">
        <h2 class="text-base-semibold text-ink-gray-9">Needs your review</h2>
        <Badge theme="gray" :label="String(reviewTotal)" />
        <Button v-if="reviewTotal > reviews.length" class="ml-auto" variant="ghost" label="View all" icon-right="lucide-arrow-right" />
      </div>
      <div class="divide-y divide-outline-gray-1 rounded-5 border border-outline-gray-1">
        <RouterLink v-for="r in reviews" :key="r.id" :to="`/reviews/${r.id}`" class="flex items-center gap-3 px-4 py-2.5 hover:bg-surface-gray-1">
          <Avatar :label="r.who" size="lg" />
          <div class="min-w-0 flex-1">
            <div class="truncate text-base text-ink-gray-8">{{ r.title }}</div>
            <div class="truncate text-sm text-ink-gray-5">{{ r.who }} · {{ r.meta }}</div>
          </div>
          <span class="shrink-0 text-sm" :class="r.soon ? 'text-ink-amber-6' : 'text-ink-gray-5'">{{ r.due }}</span>
        </RouterLink>
      </div>
    </section>
    <!-- More sections, two up on desktop: <div class="mt-12 grid gap-12 md:grid-cols-2 md:gap-8"> -->
  </div>
</template>
```

## States

- **First use**: the strip shows its labels with "None yet" and the buttons;
  each section becomes a dashed box with one line ("Nothing needs you").
- **Nothing left**: "You're all caught up" in the section, not an empty box.
- **Many items**: the count says 214, the section still shows 5 and View all.
- **Long text**: titles and meta lines `truncate`; the greeting wraps.

## On a phone

The strip stacks one cell per row; sections go one column; rows keep `py-2.5`.

## Make it yours

Which numbers lead and what each button does, the sections and their order,
the greeting's voice. Keep the column, the strip and the counted sections.
