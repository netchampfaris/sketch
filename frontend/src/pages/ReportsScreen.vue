<script setup lang="ts">
/**
 * /reports: how many came, from where, how many signed in, made a first prototype and came back.
 *
 * System Manager only. `sketch/www/sketch.py` answers anybody else with the site's not-found page, and
 * `sketch.api.reports` refuses them too, so this screen never meets a reader it should not have. The account menu
 * offers it to a System Manager only (`AppTopBar.vue`).
 *
 * One read per period and source (`sketch.api.reports`, which is `sketch.analytics.report`): the Desk reports read
 * the same module, so the two cannot disagree. The period and source live in the address (`?days=30&source=x`), so a
 * link keeps them.
 *
 * States: Loading draws each card and chart's own placeholder; First use (no visits in the period) keeps every card at
 * 0 and says so in one line; a source with nothing in the period keeps the layout and draws zeros; Error is one line
 * and Retry.
 */
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Button, Select, Skeleton, TabButtons, useCall } from 'frappe-ui'
import { BarChart, ChartCard, FunnelChart, NumberCard, useChartTokens } from 'frappe-ui/charts'
import { errorText, method, session, sessionSettled } from '../store'
import {
  change,
  delta,
  deltaCaption,
  duration,
  longDate,
  percent,
  PERIODS,
  sourceLabel,
  sourceOptions,
  type Report,
  type ReportDays,
} from '../reports'

const route = useRoute()
const router = useRouter()

/** The period in the address, 7 days when it names none or one the page does not offer. */
const days = computed<ReportDays>({
  get: () => {
    const asked = Number(route.query.days)
    return (PERIODS.find((period) => period.value === asked)?.value ?? 7) as ReportDays
  },
  set: (value) => setQuery({ days: value === 7 ? undefined : String(value) }),
})

const source = computed<string>({
  get: () => (typeof route.query.source === 'string' ? route.query.source : ''),
  set: (value) => setQuery({ source: value || undefined }),
})

function setQuery(change: Record<string, string | undefined>): void {
  router.replace({ query: { ...route.query, ...change } })
}

const report = useCall<Report, { days: ReportDays; source: string }>({
  url: method('reports'),
  immediate: false,
})

function load(): void {
  report.submit({ days: days.value, source: source.value }).catch(() => {})
}

/** A reader who is not a System Manager reached this route inside the app: load the page, which the server refuses. */
const allowed = computed(() => !sessionSettled.value || Boolean(session.data?.is_system_manager))
watch(allowed, (yes) => {
  if (!yes) window.location.replace(route.fullPath)
}, { immediate: true })

watch([days, source], load, { immediate: true })

const data = computed(() => report.data ?? null)
/** Placeholders on the first read only. A change of period keeps the last numbers, dimmed, until the new ones land. */
const loading = computed(() => report.loading && !data.value)
const refreshing = computed(() => report.loading && Boolean(data.value))
const failed = computed(() => (report.error && !report.loading ? errorText(report.error) : ''))

const periodLabel = computed(() => PERIODS.find((period) => period.value === days.value)?.label ?? '')
const caption = computed(() => deltaCaption(days.value))
const summary = computed(() => data.value?.summary ?? { visitors: 0, signed_in: 0, first_prototype: 0, came_back: 0 })
const noVisits = computed(() => Boolean(data.value) && summary.value.visitors === 0)

const cards = computed(() => {
  const found = data.value
  const totals = summary.value
  const change = (key: keyof Report['summary']) => (found ? delta(key, found) : null)
  return [
    { title: 'Visitors', value: totals.visitors, delta: change('visitors'), share: '' },
    {
      title: 'Signed in',
      value: totals.signed_in,
      delta: change('signed_in'),
      share: `${percent(totals.signed_in, totals.visitors)} of visitors`,
    },
    {
      title: 'First prototype',
      value: totals.first_prototype,
      delta: change('first_prototype'),
      share: `${percent(totals.first_prototype, totals.signed_in)} of signups`,
      hint: 'Made a first prototype within a day of signing up',
    },
    {
      title: 'Came back',
      value: totals.came_back,
      delta: change('came_back'),
      share: `${percent(totals.came_back, totals.signed_in)} of signups`,
      hint: 'Active again within 7 days of signing up',
    },
  ]
})

