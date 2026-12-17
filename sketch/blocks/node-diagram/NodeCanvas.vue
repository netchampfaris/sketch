<script setup lang="ts">
// A tree of boxes and lines on a dot grid you can drag to pan, with a zoom bar. Clicking a
// node selects it and shows the #card slot beside the bar (a phone gets it at the bottom).
// Use it in a panes route (meta: { panes: true }). `root` defaults to the sample in data.ts.
import { computed, ref } from 'vue'
import { Button, Divider, Tooltip } from 'frappe-ui'
import TreeNode from './TreeNode'
import { root as sampleRoot } from './data'

type Node = { id: string; name: string; meta?: string; icon?: string; children?: Node[] }
const props = withDefaults(defineProps<{ root?: Node; startOpen?: string[] }>(), { root: () => sampleRoot, startOpen: () => [] })
const emit = defineEmits<{ select: [node: Node] }>()

const all = computed(() => {
  const out: Node[] = []
  const walk = (n: Node) => (out.push(n), n.children?.forEach(walk))
  walk(props.root)
  return out
})
const open = ref(new Set<string>(props.startOpen.length ? props.startOpen : [props.root.id]))
const toggle = (id: string) => {
  const s = new Set(open.value)
  s.has(id) ? s.delete(id) : s.add(id)
  open.value = s
}
const allOpen = computed(() => all.value.every((n) => !n.children?.length || open.value.has(n.id)))
const toggleAll = () => (open.value = allOpen.value ? new Set([props.root.id]) : new Set(all.value.filter((n) => n.children?.length).map((n) => n.id)))
const selected = ref('')
const picked = computed(() => all.value.find((n) => n.id === selected.value))
const select = (id: string) => {
  selected.value = id
  const n = all.value.find((x) => x.id === id)
  if (n) emit('select', n)
}

const scale = ref(1)
const x = ref(0)
const y = ref(0)
let drag: { x: number; y: number; moved: boolean } | null = null
const down = (e: PointerEvent) => {
  if ((e.target as HTMLElement).closest('button, [data-panel]')) return
  drag = { x: e.clientX - x.value, y: e.clientY - y.value, moved: false }
}
const move = (e: PointerEvent) => {
  if (!drag) return
  drag.moved = true
  x.value = e.clientX - drag.x
  y.value = e.clientY - drag.y
}
const up = () => {
  if (drag && !drag.moved) selected.value = ''
  drag = null
}
const zoom = (f: number) => (scale.value = Math.min(1.5, Math.max(0.4, scale.value * f)))
const reset = () => ((x.value = 0), (y.value = 0), (scale.value = 1))
</script>

<template>
  <div
    class="relative min-h-0 flex-1 cursor-grab touch-none select-none overflow-hidden"
    :style="{ backgroundImage: 'radial-gradient(circle, var(--outline-gray-2) 1px, transparent 1.2px)', backgroundSize: `${20 * scale}px ${20 * scale}px`, backgroundPosition: `${x}px ${y}px` }"
    @pointerdown="down"
    @pointermove="move"
    @pointerup="up"
    @pointerleave="drag = null"
  >
    <div class="absolute left-1/2 top-0 p-10" :style="{ transform: `translate(calc(-50% + ${x}px), ${y}px) scale(${scale})`, transformOrigin: 'top center' }">
      <TreeNode :node="root" :open="open" :toggle="toggle" :select="select" :selected="selected" />
    </div>
    <div v-if="picked && $slots.card" data-panel class="absolute inset-x-4 bottom-20 z-10 cursor-auto sm:inset-x-auto sm:right-4 sm:top-4 sm:bottom-auto sm:w-72">
      <slot name="card" :node="picked" :close="() => (selected = '')" />
    </div>
    <div data-panel class="absolute bottom-4 left-4 flex items-center gap-0.5 rounded-5 border border-outline-gray-2 bg-surface-base p-1">
      <Tooltip text="Zoom out"><Button variant="ghost" icon="lucide-minus" aria-label="Zoom out" @click="zoom(1 / 1.2)" /></Tooltip>
      <Button variant="ghost" class="min-w-12 tabular-nums" :label="`${Math.round(scale * 100)}%`" aria-label="Reset zoom" @click="scale = 1" />
      <Tooltip text="Zoom in"><Button variant="ghost" icon="lucide-plus" aria-label="Zoom in" @click="zoom(1.2)" /></Tooltip>
      <Divider orientation="vertical" class="mx-1 !h-4" />
      <Tooltip text="Back to the start"><Button variant="ghost" icon="lucide-locate-fixed" aria-label="Back to the start" @click="reset" /></Tooltip>
      <Button class="hidden sm:inline-flex" variant="ghost" :icon-left="allOpen ? 'lucide-fold-vertical' : 'lucide-unfold-vertical'" :label="allOpen ? 'Collapse' : 'Expand all'" @click="toggleAll" />
    </div>
  </div>
</template>
