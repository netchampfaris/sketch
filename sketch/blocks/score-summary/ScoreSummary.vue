<script setup lang="ts">
// Scores from several people: the score, how they split, each criterion, who has rated
// ("3 of 4 submitted"), and what they said. Props default to the sample in data.ts.
import { computed } from 'vue'
import { Avatar, Badge, Button, Divider, Progress, Rating } from 'frappe-ui'
import { criteria as sampleCriteria, panel as samplePanel, reviews as sampleReviews } from './data'

type Review = { name: string; score: number; verdict?: string; when?: string; note?: string; criteria?: number[] }
const props = withDefaults(defineProps<{ reviews?: Review[]; panel?: string[]; criteria?: string[]; max?: number; negative?: string[]; limit?: number }>(), {
  reviews: () => sampleReviews,
  panel: () => samplePanel,
  criteria: () => sampleCriteria,
  max: 5,
  negative: () => ['Reject', 'No hire', 'Decline'],
  limit: 5,
})
const avg = (xs: number[]) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : 0)
const average = computed(() => avg(props.reviews.map((r) => r.score)))
const spread = computed(() => Array.from({ length: props.max }, (_, i) => props.max - i).map((star) => ({ star, count: props.reviews.filter((r) => Math.round(r.score) === star).length })))
const byCriterion = computed(() => props.criteria.map((label, i) => ({ label, avg: avg(props.reviews.map((r) => r.criteria?.[i]).filter((x): x is number => x != null)) })))
const reviewOf = (name: string) => props.reviews.find((r) => r.name === name)
const showAll = defineModel<boolean>('showAll', { default: false })
const shown = computed(() => (showAll.value ? props.reviews : props.reviews.slice(0, props.limit)))
</script>

<template>
  <div v-if="!reviews.length" class="space-y-3">
    <p class="text-p-base text-ink-gray-6">Scores show once the first review is in.</p>
    <div v-for="p in panel" :key="p" class="flex items-center gap-3">
      <Avatar :label="p" size="sm" /><span class="flex-1 truncate text-base text-ink-gray-8">{{ p }}</span><Badge label="Pending" theme="gray" variant="ghost" />
    </div>
  </div>
  <div v-else>
    <div class="flex flex-col gap-6 pb-6 sm:flex-row sm:gap-12">
      <div class="sm:w-44 sm:shrink-0">
        <div class="text-[36px] font-semibold leading-none tabular-nums text-ink-gray-9">{{ average.toFixed(1) }}</div>
        <Rating class="mt-2" :model-value="Math.round(average)" :max="max" disabled size="md" />
        <p class="mt-1 text-p-base text-ink-gray-5">{{ reviews.length }} {{ reviews.length === 1 ? 'review' : 'reviews' }}</p>
        <div v-for="d in spread" :key="d.star" class="mt-1 grid grid-cols-[12px_1fr_20px] items-center gap-2 text-sm tabular-nums text-ink-gray-6">
          <span>{{ d.star }}</span><Progress size="md" :value="(d.count / reviews.length) * 100" /><span class="text-right">{{ d.count }}</span>
        </div>
      </div>
      <div class="min-w-0 flex-1 space-y-6">
        <div v-if="criteria.length" class="space-y-3">
          <h3 class="text-base-medium text-ink-gray-8">Criteria</h3>
          <div v-for="c in byCriterion" :key="c.label" class="grid grid-cols-[minmax(0,10rem)_1fr_2rem] items-center gap-4">
            <span class="truncate text-base text-ink-gray-7">{{ c.label }}</span>
            <Progress size="md" :value="(c.avg / max) * 100" />
            <span class="text-right text-base tabular-nums text-ink-gray-8">{{ c.avg.toFixed(1) }}</span>
          </div>
        </div>
        <div class="space-y-3">
          <h3 class="text-base-medium text-ink-gray-8">Panel <span class="font-normal text-ink-gray-5">{{ reviews.length }} of {{ panel.length }} submitted</span></h3>
          <div v-for="p in panel" :key="p" class="grid grid-cols-[24px_minmax(0,1fr)_auto_2rem] items-center gap-3">
            <Avatar :label="p" size="sm" />
            <span class="truncate text-base text-ink-gray-8">{{ p }}</span>
            <Badge v-if="reviewOf(p)?.verdict" :label="reviewOf(p)!.verdict" :theme="negative.includes(reviewOf(p)!.verdict!) ? 'red' : 'green'" />
            <Badge v-else-if="!reviewOf(p)" label="Pending" theme="gray" variant="ghost" />
            <span v-else />
            <span class="text-right text-base tabular-nums text-ink-gray-8">{{ reviewOf(p)?.score ?? '' }}</span>
          </div>
        </div>
      </div>
    </div>
    <Divider />
    <section class="pt-6">
      <h3 class="flex items-center gap-2 text-base-medium text-ink-gray-8">Reviews <Badge :label="String(reviews.length)" theme="gray" /></h3>
      <div v-for="r in shown" :key="r.name" class="mt-4 flex items-start gap-3">
        <Avatar :label="r.name" size="xl" />
        <div class="min-w-0 flex-1">
          <p class="text-base-medium text-ink-gray-8">{{ r.name }}</p>
          <p v-if="r.note" class="mt-0.5 break-words text-p-base text-ink-gray-7">{{ r.note }}</p>
        </div>
        <div class="flex shrink-0 flex-col items-end gap-1 sm:flex-row sm:items-center sm:gap-3">
          <Rating :model-value="Math.round(r.score)" :max="max" disabled size="sm" />
          <span v-if="r.when" class="text-sm text-ink-gray-5">{{ r.when }}</span>
        </div>
      </div>
      <Button v-if="reviews.length > limit" class="mt-4" variant="ghost" :label="showAll ? 'Show less' : `Show all ${reviews.length}`" @click="showAll = !showAll" />
    </section>
  </div>
</template>