const sources = computed(() => sourceOptions(data.value?.sources ?? [], source.value))
const funnel = computed(() => data.value?.funnel ?? [])
const grain = computed(() => (data.value?.charts.grain === 'week' ? 'week' : 'day'))
const visitorSeries = computed(() => data.value?.charts.sources ?? [])
const tableRows = computed(() => data.value?.sources ?? [])

/**
 * Each series reads as the picker and the table name it ("LinkedIn", "Direct"). Other (the smaller sources and the
 * people whose source is not known) and Direct name no one place, so they draw in greys, Other the lighter, and leave
 * the chart colors to the named sources. The server puts them last. A picked Not known keeps Other's grey.
 */
const { tokens: chartTokens } = useChartTokens(ref())
const plainColors = computed(() => {
  chartTokens.value // re-read when the theme flips
  const read = (name: string, fallback: string) =>
    getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback
  const light = read('--ink-gray-3', '#c7c7c7')
  return { direct: read('--ink-gray-5', '#7c7c7c'), Other: light, unknown: light } as Record<string, string>
})
const visitorLabels = computed(() =>
  Object.fromEntries(
    visitorSeries.value.map((name) => [name, { label: sourceLabel(name), color: plainColors.value[name] }]),
  ),
)

/** People come in whole numbers: no 0.5 tick. */
const COUNT_AXIS = { echartOptions: { minInterval: 1 } }

/**
 * Opens of a Prototype's Viewer, split by who opened it. "Signed in" and "Guests" are both people other than the
 * owner, which is who the Most viewed list counts.
 */
const VIEW_KINDS = [
  { label: 'By the owner', key: 'owner' },
  { label: 'Others, signed in', key: 'others' },
  { label: 'Guests', key: 'guests' },
] as const

const TONES = { up: 'text-ink-green-7', down: 'text-ink-red-7', flat: 'text-ink-gray-6' }
const ARROWS = { up: 'lucide-arrow-up-right', down: 'lucide-arrow-down-right', flat: '' }

const PEOPLE_SERIES = {
  signups: { label: 'Signups' },
  first_prototypes: { label: 'First prototypes' },
}
</script>

