// One node and, when open, its children joined by border lines. Recursive, so it is a
// render function: a .vue file cannot import itself. Change the card in `card` below.
import { defineComponent, h } from 'vue'
import { Avatar } from 'frappe-ui'

const line = (cls: string) => h('span', { class: `pointer-events-none absolute border-outline-gray-3 ${cls}`, 'aria-hidden': 'true' })

const TreeNode = defineComponent({
  name: 'TreeNode',
  props: {
    node: { type: Object, required: true },
    open: { type: Set, required: true },
    toggle: { type: Function, required: true },
    select: { type: Function, required: true },
    selected: { type: String, default: '' },
  },
  setup(props) {
    return () => {
      const n: any = props.node
      const kids: any[] = n.children ?? []
      const isOpen = props.open.has(n.id)
      const pill = !kids.length
        ? null
        : h('button', {
            type: 'button',
            'aria-expanded': String(isOpen),
            'aria-label': isOpen ? `Hide ${n.name}'s ${kids.length}` : `Show ${n.name}'s ${kids.length}`,
            onClick: (e: Event) => (e.stopPropagation(), props.toggle(n.id)),
            class: 'absolute left-1/2 top-full z-10 -mt-1.5 flex h-6 -translate-x-1/2 items-center gap-1 rounded-4 border border-outline-gray-2 bg-surface-base px-1.5 text-sm tabular-nums text-ink-gray-7 hover:bg-surface-gray-2',
          }, [isOpen ? '' : String(kids.length), h('span', { class: `${isOpen ? 'lucide-chevron-up' : 'lucide-chevron-down'} size-3.5 text-ink-gray-6` })])
      const card = h('button', {
        type: 'button',
        'data-node': n.id,
        onClick: () => props.select(n.id),
        class: ['relative flex w-52 items-center gap-2.5 rounded-5 px-3 py-2.5 text-left shadow-sm transition-colors', props.selected === n.id ? 'bg-surface-gray-2' : 'bg-surface-elevation-1 hover:bg-surface-gray-1'],
      }, [
        n.icon ? h(Avatar, { size: 'lg' }, () => h('span', { class: `${n.icon} size-4` })) : h(Avatar, { label: n.name, size: 'lg' }),
        h('span', { class: 'min-w-0 flex-1' }, [
          h('span', { class: 'block truncate text-base text-ink-gray-8' }, n.name),
          h('span', { class: 'block truncate text-sm text-ink-gray-5' }, n.meta),
        ]),
      ])
      const head = h('div', { class: 'relative' }, [card, pill])
      if (!isOpen || !kids.length) return h('div', { class: 'flex flex-col items-center' }, [head])
      const child = (k: any) => h(TreeNode, { node: k, open: props.open, toggle: props.toggle, select: props.select, selected: props.selected })
      // A team where nobody has children stacks in a column; anything that branches again spreads in a row.
      if (kids.every((k) => !k.children?.length)) {
        return h('div', { class: 'flex flex-col items-center' }, [head, h('div', { class: 'relative flex w-64 flex-col gap-2 pl-12 pt-8' }, [
          line('left-9 top-0 bottom-[40px] border-l'),
          ...kids.map((k, i) => h('div', { key: k.id, class: 'relative' }, [
            i === kids.length - 1 ? line('-left-3 top-[calc(50%_-_11px)] h-3 w-3 rounded-bl-[12px] border-b border-l') : line('-left-3 top-1/2 w-3 border-t'),
            child(k),
          ])),
        ])])
      }
      const last = kids.length - 1
      const join = (i: number) =>
        last === 0 ? [line('left-1/2 top-0 h-8 border-l')]
        : i === 0 ? [line('left-1/2 right-0 top-0 h-8 rounded-tl-[12px] border-l border-t')]
        : i === last ? [line('left-0 right-[calc(50%_-_1px)] top-0 h-8 rounded-tr-[12px] border-r border-t')]
        : [line('inset-x-0 top-0 border-t'), line('left-1/2 top-0 h-8 border-l')]
      return h('div', { class: 'flex flex-col items-center' }, [head, h('div', { class: 'relative flex items-start pt-8' }, [
        line('left-1/2 top-0 h-8 border-l'),
        ...kids.map((k, i) => h('div', { key: k.id, class: 'relative px-2.5 pt-8' }, [...join(i), child(k)])),
      ])])
    }
  },
})

export default TreeNode
