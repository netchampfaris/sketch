<script setup lang="ts">
// A queue of things to decide, split in two: groups with their counts on the left, the open
// item on the right as who asks, what, the facts that decide it in one row, and the actions.
// A decision removes the item and opens the next one. On a phone the list and the item are
// two screens with Back. Use it in a panes route (meta: { panes: true }).
import { computed, ref, watch } from 'vue'
import { useMediaQuery } from '@vueuse/core'
import { Alert, Avatar, Button, TabButtons } from 'frappe-ui'
import { groups as sample, tabs as sampleTabs } from './data'

type Item = { id: string; from: string; kind: string; title: string; preview?: string; right?: string; urgent?: boolean; facts?: { label: string; value: string }[]; alert?: string; note?: string; actions?: string[] }
type Group = { label: string; items: Item[] }
const props = withDefaults(defineProps<{ groups?: Group[]; tabs?: { label: string; value: string }[] }>(), { groups: () => sample, tabs: () => sampleTabs })
const emit = defineEmits<{ act: [item: Item, action: string] }>()

const isDesktop = useMediaQuery('(min-width: 768px)')
const tab = ref(props.tabs[0]?.value)
const list = ref<Group[]>([])
watch(() => props.groups, (g) => (list.value = g.map((x) => ({ ...x, items: [...x.items] }))), { immediate: true, deep: true })
const all = computed(() => list.value.flatMap((g) => g.items))
const openId = ref<string | null>(null)
const open = computed(() => all.value.find((i) => i.id === openId.value) ?? (isDesktop.value ? all.value[0] : undefined))

function act(item: Item, action: string) {
  emit('act', item, action)
  const at = all.value.indexOf(item)
  for (const g of list.value) g.items = g.items.filter((i) => i !== item)
  openId.value = all.value[Math.min(at, all.value.length - 1)]?.id ?? null
}
</script>

<template>
  <div class="flex min-h-0 flex-1">
    <section v-if="isDesktop || !open" class="flex min-h-0 w-full flex-col md:w-[26rem] md:shrink-0 md:border-r md:border-outline-gray-1">
      <div v-if="tabs.length" class="shrink-0 px-3 pt-3 pb-2"><TabButtons v-model="tab" :options="tabs" class="w-full" /></div>
      <div class="min-h-0 flex-1 overflow-y-auto px-2 pb-6">
        <div v-if="!all.length" class="flex flex-col items-center gap-2 px-4 py-16 text-center">
          <span class="lucide-check-check size-6 text-ink-gray-5" aria-hidden="true" />
          <p class="text-base-medium text-ink-gray-8">You're all caught up</p>
          <p class="text-p-base text-ink-gray-5">New requests show up here.</p>
        </div>
        <template v-else>
        <div v-for="g in list" :key="g.label">
          <div class="flex items-center gap-1.5 px-3 pt-4 pb-1">
            <h2 class="text-sm text-ink-gray-6">{{ g.label }}</h2>
            <span class="text-sm tabular-nums text-ink-gray-5">{{ g.items.length }}</span>
          </div>
          <p v-if="!g.items.length" class="px-3 py-2 text-sm text-ink-gray-5">Nothing left here</p>
          <button
            v-for="it in g.items"
            :key="it.id"
            type="button"
            class="flex w-full items-center gap-3 rounded-4 px-2.5 py-2.5 text-left transition-colors"
            :class="open?.id === it.id ? 'bg-surface-gray-2' : 'hover:bg-surface-gray-1'"
            @click="openId = it.id"
          >
            <Avatar :label="it.from" size="xl" />
            <div class="min-w-0 flex-1">
              <div class="flex min-w-0 items-baseline gap-1.5">
                <span class="truncate text-base text-ink-gray-8">{{ it.from }}</span>
                <span class="shrink-0 text-sm text-ink-gray-5">{{ it.kind }}</span>
              </div>
              <div class="mt-0.5 truncate text-sm text-ink-gray-5">{{ it.preview ?? it.title }}</div>
            </div>
            <span v-if="it.right" class="shrink-0 text-sm tabular-nums" :class="it.urgent ? 'text-ink-amber-6' : 'text-ink-gray-5'">{{ it.right }}</span>
          </button>
        </div>
        </template>
      </div>
    </section>

    <section v-if="isDesktop || open" class="flex min-h-0 min-w-0 flex-1 flex-col">
      <div v-if="!open" class="flex h-full items-center justify-center p-8 text-base text-ink-gray-5">Pick an item</div>
      <div v-else class="min-h-0 flex-1 overflow-y-auto">
        <article class="mx-auto w-full max-w-2xl px-5 py-8 sm:px-10">
          <Button v-if="!isDesktop" class="-ms-2 mb-4" variant="ghost" icon-left="lucide-arrow-left" label="Back" @click="openId = null" />
          <div class="flex items-center gap-3">
            <Avatar :label="open.from" size="2xl" />
            <div class="min-w-0">
              <div class="truncate text-base-medium text-ink-gray-9">{{ open.from }}</div>
              <div class="truncate text-sm text-ink-gray-5">{{ open.kind }}</div>
            </div>
          </div>
          <h2 class="mt-6 break-words text-xl-semibold text-ink-gray-9">{{ open.title }}</h2>
          <dl v-if="open.facts?.length" class="mt-6 grid grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-3">
            <div v-for="f in open.facts" :key="f.label">
              <dt class="text-sm text-ink-gray-5">{{ f.label }}</dt>
              <dd class="mt-1 text-base tabular-nums text-ink-gray-8">{{ f.value }}</dd>
            </div>
          </dl>
          <Alert v-if="open.alert" class="mt-6" theme="amber" :title="open.alert" />
          <p v-if="open.note" class="mt-6 whitespace-pre-wrap break-words rounded-4 bg-surface-gray-1 px-4 py-3 text-p-base text-ink-gray-8">{{ open.note }}</p>
          <div class="mt-8 flex flex-wrap gap-2">
            <Button v-for="(a, i) in open.actions ?? ['Approve', 'Decline']" :key="a" :label="a" :icon-left="i === 0 ? 'lucide-check' : undefined" @click="act(open, a)" />
          </div>
        </article>
      </div>
    </section>
  </div>
</template>
