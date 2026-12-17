# Scores and reviews

## Contents

- the decisions, excerpt, states, phone


## When to use

Anything several people rate: interview panels, vendor bids, grant
applications, design critiques, product reviews. The page answers, in order:
what is the score, how sure is it (how many have rated, how they split), how
does it break down, and what did people say.

## The decisions

- **The score leads**, large (`text-[36px] font-semibold`), stars under it,
  then "3 reviews". A distribution of 5 to 1 under that: `Progress` bars with
  the count on the right.
- **Each criterion is a row**: name, a `Progress` bar, the average, in a grid
  so the bars line up (`grid-cols-[minmax(0,10rem)_1fr_2rem]`).
- **Who has rated**: "Panel" with "3 of 4 submitted", each person with their
  verdict `Badge` and score; the missing one reads "Pending".
- **Reviews** under a `Divider`, titled with a count `Badge`: face, name, the
  note, and the stars and time on the right.
- Gray bars only. Colour goes to the verdict (`green` pass, `red` no).

## Excerpt

```vue
<script setup lang="ts">
import { Avatar, Badge, Divider, Progress, Rating } from 'frappe-ui'

const reviews = [
  { name: 'Lena Ortiz', score: 4, verdict: 'Shortlist', when: '2 hours ago', note: 'Clear delivery plan and the best rates on the northern routes.' },
  { name: 'Sam Okafor', score: 3, verdict: 'Shortlist', when: 'Yesterday', note: 'Fine on price. Their support hours do not cover our night shift.' },
  { name: 'Mei Chen', score: 2, verdict: 'Reject', when: 'Yesterday', note: 'Two late deliveries in the trial week.' },
]
const panel = ['Lena Ortiz', 'Sam Okafor', 'Mei Chen', 'Raj Patel']
const criteria = [{ label: 'Price', avg: 3.7 }, { label: 'Reliability', avg: 2.3 }, { label: 'Support', avg: 3.3 }]
const average = 3.0
const spread = [5, 4, 3, 2, 1].map((star) => ({ star, count: reviews.filter((r) => r.score === star).length }))
const reviewOf = (name: string) => reviews.find((r) => r.name === name)
</script>

<template>
  <div class="flex flex-col gap-6 pb-6 sm:flex-row sm:gap-12">
    <div class="sm:w-44 sm:shrink-0">
      <div class="text-[36px] font-semibold leading-none tabular-nums text-ink-gray-9">{{ average.toFixed(1) }}</div>
      <Rating class="mt-2" :model-value="Math.round(average)" disabled size="md" />
      <p class="mt-1 text-p-base text-ink-gray-5">{{ reviews.length }} reviews</p>
      <div v-for="d in spread" :key="d.star" class="mt-1 grid grid-cols-[12px_1fr_20px] items-center gap-2 text-sm tabular-nums text-ink-gray-6">
        <span>{{ d.star }}</span><Progress size="md" :value="(d.count / reviews.length) * 100" /><span class="text-right">{{ d.count }}</span>
      </div>
    </div>
    <div class="min-w-0 flex-1 space-y-6">
      <div class="space-y-3">
        <h3 class="text-base-medium text-ink-gray-8">Criteria</h3>
        <div v-for="c in criteria" :key="c.label" class="grid grid-cols-[minmax(0,10rem)_1fr_2rem] items-center gap-4">
          <span class="truncate text-base text-ink-gray-7">{{ c.label }}</span>
          <Progress size="md" :value="(c.avg / 5) * 100" />
          <span class="text-right text-base tabular-nums text-ink-gray-8">{{ c.avg.toFixed(1) }}</span>
        </div>
      </div>
      <div class="space-y-3">
        <h3 class="text-base-medium text-ink-gray-8">Panel <span class="font-normal text-ink-gray-5">{{ reviews.length }} of {{ panel.length }} submitted</span></h3>
        <div v-for="p in panel" :key="p" class="grid grid-cols-[24px_minmax(0,1fr)_auto_2rem] items-center gap-3">
          <Avatar :label="p" size="sm" />
          <span class="truncate text-base text-ink-gray-8">{{ p }}</span>
          <Badge v-if="reviewOf(p)" :label="reviewOf(p).verdict" :theme="reviewOf(p).verdict === 'Reject' ? 'red' : 'green'" />
          <Badge v-else label="Pending" theme="gray" variant="ghost" />
          <span class="text-right text-base tabular-nums text-ink-gray-8">{{ reviewOf(p)?.score ?? '' }}</span>
        </div>
      </div>
    </div>
  </div>
  <Divider />
  <section class="pt-6">
    <h3 class="flex items-center gap-2 text-base-medium text-ink-gray-8">Reviews <Badge :label="String(reviews.length)" theme="gray" /></h3>
    <div v-for="r in reviews" :key="r.name" class="mt-4 flex items-start gap-3">
      <Avatar :label="r.name" size="xl" />
      <div class="min-w-0 flex-1">
        <p class="text-base-medium text-ink-gray-8">{{ r.name }}</p>
        <p class="mt-0.5 text-p-base text-ink-gray-7">{{ r.note }}</p>
      </div>
      <div class="flex shrink-0 flex-col items-end gap-1 sm:flex-row sm:items-center sm:gap-3">
        <Rating :model-value="r.score" disabled size="sm" />
        <span class="text-sm text-ink-gray-5">{{ r.when }}</span>
      </div>
    </div>
  </section>
</template>
```

## States

- **First use**: no reviews yet: the panel list with every person "Pending"
  and one line, "Scores show once the first review is in". No zero score.
- **Long text**: notes wrap (`text-p-base`); names truncate.
- **Many items**: show 5 reviews and a "Show all 23" ghost button.

## On a phone

The score block stacks above the criteria and panel; review rows put the
stars under the time.

## Make it yours

What is scored, the criteria, the verdict words, whether stars or a 1 to 10
number. Keep the order: score, spread, breakdown, who, what they said.
