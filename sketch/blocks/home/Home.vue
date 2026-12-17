<script setup lang="ts">
// A personal home: a greeting and the date, one strip of numbers that each carry an
// action, then sections titled with their count. Every prop defaults to the sample in
// data.ts; pass your own, or edit data.ts.
import { Avatar, Badge, Button } from 'frappe-ui'
import { greeting as sampleGreeting, sections as sampleSections, stats as sampleStats } from './data'

type Stat = { label: string; value: string | number; action?: { label: string; icon?: string; route?: string; onClick?: () => void }; tone?: 'red' | 'amber' }
type Row = { id: string | number; title: string; meta?: string; who?: string; icon?: string; right?: string; soon?: boolean; to?: string }
type Section = { title: string; count?: number; rows: Row[]; viewAll?: string; empty?: string }

const props = withDefaults(defineProps<{ greeting?: string; date?: string; stats?: Stat[]; sections?: Section[]; limit?: number }>(), {
  greeting: sampleGreeting,
  date: () => new Date().toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' }),
  stats: () => sampleStats,
  sections: () => sampleSections,
  limit: 5,
})
const tone = (t?: string) => (t === 'red' ? 'text-ink-red-5' : t === 'amber' ? 'text-ink-amber-6' : 'text-ink-gray-9')
</script>

<template>
  <div class="mx-auto w-full max-w-3xl px-3 pt-8 pb-10 sm:px-5">
    <div class="flex flex-wrap items-start gap-x-6 gap-y-3">
      <div class="min-w-0 flex-1">
        <h1 class="break-words text-lg-semibold text-ink-gray-9">{{ props.greeting }}</h1>
        <p class="mt-1 text-p-base text-ink-gray-5">{{ props.date }}</p>
      </div>
      <slot name="aside" />
    </div>

    <div v-if="props.stats.length" class="mt-4 flex flex-col divide-y divide-outline-gray-1 rounded-5 border border-outline-gray-1 sm:flex-row sm:divide-x sm:divide-y-0">
      <div v-for="s in props.stats" :key="s.label" class="flex min-w-0 flex-1 flex-col px-4 py-3.5">
        <div class="truncate text-sm text-ink-gray-5">{{ s.label }}</div>
        <div class="mt-1.5 truncate text-2xl-semibold tabular-nums" :class="tone(s.tone)">{{ s.value }}</div>
        <div v-if="s.action" class="mt-auto pt-3">
          <Button :label="s.action.label" :icon-left="s.action.icon" :route="s.action.route" @click="s.action.onClick?.()" />
        </div>
      </div>
    </div>

    <slot />

    <div class="mt-12 grid gap-12 md:grid-cols-2 md:gap-8">
      <section v-for="(sec, i) in props.sections" :key="sec.title" :class="i === 0 && 'md:col-span-2'">
        <div class="mb-2 flex min-h-8 items-center gap-2">
          <h2 class="text-base-semibold text-ink-gray-9">{{ sec.title }}</h2>
          <Badge v-if="sec.count ?? sec.rows.length" theme="gray" class="tabular-nums" :label="String(sec.count ?? sec.rows.length)" />
          <Button v-if="sec.viewAll && (sec.count ?? sec.rows.length) > props.limit" class="ml-auto" variant="ghost" label="View all" icon-right="lucide-arrow-right" :route="sec.viewAll" />
        </div>
        <div v-if="!sec.rows.length" class="rounded-5 border border-dashed border-outline-gray-2 px-4 py-8 text-center text-p-base text-ink-gray-5">
          {{ sec.empty || "You're all caught up" }}
        </div>
        <div v-else class="divide-y divide-outline-gray-1 rounded-5 border border-outline-gray-1">
          <component :is="r.to ? 'RouterLink' : 'div'" v-for="r in sec.rows.slice(0, props.limit)" :key="r.id" :to="r.to" class="flex items-center gap-3 px-4 py-2.5" :class="r.to && 'hover:bg-surface-gray-1'">
            <Avatar v-if="r.who" :label="r.who" size="lg" />
            <Avatar v-else-if="r.icon" size="lg"><span :class="[r.icon, 'size-4']" /></Avatar>
            <div class="min-w-0 flex-1">
              <div class="truncate text-base text-ink-gray-8">{{ r.title }}</div>
              <div v-if="r.meta" class="truncate text-sm text-ink-gray-5">{{ r.meta }}</div>
            </div>
            <span v-if="r.right" class="shrink-0 text-sm tabular-nums" :class="r.soon ? 'text-ink-amber-6' : 'text-ink-gray-5'">{{ r.right }}</span>
          </component>
        </div>
      </section>
    </div>
  </div>
</template>
