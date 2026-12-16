# Status, colour, badges and icons

## When to use

Whenever a screen shows a state (open, done), a level (priority, severity), a
deadline, a category or a person. These are the places colour is spent, so
they decide whether a screen looks calm or loud.

## The decisions

- **State is a dot and a word.** `size-2 rounded-full` in one surface colour,
  then the state in the row's ink. Not a filled pill. One lookup maps every
  state to its dot; gray states (replied, paused, closed) use gray steps so
  only the states that need action are coloured.

  ```ts
  export const statusDot = {
    Open: 'bg-surface-blue-7',
    Replied: 'bg-surface-gray-7',
    Paused: 'bg-surface-gray-5',
    Resolved: 'bg-surface-green-7',
    Closed: 'bg-surface-gray-4',
  }
  ```

- **A level is an icon and a word**, the icon in `text-ink-gray-6`. A signal
  meter reads as "how much" without colour: `lucide-signal-low`, `-medium`,
  `-high`, and a different shape (`lucide-octagon-alert`) for the top level.
- **A deadline is coloured text, by how close it is**: gray while it is
  comfortable, `text-ink-amber-6` when it is soon, `text-ink-red-5` once it has
  passed ("Overdue 40m"). The tone is one lookup shared by every place that
  shows the deadline.

  ```ts
  export const slaToneClass = {
    met: 'text-ink-gray-5',
    pending: 'text-ink-gray-5',
    soon: 'text-ink-amber-6',
    breached: 'text-ink-red-5',
    paused: 'text-ink-gray-4',
  }
  ```

- **A category is a small coloured dot inside a gray label**, so ten
  categories do not make ten colours of pill. Where the category is the only
  colour on a card, an outline `Badge` in gray is enough.
- **Badges are for the one thing that must stand out in a row on a phone**
  (the deadline, as `variant="subtle"` with its theme and a small icon in
  `#prefix`), and for counts (a ghost or subtle badge beside a heading).
- **People are avatars.** An empty assignee is a dashed circle with
  `lucide-user` at the same size, so columns keep their shape.
- **Unread is weight plus one blue dot**, never a coloured background.
- **Icons are gray and everywhere a label is**: nav items, tabs, filter
  buttons, menu rows, field labels, meta (calendar before a date). Icons in a
  group share a size (`size-4`, `size-3.5` in meta) and an ink.

## Excerpt: state as a dot and a word

Adapted from the support desk (`TicketStatus.vue`):

```vue
<span class="flex min-w-0 items-center gap-2">
  <span class="size-2 shrink-0 rounded-full" :class="statusDot[status]" aria-hidden="true" />
  <span class="truncate">{{ status }}</span>
</span>
```

A deadline badge on a phone row (`TicketSla.vue`):

```vue
<Badge v-if="sla" :theme="sla.theme" variant="subtle" :label="sla.label">
  <template #prefix>
    <span class="size-3" :class="sla.icon" aria-hidden="true" />
  </template>
</Badge>
```

## How much colour on one screen

Count the coloured things on a screen at rest. In a well-made list they are:
state dots, deadlines that are close or late, unread dots and avatars.
Everything else is gray. If the user asks for more colour, add it to one of
those meaningful places (a category dot, a chart series), never to surfaces,
headers or buttons.

## Make it yours

Which states exist and which of them are coloured, the deadline thresholds, the
category set. Keep one lookup per kind and gray for everything at rest.