<template>
  <div class="px-3 pb-16 pt-8 sm:px-5">
    <div class="flex flex-wrap items-start justify-between gap-x-6 gap-y-4">
      <div class="min-w-0">
        <h1 class="text-[28px] font-semibold leading-tight tracking-[-0.01em] text-ink-gray-9">Reports</h1>
        <p class="mt-1 text-p-sm text-ink-gray-5">
          Visits and sources count from {{ longDate(data?.visits_since ?? '2026-12-16') }}. Earlier people show as
          Not known, and on the chart under Other.
        </p>
      </div>
      <div class="flex w-full flex-wrap items-center gap-2 sm:w-auto">
        <TabButtons v-model="days" :options="PERIODS" size="sm" />
        <Select v-model="source" :options="sources" class="w-full sm:w-44" size="sm">
          <template #item-suffix="{ option }">
            <span v-if="option.count !== undefined" class="ml-auto pl-3 tabular-nums text-ink-gray-5">
              {{ option.count }}
            </span>
          </template>
        </Select>
      </div>
    </div>

    <!-- Error: one line and a way to try again. Nothing below it would be true. -->
    <div v-if="failed" class="mt-10 flex flex-wrap items-center gap-3">
      <p class="text-p-base text-ink-gray-7">Couldn't load the reports. {{ failed }}</p>
      <Button label="Retry" @click="load" />
    </div>

    <div v-else class="transition-opacity" :class="{ 'opacity-60': refreshing }">
      <div class="mt-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
        <NumberCard
          v-for="card in cards"
          :key="card.title"
          :title="card.title"
          :value="card.value"
          :delta-caption="card.delta === null ? '' : caption"
          :loading="loading"
        >
          <template v-if="card.hint" #title-suffix>
            <span :title="card.hint" class="lucide-info hidden size-3.5 text-ink-gray-4 sm:inline-block" aria-hidden="true" />
          </template>
          <!-- A phone's card is half the screen: the share keeps its number and drops its words there. -->
          <template v-if="card.share && !loading" #actions>
            <span class="whitespace-nowrap text-sm tabular-nums text-ink-gray-5" :title="card.share">
              <span class="sm:hidden">{{ card.share.split(' ')[0] }}</span>
              <span class="hidden sm:inline">{{ card.share }}</span>
            </span>
          </template>
          <!-- The change is signed ("+75", "−12", "No change") so it never reads as a second total. -->
          <template #caption="{ caption: text }">
            <span v-if="text && change(card.delta)" :title="`${change(card.delta)!.text} ${text}`" class="flex min-w-0 items-center gap-1">
              <span
                v-if="ARROWS[change(card.delta)!.tone]"
                class="size-4 shrink-0"
                :class="[ARROWS[change(card.delta)!.tone], TONES[change(card.delta)!.tone]]"
                aria-hidden="true"
              />
              <span class="shrink-0 whitespace-nowrap text-sm-medium tabular-nums" :class="TONES[change(card.delta)!.tone]">
                {{ change(card.delta)!.text }}
              </span>
              <span class="truncate text-ink-gray-5">
                <span class="sm:hidden">vs previous</span>
                <span class="hidden sm:inline">{{ text }}</span>
              </span>
            </span>
          </template>
        </NumberCard>
      </div>

      <!-- First use: the cards already read 0, and this says why. -->
      <p v-if="noVisits" class="mt-3 text-p-sm text-ink-gray-5">No visits yet in this period.</p>

      <div class="mt-3 grid gap-3 lg:grid-cols-2">
        <ChartCard class="h-80">
          <BarChart
            :title="grain === 'week' ? 'Visitors per week' : 'Visitors per day'"
            subtitle="By the source they first came from"
            :data="data?.charts.visitors ?? []"
            x="date"
            :y="visitorSeries.length ? visitorSeries : ['visitors']"
            :series-config="visitorLabels"
            :y-axis="COUNT_AXIS"
            stacked
            palette="categorical"
            :loading="loading"
            :card="false"
          />
        </ChartCard>
        <ChartCard class="h-80">
          <BarChart
            title="Signups and first prototypes"
            :subtitle="grain === 'week' ? 'Per week' : 'Per day'"
            :data="data?.charts.people ?? []"
            x="date"
            :y="['signups', 'first_prototypes']"
            :series-config="PEOPLE_SERIES"
            :y-axis="COUNT_AXIS"
            palette="categorical"
            :loading="loading"
            :card="false"
          />
        </ChartCard>
      </div>

      <div class="mt-3 grid gap-3 lg:grid-cols-2">
        <!-- The funnel beside Sources. Step names wrap rather than cut off at half width; a phone scrolls it. -->
        <ChartCard class="overflow-x-auto">
          <div class="funnel h-full min-h-64 min-w-[560px] lg:min-w-0">
            <FunnelChart
              title="Funnel"
              :subtitle="`${periodLabel}. Under each step: its share of visitors`"
              :data="funnel"
              category="step"
              value="count"
              :loading="loading"
              :card="false"
            />
          </div>
        </ChartCard>

        <!-- Sources: every source in the period, whatever the picker holds; the picked one is lit. -->
        <ChartCard>
          <h2 class="text-p-base text-ink-gray-8">Sources</h2>
          <p class="text-p-sm text-ink-gray-5">Where people first came from</p>
          <div class="-mx-4 mt-2 overflow-x-auto px-4">
            <table class="w-full min-w-[520px] text-sm">
              <thead>
                <tr class="text-left text-ink-gray-5">
                  <th class="py-2 pr-3 font-normal">Source</th>
                  <th class="py-2 pr-3 text-right font-normal">Visitors</th>
                  <th class="py-2 pr-3 text-right font-normal">Clicked sign in</th>
                  <th class="py-2 pr-3 text-right font-normal">Signed in</th>
                  <th class="py-2 pr-3 text-right font-normal">Signup rate</th>
                  <th class="py-2 text-right font-normal">First prototype</th>
                </tr>
              </thead>
              <tbody v-if="loading">
                <tr v-for="index in 4" :key="index">
                  <td colspan="6" class="py-1.5"><Skeleton class="h-5 w-full rounded-3" /></td>
                </tr>
              </tbody>
              <tbody v-else-if="tableRows.length">
                <tr
                  v-for="row in tableRows"
                  :key="row.source"
                  class="border-t border-outline-gray-1 tabular-nums"
                  :class="row.source === source ? 'bg-surface-gray-2' : ''"
                >
                  <td class="py-2 pr-3 text-ink-gray-8">{{ sourceLabel(row.source) }}</td>
                  <td class="py-2 pr-3 text-right text-ink-gray-8">{{ row.visitors }}</td>
                  <td class="py-2 pr-3 text-right text-ink-gray-8">{{ row.clicked }}</td>
                  <td class="py-2 pr-3 text-right text-ink-gray-8">{{ row.signed_up }}</td>
                  <td class="py-2 pr-3 text-right text-ink-gray-6">{{ row.visitors ? percent(row.signed_up, row.visitors) : '—' }}</td>
                  <td class="py-2 text-right text-ink-gray-8">{{ row.prototype }}</td>
                </tr>
              </tbody>
              <tbody v-else>
                <tr class="border-t border-outline-gray-1">
                  <td colspan="6" class="py-6 text-center text-ink-gray-5">No visitors in this period</td>
                </tr>
              </tbody>
            </table>
          </div>
        </ChartCard>
      </div>

      <div class="mt-3 grid gap-3 sm:grid-cols-3">
        <NumberCard
          title="Time to first prototype"
          :value="data?.median_minutes === null || data?.median_minutes === undefined ? null : duration(data.median_minutes)"
          :delta-caption="data ? `Median of ${data.made_prototype} ${data.made_prototype === 1 ? 'person' : 'people'}` : ''"
          :loading="loading"
        >
          <template #empty>
            <div class="text-3xl-semibold text-ink-gray-4">—</div>
            <div class="text-sm text-ink-gray-5">Nobody made a prototype yet</div>
          </template>
        </NumberCard>
        <NumberCard
          title="Token but no agent connected"
          :value="data?.stalled ?? 0"
          delta-caption="Signed up, copied a token, agent never called"
          :loading="loading"
        />
        <ChartCard>
          <div class="text-sm text-ink-gray-5">Prototype opens</div>
          <div v-if="loading" class="mt-2"><Skeleton class="h-9 w-full rounded-4" /></div>
          <dl v-else class="mt-1.5 grid grid-cols-3 gap-2">
            <div v-for="kind in VIEW_KINDS" :key="kind.key">
              <dd class="text-xl-semibold tabular-nums text-ink-gray-9">{{ data?.views[kind.key] ?? 0 }}</dd>
              <dt class="text-sm text-ink-gray-5">{{ kind.label }}</dt>
            </div>
          </dl>
        </ChartCard>
      </div>

      <!-- The ten public prototypes people other than the owner opened most. Each opens its Viewer in a new tab. -->
      <ChartCard class="mt-3">
        <h2 class="text-p-base text-ink-gray-8">Most viewed public prototypes</h2>
        <p class="text-p-sm text-ink-gray-5">Opens by anyone but the owner: others signed in and guests together</p>
        <div class="-mx-4 mt-2 overflow-x-auto px-4">
          <table class="w-full min-w-[480px] text-sm">
            <thead>
              <tr class="text-left text-ink-gray-5">
                <th class="py-2 pr-3 font-normal">Prototype</th>
                <th class="py-2 pr-3 font-normal">Owner</th>
                <th class="py-2 pr-3 text-right font-normal">Opens</th>
                <th class="py-2 text-right font-normal">Unique viewers</th>
              </tr>
            </thead>
            <tbody v-if="loading">
              <tr v-for="index in 3" :key="index">
                <td colspan="4" class="py-1.5"><Skeleton class="h-5 w-full rounded-3" /></td>
              </tr>
            </tbody>
            <tbody v-else-if="data?.top_viewed.length">
              <tr v-for="row in data.top_viewed" :key="row.url" class="border-t border-outline-gray-1 tabular-nums">
                <td class="max-w-0 py-2 pr-3">
                  <a :href="row.url" target="_blank" rel="noopener" class="block truncate text-ink-gray-8 hover:underline">
                    {{ row.title }}
                  </a>
                </td>
                <td class="py-2 pr-3 text-ink-gray-6">{{ row.owner }}</td>
                <td class="py-2 pr-3 text-right text-ink-gray-8">{{ row.opens }}</td>
                <td class="py-2 text-right text-ink-gray-8">{{ row.viewers }}</td>
              </tr>
            </tbody>
            <tbody v-else>
              <tr class="border-t border-outline-gray-1">
                <td colspan="4" class="py-6 text-center text-ink-gray-5">No public prototype was opened in this period</td>
              </tr>
            </tbody>
          </table>
        </div>
      </ChartCard>
    </div>
  </div>
</template>

<style scoped>
/* The funnel's step names wrap instead of cutting off, so every name reads at half width.
   Each name keeps two lines' room so every count sits on one baseline. */
.funnel :deep(.truncate.text-sm) {
  white-space: normal;
  min-height: 2lh;
}
</style>
