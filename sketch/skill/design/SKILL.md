---
name: design
description: The frappe-ui design language for Sketch prototypes - principles, screen shapes, geometry, colour with meaning, icon sizes, empty and loading states - plus a library of design references distilled from frappe-ui's own apps, organised by design decision (app shell, lists, toolbars, record pages, cards and boards, status and colour, empty states, phone layouts, motion, phone fixes). Use when designing or restyling any screen of any kind of app, choosing a layout, making a screen work on a phone, or when a prototype looks generic, cluttered or unfinished.
---

# Design language

Every prototype is a frappe-ui app: quiet, dense, gray first. These rules hold
for any domain. Pair them with the `ui-basics` skill.

## Principles

1. **Gray first.** Ink-gray on surface-base. Colour only where it carries
   meaning. The primary button is `solid` plus `gray`.
2. **Hierarchy through ink, not boxes.** The ink ladder, the type scale and
   `divide-y divide-outline-gray-1`. A border must earn its place.
3. **One primary action per screen**, usually in the page header. Everything
   else is `subtle` or `ghost`.
4. **Dense but breathable.** 13 to 14px body, 40 to 60px rows, 48px header,
   generous padding at the bottom of a scroll area.
5. **Alignment over flow.** A repeating trailing element (a badge, a date, an
   avatar) gets a fixed-width column, not a ragged flex row.
6. **Icons support a label.** Icon-only buttons are for universal actions only.
7. **At most one accent per screen.**

## Screen shapes

Pick by the shape of the problem, not the domain. The references below show
each one built.

| The user needs to | Shape | Composition |
|---|---|---|
| work through many similar records | Data table | `List` with `:columns`, `ListHeader`, rows `h-14` with a meta line |
| skim a stream (messages, activity) | Feed list | `List` in feed mode, two or three lines per row, unread in bold |
| move things through stages | Board | columns on `bg-surface-gray-1`, cards on `bg-surface-elevation-1` |
| read and change one record | Record page | tabs and activity on the left, a `w-[22rem] border-s` field panel on the right |
| browse visual items | Grid | cards with a preview, `grid-cols-2 gap-2 sm:grid-cols-[repeat(auto-fill,minmax(11rem,1fr))] sm:gap-3` |
| write | Compose | focused page, no sidebar, `Editor` plus `EditorFixedMenu`, `max-w-[770px]` |
| see how things stand | Dashboard | centred `max-w-4xl space-y-6`, KPI strip as `divide-x divide-outline-gray-2` |
| change settings | Settings | `SettingsDialog`, nav groups, `space-y-11 pt-6` sections of `SettingsRow` |

A list and its detail are two routes with the id as a parameter, not one
component with a toggle. The top bar holds `Breadcrumbs` on every page: one
crumb on a page opened from the sidebar, the parent first on a nested one.
Never a plain title or a heading there.

## Geometry

Sidebar `14rem`. Page header `min-h-12`. Gutters `px-3 sm:px-5`, the same pair
on header and body. Reading pages `max-w-[940px]` centred, prose
`max-w-[770px]`, dashboards `max-w-4xl`. Stacks: sections `space-y-6`, form
fields `space-y-4`, sidebar nav `space-y-0.5`, inline actions `gap-2`. Page top
`pt-5`, scroll-area bottom `pb-10` or more. The layout swaps for phone below
768px (`max-md:`, or `useMediaQuery('(min-width: 768px)')`), not at `sm`. On a phone,
rows and sheet items are at least `h-11` (44px) and header icon buttons are
`size="lg"` (40px, the largest `Button`).

## Colour with meaning

Status and unread dots `bg-surface-{red,amber,blue,green}-7`. Negative
`text-ink-red-5`, positive `text-ink-green-5`. Map status in one lookup:
`({ open: 'blue', closed: 'gray', error: 'red', done: 'green' })[s] ?? 'gray'`.
Not encoding state, sign, severity or unread? Then it is gray.

## Icons

`size-4` default, `size-3.5` inline meta, `size-5` a phone row's leading icon,
`size-2` a status dot. Muted icons are `text-ink-gray-5` or `-6`, never the
text's own ink.

## Empty, loading and hover states are part of the screen

Every list gets two empty states: First use (nothing exists yet; the primary
action) and No results (a search or filter found nothing; a Clear filters
button). Every screen that loads gets a skeleton. With
no server, loading is a demo state (`useDemoState`, see the `variants` skill)
that holds the skeleton still until it is switched, never a timer.

