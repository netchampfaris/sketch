# Node diagrams

## Contents

- the node, the canvas, flows, states, phone


## When to use

Anything drawn as boxes joined by lines: an org chart, a reporting line, a
workflow or approval chain, a decision tree, a sitemap. People find one box,
see what hangs under it, and open it. Not for a list that only looks like a
tree: indent that instead.

## The decisions

- **A panes route** (app-shell.md) with a canvas that fills it: a dot grid
  that moves with the drawing, drag to pan, a zoom bar bottom left, a
  `Combobox` "Find a person" top left. No page header.
- **Nodes are small and alike**: `w-52`, a face or icon, a name, one gray
  line. Everything else opens in a card or sheet when the node is clicked.
- **Lines are borders**, so an elbow is one element with a real rounded
  corner (`rounded-tl-[12px]`), in `border-outline-gray-3`.
- **Collapse with a count**: a pill under the node, "3" and a chevron, opens
  its children. Open only the path to what matters first (you, the current step).
- A team where nobody has reports stacks in a column under its lead; teams
  that branch again spread in a row.

## Excerpt: the node, a recursive render function

A `.vue` file cannot import itself, so the node lives in a `.ts` file.

```ts
// src/components/TreeNode.ts
import { defineComponent, h } from 'vue'
import { Avatar } from 'frappe-ui'

const line = (cls: string) => h('span', { class: `pointer-events-none absolute border-outline-gray-3 ${cls}`, 'aria-hidden': 'true' })

const TreeNode = defineComponent({
  name: 'TreeNode',
  props: { node: { type: Object, required: true }, open: { type: Set, required: true }, toggle: { type: Function, required: true } },
  setup(props) {
    return () => {
      const n = props.node
      const kids = n.children ?? []
      const isOpen = props.open.has(n.id)
      const pill = !kids.length ? null : h('button', {
        type: 'button', 'aria-expanded': String(isOpen), onClick: () => props.toggle(n.id),
        class: 'absolute left-1/2 top-full z-10 -mt-1.5 flex h-6 -translate-x-1/2 items-center gap-1 rounded-4 border border-outline-gray-2 bg-surface-base px-1.5 text-sm tabular-nums text-ink-gray-7 hover:bg-surface-gray-2',
      }, [isOpen ? '' : String(kids.length), h('span', { class: `${isOpen ? 'lucide-chevron-up' : 'lucide-chevron-down'} size-3.5 text-ink-gray-6` })])
      const card = h('div', { class: 'relative flex w-52 items-center gap-2.5 rounded-5 bg-surface-elevation-1 px-3 py-2.5 shadow-sm' }, [
        h(Avatar, { label: n.name, size: 'lg' }),
        h('span', { class: 'min-w-0 flex-1' }, [
          h('span', { class: 'block truncate text-base text-ink-gray-8' }, n.name),
          h('span', { class: 'block truncate text-sm text-ink-gray-5' }, n.role),
        ]),
        pill,
      ])
      if (!isOpen || !kids.length) return h('div', { class: 'flex flex-col items-center' }, [card])
      const last = kids.length - 1
      const join = (i: number) =>
        last === 0 ? [line('left-1/2 top-0 h-8 border-l')]
        : i === 0 ? [line('left-1/2 right-0 top-0 h-8 rounded-tl-[12px] border-l border-t')]
        : i === last ? [line('left-0 right-[calc(50%_-_1px)] top-0 h-8 rounded-tr-[12px] border-r border-t')]
        : [line('inset-x-0 top-0 border-t'), line('left-1/2 top-0 h-8 border-l')]
      return h('div', { class: 'flex flex-col items-center' }, [card, h('div', { class: 'relative flex items-start pt-8' }, [
        line('left-1/2 top-0 h-8 border-l'),
        ...kids.map((k, i) => h('div', { key: k.id, class: 'relative px-2.5 pt-8' }, [...join(i), h(TreeNode, { node: k, open: props.open, toggle: props.toggle })])),
      ])])
    }
  },
})
export default TreeNode
```

## Excerpt: the canvas

```vue
<script setup lang="ts">
import { ref } from 'vue'
import { Button, Divider } from 'frappe-ui'
import TreeNode from '../components/TreeNode'

const root = { id: 'ceo', name: 'Ines Duarte', role: 'Chief executive', children: [
  { id: 'ops', name: 'Kofi Mensah', role: 'Operations', children: [{ id: 'w1', name: 'Lea Novak', role: 'Warehouse lead' }] },
  { id: 'eng', name: 'Ravi Iyer', role: 'Engineering' },
] }
const open = ref(new Set(['ceo']))
const toggle = (id: string) => { const s = new Set(open.value); s.has(id) ? s.delete(id) : s.add(id); open.value = s }
const scale = ref(1), x = ref(0), y = ref(0)
let drag: { x: number; y: number } | null = null
const down = (e: PointerEvent) => { if (!(e.target as HTMLElement).closest('button')) drag = { x: e.clientX - x.value, y: e.clientY - y.value } }
const move = (e: PointerEvent) => { if (drag) { x.value = e.clientX - drag.x; y.value = e.clientY - drag.y } }
const zoom = (f: number) => (scale.value = Math.min(1.5, Math.max(0.4, scale.value * f)))
</script>

<template>
  <div class="relative min-h-0 flex-1 cursor-grab touch-none select-none overflow-hidden"
    :style="{ backgroundImage: 'radial-gradient(circle, var(--outline-gray-2) 1px, transparent 1.2px)', backgroundSize: `${20 * scale}px ${20 * scale}px`, backgroundPosition: `${x}px ${y}px` }"
    @pointerdown="down" @pointermove="move" @pointerup="drag = null" @pointerleave="drag = null">
    <div class="absolute left-1/2 top-0 p-10" :style="{ transform: `translate(calc(-50% + ${x}px), ${y}px) scale(${scale})`, transformOrigin: 'top center' }">
      <TreeNode :node="root" :open="open" :toggle="toggle" />
    </div>
    <div class="absolute bottom-4 left-4 flex items-center gap-0.5 rounded-5 border border-outline-gray-2 bg-surface-base p-1">
      <Button variant="ghost" icon="lucide-minus" aria-label="Zoom out" @click="zoom(1 / 1.2)" />
      <Button variant="ghost" class="min-w-12 tabular-nums" :label="`${Math.round(scale * 100)}%`" @click="scale = 1" />
      <Button variant="ghost" icon="lucide-plus" aria-label="Zoom in" @click="zoom(1.2)" />
      <Divider orientation="vertical" class="mx-1 !h-4" />
      <Button variant="ghost" icon="lucide-locate-fixed" aria-label="Back to the start" @click="x = 0; y = 0" />
    </div>
  </div>
</template>
```

A flow of steps (a workflow, an approval chain) is the same node in a column:
a `h-8 border-l` line between nodes, a ghost `+` on the line to add a step,
and a branch drawn as a row of children joined like the tree.

## States

- **First use**: one node (the root, or "Start") and a solid button to add
  the first child.
- **Many items**: 200 people are fine collapsed; the search flies to anyone
  and opens the path to them.
- **Long text**: names and roles `truncate` inside `w-52`; the card shows the rest.

## On a phone

The same canvas at 80% zoom, the zoom bar without labels, and the clicked
node's card as a sheet from the bottom.

## Make it yours

What a node is, its one gray line, what opens on click, which path opens
first. Keep the small alike nodes, border lines and the count pill.
