---
name: variants
description: Builds design options in a Sketch prototype with `<Variants>` from `sketch:variants`, and shows personas, roles, workflow phases and data states with `useDemoState`. Says how to make options that show the same information in genuinely different UI, how to seed a first draft with them, how to name and hand them off, and how Keep notes, defaults and branches work. Use when the user asks for options, variants, alternatives, versions, directions or "a few takes" on any part of a screen, says "more like X", leaves a "Keep …" note, or needs a persona, role, phase or empty/loading/error state shown.
---

# Variants and demo states

`sketch:variants` exports two things:

- `Variants`: a set of design options for one part of a screen. Sketch adds the
  pill, the URL and the Keep button. Never build a switcher of your own.
- `useDemoState`: a condition of the product (persona, role, phase, data
  state). Sketch shows it in a pill of its own.

A demo state is never a design choice. When the choices are different designs
of one thing (a layout, a card's look, its footer), they are a `<Variants>` set.

```ts
// Wrong: design options as a demo state
const footer = useDemoState('Course card footer', ['Icons', 'Text', 'Price right'])
// Right: <Variants name="Course card footer"> with #icons, #text, #price-right
```

## What an option is

Options show the same information in different UI. Every option in a set
carries the same content: the same fields, numbers and actions. Only how it is
shown changes. Add, drop or swap information only when the user asks for
options with different content. And the options must be genuinely different
in UI: side by side as small tiles, text too small to read, each is still
told apart.

## Before you build options

1. **Scope one piece per run** when the user asks for options. "Options for
   the dashboard" is several pieces. Pick the one that changes the most for the
   user, say which and why, and offer the rest as the next round.
2. **List the set first, in your reply**: each option's name and what its UI
   does differently. Mix the kinds of difference below across a set, not three
   of one kind. When the user names what to vary, vary that.

   | What differs | Example |
   |---|---|
   | container | the same items as a list, cards, tiles, a table or a board |
   | layout | stacked vs. side by side; picture on top vs. at the left; one column vs. a grid |
   | surface | plain, bordered, a tinted block behind one piece of information, a filled header |
   | hierarchy | what is largest and first: the number, the name or the status |
   | density | roomy with two lines of meta vs. one tight line |
   | interaction | inline edit vs. a dialog; drag vs. a menu; steps vs. one page |
3. **Check for convergence.** Two options that differ only in colour, copy,
   spacing or which fields they show are one option: replace one with a real
   alternative. Each option must be a direction you would defend shipping on
   its own.
4. **2 to 4 options, 3 by default.** If two converge while you build, cut one
   and say so: two real options beat three padded ones.

Every option clears the same floor: reachable by keyboard with visible focus,
readable contrast, nothing clipped at phone width, truncated text reachable in
full. Use the page's real data, as many items as it really carries. No lorem
ipsum, no three-row lists.

## In a first draft

A new prototype ships with options nobody asked for, so the user sees what
variants do. Put 2 or 3 sets in it, 3 options each, on different pieces of the
main screens: a repeating item (a card or a row), a section (stats, a summary)
and one more only if it earns it. Never the whole page, never the shell. The
first slot is the design you would ship. In the reply, name the pieces that
have options.

## `<Variants>`

```vue
<script setup>
import { Variants } from 'sketch:variants'
</script>

<template>
  <Variants name="Leave card">
    <template #compact>…</template>
    <template #detailed>…</template>
    <template #timeline>…</template>
  </Variants>
</template>
```

- Name each slot after its idea (`compact`, `timeline`), never `a`, `b` or `v1`.
- Give each set a `name` that says what it is ("Leave card", "Inbox layout").
  It is unique on a page.
- A set covers the smallest part that differs. A whole page is fine when the
  whole page differs.
- When the part repeats (a card in a list, a row in a table, an item in a
  board), put the set inside the component that renders one item
  (`src/components/DealCard.vue`), so every copy follows the pick: Sketch counts
  every copy of one `<Variants>` tag as one set. Never wrap a single copy in
  the page: the others would stay on the old design.
- For options of a dialog, put the set inside the dialog's component and make
  each slot a frappe-ui `Dialog`. The canvas shows each one as a tile, and the
  pill lists the set while the dialog is closed. A `Popover`, a `Dropdown` or a
  hand-made overlay does not show in a tile. Never put the dialog behind a
  `v-if` that starts false: toggle `v-model:open` instead.
- Every set must render on some page. If a change removes a set's component
  from every page, delete the set and its unused files too.

### Default and order

`<Variants name="Leave card" default="timeline">` shows `timeline` when nothing
is picked. With no `default`, the first slot is the default, so a new set puts
the current design first. Sketch writes `default` when the owner picks Make
default; leave it as it is. Options show in the order they first appeared,
whatever their order in the file, so never reorder slots to change the
default: set or change `default`.

A new option goes in as a new slot anywhere in the set. It shows last and never
becomes the default unless the user asks.

### More like one option

"More like Compact" or "three takes on the timeline one": keep what the
user liked and diverge around that option, not from scratch. Cut any
existing option the new takes converge with, and say so. Add the new slots
and record where each came from in `branches`, `child: parent`:

```vue
<Variants name="Deal card" default="compact" branches="with-avatars: compact, one-line: compact">
```

The canvas draws them as that option's branches. An option that is not a take
on an existing one gets no entry. Never invent lineage for old options. In a
later round, refine the chosen direction; don't start a new one.

### Keep

When a note says "Keep …", replace the `<Variants>` block with the kept slot's
content, delete the other slots and any code only they used, then commit.

## Hand-off

After `commit`, reply with a short table and stop: the choice is the user's.

| Option | What differs | When it wins | What it costs |
|---|---|---|---|
| Compact | density: one tight line | scanning 50+ deals a day | hides the next step |
| Timeline | layout: stacked by date | deals with long histories | twice the height |

Don't name a favourite. Asked, answer from how often the screen is used and
by whom, not from looks alone.

## `useDemoState`

Personas, roles, workflow phases and data states (empty, full, error) are not
options. `useDemoState(name, options)` returns a writable ref of the chosen
label; the first option is the default.

```vue
<script setup>
import { useDemoState } from 'sketch:variants'
const phase = useDemoState('Cycle phase', ['Self', '360', 'Manager', 'Results'])
</script>
```

- Never build a switcher, a persona menu or a phase pill. Sketch shows the
  states in a pill of their own, stacked under the Variants pill.
- Declare a persona or role once, in `App.vue`, and nowhere else. A component
  that needs it reads it there (pass it down or `provide` it). Declare a phase
  in the page that uses it.
- A page's state is that page's own: the same name on two pages is two values,
  unless `App.vue` declares it the same way; then it is the app-wide one.
- The pill marks a persona row with a person icon. A state named Role, View as,
  Persona or User is one; for any other name pass `{ kind: 'role' }` as the
  third argument (`{ kind: 'state' }` turns it off).
- A demo flow can move it, for example `phase.value = '360'` on submit.
- A long list of options goes in groups: pass an object instead of an array,
  and the pill shows a heading for each group. The first option of the first
  group is the default.

```ts
const state = useDemoState('State', {
  Data: ['Default', 'Loading', 'Empty', 'Error'],
  Access: ['Read-only'],
})
```

- A third argument `{ of: 'Supplier card/Compact' }` says the states belong to
  one option of a `<Variants>` set: the set's `name`, a slash, the option's
  label. They show on the canvas under that option and never in the pill.

```ts
const state = useDemoState('State', ['Default', 'Loading', 'Empty'], { of: 'Supplier card/Compact' })
```

## States

A state is a branch the code already has, drawn so the user can see it beside
the others on the canvas.

1. Take them from the branches in the code: data (loading, empty, error, one
   item, many items, long text), access (a role or permission check), feature
   (a limit reached, a locked feature). A state the code cannot reach is not a
   state. Do not add a branch to show one.
2. Name each in the product's words: "Payment failed", not "Error 2".
3. One switch for each independent thing: State, Alert, Access. Never a cross
   product. Combine two only where the code branches on the pair. Group a long
   list with the object form above.
4. Use data shaped like the real thing: real names, amounts and counts a user
   actually has. Never "Test item".
5. Loading is a state that holds still until it is switched. Never resolve it
   on a timer.
6. Do not build states for every option while exploring. Build an option's
   states only when a note asks ("Build the states for Supplier card ·
   Compact"): declare them inside that option's code with
   `{ of: 'Supplier card/Compact' }`.
