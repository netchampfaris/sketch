# Record page

## Contents

- When to use
- Header
- Body: work on the left, facts on the right
- The field panel
- Activity and composer
- States
- On a phone
- Make it yours

## When to use

One thing people read, discuss and change: a ticket, a deal, a task, a
booking, a member, an order. The page answers "what is it, where does it
stand, what happened, what do I do next".

## Header

- `Breadcrumbs` with the parent list first: `Projects / Active / Website
  relaunch`. The last crumb is the record.
- On the right: previous and next as ghost `lucide-chevron-up` /
  `lucide-chevron-down` icon buttons (with a tooltip naming the shortcut), then
  the record's state as a `subtle` dropdown button with its dot, then a ghost
  `lucide-ellipsis` menu for everything else.
- The state button is the main control of the page. It is not a solid button
  and not a coloured badge.

```vue
<PageHeader>
  <div class="min-w-0 flex-1">
    <Breadcrumbs :items="crumbs" />
  </div>
  <div class="flex shrink-0 items-center gap-1">
    <Button variant="ghost" icon="lucide-chevron-up" aria-label="Previous ticket" :disabled="!previous" @click="goTo(previous)" />
    <Button variant="ghost" icon="lucide-chevron-down" aria-label="Next ticket" :disabled="!next" @click="goTo(next)" />
    <Dropdown :options="statusOptions" align="end">
      <Button variant="subtle" :label="ticket.status" icon-right="lucide-chevron-down">
        <template #prefix>
          <span class="size-2 rounded-full" :class="statusDot[ticket.status]" aria-hidden="true" />
        </template>
      </Button>
    </Dropdown>
    <Dropdown :options="menu" align="end">
      <Button variant="ghost" icon="lucide-ellipsis" aria-label="More actions" />
    </Dropdown>
  </div>
</PageHeader>
```

## Body: work on the left, facts on the right

- Left: `Tabs` over the kinds of activity (Activity, Comments, Files,
  Notes), each tab with an icon in its `#prefix` and a count in its `#suffix`
  when it has items. The tab bar sits outside the scroll area, `h-12`, padded
  `px-3 sm:px-5` like the content. The content column is `max-w-[720px]`.
- Right: the field panel, `w-[22rem] shrink-0 border-s border-outline-gray-1`,
  its own `ScrollArea`.
- A tab's add action ("New note") sits at the right end of the tab bar as a
  small `subtle` button with `lucide-plus`, not inside the tab content.

## The field panel

- **Identity first**: a large avatar or logo (`size="3xl"`), the name in
  `text-base-medium text-ink-gray-8`, then one or two lines of
  `text-p-sm text-ink-gray-5` (email, organisation). Under it, the few
  facts that are running clocks or money, in plain rows.
- **Quick actions** as a row of small subtle buttons (Email, Open link) with icons;
  rarely used ones icon-only.
- **Sections fold.** Each section is a `border-t` band, `px-5 py-3`, whose
  header is a ghost button: the title, a count `Badge` when it holds a list, a
  chevron that turns. A pencil or plus on the right edits or adds.
- **Fields are a two-column grid of label and control**:
  `grid-cols-[6.5rem_minmax(0,1fr)]`, labels `text-base text-ink-gray-5` at
  `h-7`. The value IS the control: a ghost button showing the value with its
  icon or dot, which opens a dropdown. No separate edit mode, no input boxes
  at rest.

```vue
<section class="border-t border-outline-gray-1 px-5 py-3">
  <Button variant="ghost" size="sm" label="Properties" :aria-expanded="open" class="-ml-2 text-ink-gray-8" @click="open = !open">
    <template #suffix>
      <span class="lucide-chevron-down size-4" :class="!open && '-rotate-90'" aria-hidden="true" />
    </template>
  </Button>
  <dl v-if="open" class="-mx-2 mt-1.5 grid grid-cols-[6.5rem_minmax(0,1fr)] items-start gap-y-1">
    <template v-for="row in fields" :key="row.field">
      <dt class="flex h-7 items-center pl-2 text-base text-ink-gray-5">{{ row.label }}</dt>
      <dd class="min-w-0">
        <Dropdown :options="optionsFor(row.field)">
          <Button variant="ghost" :icon-left="row.icon" :label="record[row.field]" />
        </Dropdown>
      </dd>
    </template>
  </dl>
</section>
```

## Activity and composer

- A vertical spine on the left (`border-s` through small dots or avatars).
  System events are one quiet line: who in `text-ink-gray-8`, what in
  `text-ink-gray-5`, the time right-aligned. Messages are bordered blocks
  (`rounded-5 border`) with a header row (name, to whom, actions, time) and the
  body below; an internal note sits on `bg-surface-gray-2` with a lock badge.
- The composer is docked at the bottom of the left column: one rounded input
  row with the author's avatar, a placeholder that names the action ("Send a
  reply"), an expand icon, and a separate button to switch to a comment. It
  grows into an editor when focused.

## States

Loading: the field panel's rows as `Skeleton class="h-7"` bars, the activity as
three skeleton blocks. First use: an activity tab with nothing in it says so in
one gray line, and the composer is still there. Long text: the last crumb
truncates; a long title wraps in the body, never in the header.

## On a phone

Under 768px the field panel is not beside the content: one column: title, the key fields in a card
(`rounded-5 bg-surface-elevation-1 p-4 shadow-sm`, no border), then the
description, then activity. The header is Back, the short id, and a menu. Tabs
scroll sideways. See phone-layouts.md.

## Make it yours

Which tabs exist (a record may have no activity at all), which facts head the
panel, what the state button holds. Keep the header, the two columns and the
value-as-control fields.