```ts
const view = useDemoState('State', ['Default', 'Loading', 'Empty'])
const loading = computed(() => view.value === 'Loading')
const rows = computed(() => (view.value === 'Empty' ? [] : ISSUES))
```

```vue
<div class="flex flex-col items-center justify-center gap-3 py-16 text-center">
  <div class="rounded-full bg-surface-gray-2 p-3 text-ink-gray-5">
    <span class="lucide-inbox size-6" aria-hidden="true" />
  </div>
  <p class="text-base-medium text-ink-gray-8">No issues yet</p>
  <Button variant="solid" theme="gray" icon-left="lucide-plus" label="New issue" class="mt-2" />
</div>
```

## Working code for each screen

Sketch's recipes are finished frappe-ui apps. Before you write one of these
screens, read its files with `get_skill` and `{"file": "recipes/<path>"}`,
copy them, then adapt: rename, re-word, cut what the request does not need,
and rewrite their `../lib` and `../shell` imports. Keep the structure, the
components and the classes; change the content.

| Screen | Read and adapt |
|---|---|
| App shell | `recipes/deals/src/App.vue` |
| List or table | `recipes/deals/src/components/DealsListPage.vue`, `recipes/deals/src/components/DealsRows.vue`, `recipes/deals/src/components/DealsToolbar.vue`, `recipes/deals/src/components/DealsEmpty.vue` |
| Ticket or queue list | `recipes/tickets/src/components/TicketListFrame.vue`, `recipes/tickets/src/components/TicketRows.vue`, `recipes/tickets/src/components/TicketToolbar.vue` |
| Detail page | `recipes/deals/src/components/DealPage.vue`, `recipes/deals/src/components/DealHeader.vue`, `recipes/deals/src/components/DealSidePanel.vue` |
| Kanban board | `recipes/deals/src/components/DealsBoard.vue`, `recipes/deals/src/components/DealCard.vue` |
| Settings | `recipes/discussions/src/components/AppSettings.vue`, `recipes/discussions/src/components/settings/NotificationsPanel.vue`, `recipes/discussions/src/components/settings/UsersPanel.vue` |
| Create form | `recipes/deals/src/components/DealNewDialog.vue` |
| Chat, inbox or thread | `recipes/discussions/src/components/DiscussionList.vue`, `recipes/discussions/src/pages/Thread.vue`, `recipes/discussions/src/components/ThreadPost.vue` |

No recipe covers a dashboard, a calendar, onboarding or a landing page: build
those from the rules above and the references below.

## References

Before you build a new screen, read the ones that match its decisions (a list
page needs at least `lists.md` and `toolbars-and-filters.md`). Each says when to use
the pattern, the decisions that make it look right, and a short excerpt from
a frappe-ui app built that way. They transfer to any domain. Take a layout for
its structure, not its content: fill its sections with what suits the request
(a record page needs no activity timeline). Keep the reference's content when
it fits better.

| File | Read when you decide |
|---|---|
| [references/app-shell.md](references/app-shell.md) | the navigation: sidebar, sections, counts, account menu, phone tab bar |
| [references/toolbars-and-filters.md](references/toolbars-and-filters.md) | the page header, primary action, search, filters, sort, scope tabs |
| [references/lists.md](references/lists.md) | rows and columns, density, meta lines, grouping, selection, keyboard |
| [references/record-page.md](references/record-page.md) | a page for one record: header, tabs, field panel, activity, composer |
| [references/cards-and-boards.md](references/cards-and-boards.md) | cards, a board of stages, a grid of previews, drag |
| [references/status-and-colour.md](references/status-and-colour.md) | how status, priority, deadlines, categories and people are shown |
| [references/empty-and-loading.md](references/empty-and-loading.md) | first use, no results, nothing left, loading |
| [references/phone-layouts.md](references/phone-layouts.md) | how a desktop screen becomes a phone screen |
| [references/motion-and-feel.md](references/motion-and-feel.md) | press and hover states, transitions, easing, reduced motion |
| [references/phone-web.md](references/phone-web.md) | phone fixes: tap, scroll, viewport height, inputs that zoom |
| [references/whole-files.md](references/whole-files.md) | a complete small app to start from: router, shell, list, detail |

Sources and licences: [references/credits.md](references/credits.md).
