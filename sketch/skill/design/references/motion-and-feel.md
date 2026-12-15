# Motion and feel

Press states, hover, transitions and reduced motion, for the parts of a
prototype you build yourself. frappe-ui components (Button, Dropdown, Dialog,
Popover, Tabs) already have their own; don't restyle them. Distilled from Emil
Kowalski's design-engineering skills (see credits.md).

## Should it move at all

| How often the person sees it | Motion |
|---|---|
| many times a minute: keyboard actions, switching options, typing | none |
| many times a day: hover, row selection, tab changes | a colour change, 100 to 150ms |
| now and then: a dialog, a sheet, a toast, a bar that appears | 150 to 250ms |
| once: first use, a finished milestone | may take longer and carry delight |

Every motion needs a reason: it shows where something came from, confirms a
press, or keeps a change from being jarring. Never animate a keyboard-driven
action.

## Timing and easing

- UI motion stays under 300ms. Dialogs, sheets and drawers up to 400ms.
- Entering and leaving: ease-out. Tailwind's `ease-out` is weak; for a moving
  element use `ease-[cubic-bezier(0.23,1,0.32,1)]`.
- Moving on screen (a slot sliding into place): `ease-in-out`.
- Never `ease-in` on UI: it starts slow exactly when the eye is watching.
- Leave faster than you enter (in 150ms, out 100ms).
- Animate `transform` and `opacity` only. Name them:
  `transition-[opacity,transform]`, never `transition-all`.

```vue
<Transition
  enter-active-class="transition-[opacity,transform] duration-150 ease-out motion-reduce:transition-none"
  leave-active-class="transition-[opacity,transform] duration-100 ease-out motion-reduce:transition-none"
  enter-from-class="translate-y-2 opacity-0"
  leave-to-class="translate-y-2 opacity-0"
>
  <div v-if="count" class="fixed inset-x-0 bottom-6">…</div>
</Transition>
```

(The floating selection bar from the support desk, `TicketSelectionBar.vue`.)

## Press and hover

- A surface you made pressable (a card, a phone row, a tile) presses in:
  `transition-transform duration-100 active:scale-[0.98]`. Subtle: 0.97 to 0.98.
- Hover is a fill change (`hover:bg-surface-gray-1`), not a lift or a scale.
- Hover-revealed actions stay visible on touch screens:
  `opacity-0 group-hover:opacity-100 [@media(hover:none)]:opacity-100`.
- Nothing appears from nothing: enter from `scale-95 opacity-0` or a small
  `translate-y-2`, never from `scale-0`.
- A menu or popover grows from its trigger (`origin-top-left` under a
  left-aligned trigger); a dialog grows from the centre. frappe-ui's own
  overlays already do this.
- A tooltip waits before its first open; once one is open, the next opens
  instantly.

## Folding

A section that folds animates its grid row, so the content keeps its layout:

```vue
<div class="grid transition-[grid-template-rows] duration-200 ease-out motion-reduce:transition-none" :class="open ? 'grid-rows-[1fr]' : 'grid-rows-[0fr]'" :inert="!open">
  <div class="min-h-0 overflow-hidden"><slot /></div>
</div>
```

## Reduced motion

Add `motion-reduce:transition-none` (or `motion-reduce:transform-none`) to
every movement you add. Fades that help understanding may stay; slides,
scales and bounces go.
