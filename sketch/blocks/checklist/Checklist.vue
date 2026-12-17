<script setup lang="ts">
// A checklist with progress: "3 of 8 done", one bar segment per step, locked steps that
// say what unlocks them, and the current step open with its actions. The first action
// finishes the step, Skip skips it, and the next open step opens.
import { computed, ref, watch } from 'vue'
import { Avatar, Button, Progress } from 'frappe-ui'
import { steps as sample, title as sampleTitle } from './data'

type Step = { id: string; label: string; hint?: string; owner?: string; due?: string; late?: boolean; done?: boolean; skipped?: boolean; locked?: string; actions?: string[] }
const props = withDefaults(defineProps<{ title?: string; steps?: Step[] }>(), { title: sampleTitle, steps: () => sample })
const emit = defineEmits<{ action: [step: Step, label: string] }>()

const list = ref<Step[]>([])
watch(() => props.steps, (s) => (list.value = s.map((x) => ({ ...x }))), { immediate: true, deep: true })
const finished = (s: Step) => s.done || s.skipped
const done = computed(() => list.value.filter(finished).length)
const skipped = computed(() => list.value.filter((s) => s.skipped).length)
const allDone = computed(() => list.value.length > 0 && done.value === list.value.length)
const openId = ref<string | null>(null)
const current = computed(() => openId.value ?? list.value.find((s) => !finished(s) && !s.locked)?.id)
const collapsed = ref(false)

function act(s: Step, label: string, i: number) {
  emit('action', s, label)
  if (label === 'Skip') s.skipped = true
  else if (i === 0) s.done = true
  else return
  openId.value = null
  // A finished step unlocks the next locked one.
  const next = list.value.find((x) => x.locked)
  if (next && list.value.indexOf(next) === list.value.indexOf(s) + 1) next.locked = undefined
}
const icon = (s: Step) =>
  s.done ? 'lucide-circle-check text-ink-green-5' : s.skipped ? 'lucide-circle-dashed text-ink-gray-4' : s.locked ? 'lucide-lock text-ink-gray-4' : 'lucide-circle text-ink-gray-5'
</script>

<template>
  <section class="rounded-6 bg-surface-gray-1 px-3 py-4">
    <button type="button" class="flex w-full items-center gap-2 rounded-4 px-2 text-left" :aria-expanded="!collapsed" @click="collapsed = !collapsed">
      <h2 class="min-w-0 flex-1 text-lg-semibold text-ink-gray-9">{{ props.title }}</h2>
      <span class="shrink-0 text-sm tabular-nums text-ink-gray-5">
        {{ allDone ? `All ${list.length} done` : `${done - skipped} of ${list.length} done` }}<template v-if="skipped && !allDone">, {{ skipped }} skipped</template>
      </span>
      <span class="lucide-chevron-down size-4 shrink-0 text-ink-gray-5 transition-transform" :class="!collapsed && 'rotate-180'" aria-hidden="true" />
    </button>
    <div v-if="list.length" class="mt-4 px-2"><Progress :value="(done / list.length) * 100" :intervals="list.length" size="md" /></div>
    <div v-if="!collapsed" class="mt-4 flex flex-col gap-0.5">
      <div v-for="s in list" :key="s.id" class="rounded-5 px-2" :class="s.id === current ? 'bg-surface-base py-3' : 'py-2'" :title="s.locked">
        <button type="button" class="flex w-full items-center gap-3 text-left" :disabled="!!s.locked" @click="openId = s.id">
          <span :class="[icon(s), 'size-4 shrink-0']" aria-hidden="true" />
          <span class="min-w-0 flex-1 truncate text-base" :class="s.id === current ? 'text-base-medium text-ink-gray-9' : finished(s) || s.locked ? 'text-ink-gray-5' : 'text-ink-gray-8'">{{ s.label }}</span>
          <span v-if="s.skipped" class="shrink-0 text-sm text-ink-gray-4">Skipped</span>
          <span v-if="s.owner" class="hidden w-36 items-center gap-2 text-sm text-ink-gray-7 sm:flex"><Avatar :label="s.owner" size="sm" /><span class="truncate">{{ s.owner }}</span></span>
          <span class="w-20 shrink-0 text-right text-sm" :class="s.late && !finished(s) ? 'text-ink-red-5' : 'text-ink-gray-6'">{{ s.due }}</span>
        </button>
        <div v-if="s.id === current && !finished(s)" class="mt-2 space-y-3 ps-7">
          <p v-if="s.hint" class="text-p-sm text-ink-gray-6">{{ s.hint }}</p>
          <div class="flex flex-wrap gap-2">
            <Button v-for="(a, i) in s.actions ?? ['Mark done', 'Skip']" :key="a" :label="a" :variant="i ? 'subtle' : 'solid'" @click="act(s, a, i)" />
          </div>
        </div>
      </div>
    </div>
  </section>
</template>
