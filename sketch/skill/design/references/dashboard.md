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
- `ChartCard` from `frappe-ui/charts` around every chart. A chart is never
  drawn bare on the page: the card gives it the border, background and padding
  the `NumberCard`s beside it have.
- The `List` family for "needs you" rows; `Badge` for their status.
- `PageHeader` with `Breadcrumbs` and the one primary action; `TabButtons` or a
  `Select` for the period, in the header, not on each card.

## The decisions

- **Page**: `mx-auto w-full max-w-5xl space-y-6 px-3 pt-5 pb-10 sm:px-5`.
- **Order**: the KPI row first, then what needs action (a short list), then
  charts. The thing people act on beats the thing they admire.
- **KPI row**: 3 or 4 `NumberCard`s in `grid grid-cols-2 gap-3 lg:grid-cols-4`.
  Each takes `title`, `value`, and `delta` with `deltaSuffix="%"` and
  `deltaCaption="vs last month"`. `negativeIsBetter` for cost, churn, time to
  hire. A `sparkline` (`{ data: [...] }`) on at most two cards. `progress`
  (`{ value: 64 }`) for a target.
- **Charts**: in `grid gap-3 lg:grid-cols-2`, each inside a
  `<ChartCard class="h-72">` (the card needs the height; the chart fills it).
  The title is the chart's own `title` prop, so it sits inside the card, never
  a loose heading above it. One chart per question; a title that says the
  question ("Applications by source"), not the measure. A chart already inside
  a bordered section of your own takes `ChartCard :card="false"`, never a box
  in a box.
- **Needs you**: a bordered section `rounded-5 border border-outline-gray-2`
  with a `text-base-semibold` heading and its count in `text-ink-gray-5`, then
  at most 5 rows and a "View all" ghost `Button` to the list.
- Colour comes from the charts' palette and the delta. Cards themselves stay
  gray.

## States

- **Loading**: pass `loading` to every `NumberCard` and chart; each keeps its
  shape. No spinner.
- **First use**: the KPI cards show `:value="null"` (a missing number is not
  zero) and the needs-you area becomes a short setup checklist with the primary
  action.
- A chart with no rows draws its own empty state: pass `[]`, not a message.

## Excerpt

```vue
<script setup lang="ts">
import { NumberCard, BarChart, ChartCard } from 'frappe-ui/charts'
</script>
<template>
  <div class="grid grid-cols-2 gap-3 lg:grid-cols-4">
    <NumberCard title="Open roles" :value="18" :delta="12" delta-suffix="%" delta-caption="vs last month" :loading="loading" />
    <NumberCard title="Time to hire" :value="23" suffix=" days" :delta="-8" delta-suffix="%" negative-is-better :loading="loading" />
    <NumberCard title="Offers accepted" :value="0.82" :format="(v) => Math.round(v * 100) + '%'" :progress="{ value: 82 }" :loading="loading" />
    <NumberCard title="Applicants" :value="1240" :sparkline="{ data: weekly }" :loading="loading" />
  </div>
  <div class="grid gap-3 lg:grid-cols-2">
    <ChartCard class="h-72">
      <BarChart title="Applicants by source" :data="bySource" x="source" y="count" :loading="loading" />
    </ChartCard>
  </div>
</template>
```

## On a phone

The KPI grid stays two columns; charts go one column; the needs-you list leads
the page under the KPIs.

## Leave to the app

Which numbers matter, what counts as "needs you", the period, the voice of the
greeting (or no greeting). The structure above is the floor, not the content.

## Pitfalls

- A KPI tile hand-built from divs, or a chart drawn from divs.
- Six KPIs. Pick the three or four a person acts on.
- A chart floating bare on the page, or under a heading outside its card.
- A bordered box around a `ChartCard`: one edge per surface.
