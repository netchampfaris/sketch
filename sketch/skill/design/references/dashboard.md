# Dashboard

## When to use

People come to see how things stand and what needs them, then leave for the
screen where they act. If they mostly act here, it is a list with a summary
on top, not a dashboard.

## Components

- `NumberCard` from `frappe-ui/charts` for every headline number. Never a
  hand-built tile of label, big number and "+12%" line.
- `BarChart`, `LineChart`, `AreaChart`, `DonutChart`, `FunnelChart` from
  `frappe-ui/charts` for anything drawn. Never bars from divs or an SVG of your
  own.
- `ChartCard` from `frappe-ui/charts` around every chart. Never a chart bare on
  the page, never a bordered box of your own around a `ChartCard`.
- `PageHeader` with `Breadcrumbs` and the one primary action; `TabButtons` for
  the period, in the header, not on each card.

## The decisions

- **Page**: `mx-auto w-full max-w-5xl space-y-6 px-3 pt-5 pb-10 sm:px-5`.
- **Order**: the KPI row, then what needs action (a short list), then charts.
- **KPI row**: 3 or 4 `NumberCard`s in `grid grid-cols-2 gap-3 lg:grid-cols-4`.
  Keep it a grid: it stretches every card to the row's height. Cards in a row
  carry the same lines: a `delta` with its `deltaCaption` on all of them or on
  none. `negativeIsBetter` for cost, churn, time taken. At most one card gets a
  `sparkline` or `progress`. The cards bring their own border and tabular
  figures: add no shadow, border or font class.
- **Charts**: in `grid gap-3 lg:grid-cols-2`, each in `<ChartCard class="h-72">`,
  every card in a row the same height. The chart's `title` says the question
  ("Where applicants come from"), its `subtitle` the period, one line.
- **Chart colour**: one calm colour for every single-series chart,
  `var(--chart-sequential-3)`, passed as `palette`, and the same colour for a
  sparkline or progress. Bars `barMaxWidth: 20`. More series, or a highlight,
  is the one accent on the page.
- **Which chart**: named categories (sources, teams, stages) are a
  `horizontal` bar chart, largest first, so every label reads; time runs along
  the bottom (columns or a line). Counts take `yAxis: { integer: true }`.
- **Needs you**: a section `rounded-4 border border-outline-gray-1` (the same
  edge as the cards), a `text-base-semibold` heading with its count in
  `text-ink-gray-5`, at most 5 `divide-y` rows `h-14` (name, then what is
  needed as the meta line), the due date in a fixed `w-24 text-right` column
  coloured by how close it is, and a "View all" ghost `Button`.

## Excerpt

```vue
<script setup lang="ts">
import { NumberCard, BarChart, ChartCard } from 'frappe-ui/charts'

const calm = 'var(--chart-sequential-3)'
const thin = { echartOptions: { barMaxWidth: 20 } }
</script>

<template>
  <div class="grid grid-cols-2 gap-3 lg:grid-cols-4">
    <NumberCard title="Open roles" :value="18" :delta="12" delta-suffix="%" delta-caption="vs last month" :loading="loading" />
    <NumberCard title="Time to hire" :value="23" suffix=" days" :delta="-8" delta-suffix="%" delta-caption="vs last month" negative-is-better :loading="loading" />
    <NumberCard title="Offers accepted" :value="82" suffix="%" :delta="4" delta-suffix=" pts" delta-caption="vs last month" :loading="loading" />
    <NumberCard title="Applicants" :value="1240" :delta="9" delta-suffix="%" delta-caption="vs last month" :sparkline="{ data: weekly, color: calm }" :loading="loading" />
  </div>
  <div class="grid gap-3 lg:grid-cols-2">
    <ChartCard class="h-72">
      <BarChart title="Where applicants come from" subtitle="Last 30 days" :data="bySource" x="source" y="count"
        horizontal :palette="[calm]" :series-config="{ count: thin }" :loading="loading" />
    </ChartCard>
    <ChartCard class="h-72">
      <BarChart title="Hires per week" subtitle="Last 8 weeks" :data="byWeek" x="week" y="hires"
        :palette="[calm]" :series-config="{ hires: thin }" :y-axis="{ integer: true }" :loading="loading" />
    </ChartCard>
  </div>
</template>
```

## States

- **Loading**: `loading` on every `NumberCard` and chart; each keeps its shape.
- **First use**: KPI cards take `:value="null"` (a missing number is not zero);
  the needs-you section becomes a short setup checklist with the primary action.
- **No results**: a chart with no rows draws its own empty state: pass `[]`.
- **Long text**: names in needs-you rows `truncate`; chart titles stay one line.

## On a phone

KPIs stay two columns, needs-you comes right under them, charts go one column.

## Make it yours

Which numbers lead, what counts as "needs you", which question each chart
answers, the period, and whether a greeting opens the page. Keep the structure.
