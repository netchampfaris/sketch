# Tokens

Semantic tokens flip with the theme. Raw palette classes do not.

## Ink, for text and icons

`text-ink-{base | gray-1..9 | red|green|amber|blue|cyan|pink|violet|orange|purple|teal|yellow-1..9 | blue-link}`

| Token | Role |
|---|---|
| `ink-gray-9` | page default, strongest values, unread titles, KPI figures |
| `ink-gray-8` | titles, headings, primary content |
| `ink-gray-7` | secondary values, table cells, descriptions |
| `ink-gray-6` | field labels, form icons |
| `ink-gray-5` | timestamps, counts, captions, meta |
| `ink-gray-4` | ids with `tabular-nums`, decorative glyphs |

`text-ink-blue-link` for links. `text-ink-red-5` for error and negative.
`text-ink-green-5` for success and positive.

## Surface, for backgrounds

`bg-surface-{base | gray-1..10 | <colour>-1..10 | sidebar | elevation-1..3}`.
`base` is the page. `gray-1` and `gray-2` are subtle and hover. `gray-3` is
pressed. `sidebar` is the sidebar. `elevation-2` is a dialog body.
`elevation-3` is a selected row. `red-2`, `green-2`, `amber-2` and `blue-2` are
tinted banners.

## Outline, for borders and rings

`border-outline-{base | gray-1..9 | <colour>-1..10 | elevation-1..2}`.
`gray-1` and `gray-2` are the default borders. Focus rings are global and
automatic: never add your own.

Ink and surface chromatic ramps do not share numeric steps. Do not swap the
number across categories.

## Type

Two parallel scales, same pixel sizes, different line heights. `text-*` is
tight, for single-line labels: headings, button text, badges, table cells,
stat values, "2h ago". `text-p-*` is loose, for anything that wraps:
paragraphs, descriptions.

| Class | Size | Use |
|---|---|---|
| `text-2xs` / `text-p-2xs` | 11px | micro labels, tiny captions |
| `text-xs` / `text-p-xs` | 12px | captions, meta |
| `text-sm` / `text-p-sm` | 13px | secondary labels and paragraphs |
| `text-base` / `text-p-base` | 14px | body, the default |
| `text-md` / `text-p-md` | 15px | dense section labels |
| `text-lg` / `text-p-lg` | 16px | section subheads |
| `text-xl` / `text-p-xl` | 17px | card and panel titles |
| `text-2xl` | 18px | page titles |
| `text-3xl` | 20px | prominent page titles |

Composites such as `text-base-semibold` and `text-lg-semibold` read better than
a size plus a weight. Letter spacing is tuned: do not override it.

**Never uppercase a heading.** No `uppercase`, no faked all-caps with
`tracking-wider`. Sentence case: "Recent activity", not "RECENT ACTIVITY".
Separate a quiet section label with size and colour, such as
`text-sm text-ink-gray-5`.

## Radius

`rounded-1` 4px for tags. `rounded-4` 8px for inputs, buttons and list items,
the default. `rounded-5` 10px for cards. `rounded-6` 12px for dialogs.
`rounded-full` for avatars and status dots.

## Shadow

`shadow-sm` cards. `shadow-md` popovers. `shadow-lg` dialogs. `shadow-xl`
floating panels.
