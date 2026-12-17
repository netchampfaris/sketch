# Personal home

## When to use

The first page of an app people use for their own work: where they stand
today, what needs them, what is next. Every number leads to an action. If
people come to see how a team or a business is doing, build `dashboard.md`.

## The decisions

- **Narrow column** `max-w-3xl`, no charts, no icon-tile page header: a
  greeting and the date open it. Something shared about today (who is out)
  can sit on the right of the greeting.
- **One strip of 2 to 4 numbers in one bordered box**, cells divided by
  hairlines. Each cell: a label, the number, one subtle button that acts on
  it. The buttons sit at the foot (`mt-auto`), so they line up.
- **Sections titled with their count** and, only when there are more rows
  than shown, a ghost "View all" on the right. At most 5 rows each.
- **Rows**: a face or icon, a title, a gray meta line, and on the right when
  it is due, amber when close. `mt-12` between sections: the gap is the divider.

## Install

`add_block('home')` copies a working `Home.vue` and its sample `data.ts` into
`src/components/blocks/home/`. It takes `greeting`, `stats` (label, value, an
action) and `sections` (title, count, rows, a View all route) as props, and an
`#aside` slot beside the greeting. Edit the copies to fit the app.

## States

- **First use**: the strip shows its labels with "None yet" and the buttons;
  each section becomes a dashed box with one line ("Nothing needs you").
- **Nothing left**: "You're all caught up" in the section, not an empty box.
- **Many items**: the count says 214, the section still shows 5 and View all.
- **Long text**: titles and meta lines `truncate`; the greeting wraps.

## On a phone

The strip stacks one cell per row; sections go one column; rows keep `py-2.5`.

## Make it yours

Which numbers lead and what each button does, the sections and their order,
the greeting's voice. Keep the column, the strip and the counted sections.
