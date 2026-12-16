# Calendar

## When to use

When *when* is the main question: schedules, bookings, interviews, content
plans, shifts. If people mostly scan what is next, an agenda (a list grouped by
day) beats a month grid; offer both.

frappe-ui 1.3.0 has no calendar component (`Calendar` is not available). Build
the grid from layout and tokens as below, with real components for everything
inside it.

## Components

- `PageHeader` with `Breadcrumbs`, the period title, `Button`s for previous /
  Today / next (`icon="lucide-chevron-left"`, `label="Today"`,
  `icon="lucide-chevron-right"`), `TabButtons` for Month / Week / Agenda, and
  the one primary action ("New event").
- `dayjs` for every date. `DatePicker` to jump to a date.
- Events: a small `button` per event is fine (it is a row, not a control), or
  a `Popover` with the event's details on click; `Dialog` to create.
- Agenda: the `List` family with `ListGroup` per day.

## The decisions

- **Page**: a panes route (app-shell.md); the grid fills the height,
  `grid flex-1 grid-cols-7 grid-rows-[auto_repeat(5,minmax(7rem,1fr))]
  border-s border-t border-outline-gray-1`, inside `px-3 pb-5 sm:px-5`.
- **Month grid**: the weekday header `text-sm text-ink-gray-5` with `h-8 px-1.5`
  and a `border-b border-e`, day cells `border-b border-e
  border-outline-gray-1 p-1.5` with the date as `text-sm tabular-nums`. Days outside the month `bg-surface-gray-1
  text-ink-gray-4`. Today: the date number in a `size-6 rounded-full
  bg-surface-gray-3 text-ink-gray-9 font-semibold` circle.
- **Event chip**: `truncate rounded-2 px-1.5 py-0.5 text-sm`, the colour from
  the event's *kind* only: `bg-surface-blue-2 text-ink-blue-8` and so on,
  through one lookup. "+3 more" as a ghost text link when a day overflows
  three chips.
- **Week view**: a time gutter `w-14 text-xs text-ink-gray-5`, hour rows
  `h-12 border-b border-outline-gray-1`, events absolutely placed with `top`
  and `height` from their times, `rounded-4 border-s-2 px-2 py-1`.
- Weeks start on Monday unless the domain says otherwise.

## States

- **First use**: the grid stays (an empty calendar is still a calendar) with
  one centred hint and the primary action over the current week.
- **Many items**: "+N more" per day; the agenda view is the scalable view.
- **Loading**: `Skeleton` blocks in three or four day cells.

## On a phone

Month becomes the agenda by default; a week strip (`grid grid-cols-7`, the
day letters and dots) above the agenda list. Week view shows three days.

## Make it yours

What an event shows, its kinds and colours, which view opens first. Keep the
grid, the chips and the one lookup for colour.

## Pitfalls

- Colour per event at random. Colour encodes the kind, nothing else.
- Raw palette colours (`bg-blue-100`): use `bg-surface-blue-2` tokens.
- A date library import: only `dayjs` resolves.
