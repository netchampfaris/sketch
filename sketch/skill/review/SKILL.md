---
name: review
description: Reviews a Sketch prototype from its rendered pages and adds up to 5 ranked findings with add_notes, each drawn as a numbered box around the real elements it is about, with a short problem title and a fix. The person deletes the findings they disagree with and says "apply my notes". Use when the user asks to review, critique, audit or check the design or UX of a prototype, or asks "what's wrong with this" or "how can this be better".
---

# Reviewing a prototype

The person gets up to 5 numbered findings on the live prototype, each drawn as
a box around the elements it is about. They delete the ones they disagree
with, then say "apply my notes", and you fix the rest (`get_annotations`,
apply, `commit`, `clear_annotations`).

## 1. Look at the rendered page

Never review from the code alone. Use the user's browser if you have it.
Otherwise call `check` with `screenshot: true` at 1280 wide and again at 390
wide, `full_page: true`, with `routes` naming every page, including a concrete
detail path. Open each dialog and look at its open state. `check` cannot
click: without a browser, judge a dialog or a hidden tab from its code, anchor
its real elements (step 4) and never ask the person to open it for you. Read
the code only to find where a problem lives.

## 2. Judge

- Against the `ui-basics` and `design` skills. They are the standard; don't
  restate them in a finding, apply them.
- A hand-rolled copy of a frappe-ui component (tabs, a toggle, a menu, a
  dialog built from divs) is a finding. Its fix names the component to use.
- The journey: is the main task obvious on arrival? Does the screen say how
  much there is and what is left (counts, progress, totals)? Are the states
  handled: first use, no results, loading, error, long text, many items?

Leave out taste-only nitpicks that a user would not feel. Never propose helper
text, a tagline or a hint as a fix: fix the layout instead.

## 3. Rank and cut

Rank by what a user would notice first. Keep the top 5, one problem each. A
problem that repeats across the app is ONE finding on its first occurrence,
with "also on: …" in the fix, so it is fixed once and applied everywhere.

## 4. Add the findings

Call `add_notes` once with every finding:

```json
{
  "prototype": "your-slug",
  "notes": [
    {
      "route": "/deals",
      "file": "src/components/DealCard.vue",
      "selector": [".deal-card .deal-amount"],
      "text": ["$48,000", "$12,500", "$9,900"],
      "reveal": { "demo_state": { "name": "State", "value": "Many items" } },
      "title": "The amount competes with the deal name for attention",
      "fix": "Drop the amount to text-sm text-ink-gray-6 and keep the name text-base-semibold. Also on: DealRow, the deal page header."
    }
  ]
}
```

- `title`: the problem in plain words, at most 80 characters.
- `fix`: what to change, at most 200 characters.
- `selector` and `text` each take one value or a list. The box is drawn
  around every element they resolve to, so name all the elements the problem
  covers (all three misaligned cards, not one). Use selectors you confirmed in
  the page: a class, an id or a data attribute, never a `div:nth-of-type`
  chain. `text` is an element's exact visible text, the fallback anchor.
- `reveal` says what shows the area when it is not on screen on load: the
  demo state (`demo_state: {name, value}`), the `<Variants>` option
  (`option: {set, option}`), or the control to click (`click: {selector}` or
  `click: {text}`: a dialog's button, a tab). Leave it out for the default view.
- A problem inside a dialog or a tab: anchor the real elements inside it, name
  its button or tab in `reveal.click`, and for a dialog give its title as
  shown in `reveal.dialog`. Sketch boxes that control until the person clicks
  the finding, then opens it.
- Each call replaces earlier review findings the person has not applied yet.
  At most 15 per call.

## 5. Confirm placement

Call `get_annotations` and read `placed` on each review note.

- `placed: true`: done. Still check `placed_on` (its tag and text) is the
  elements you meant.
- `placed: false` with `around_on`: it fell back to the nearest container.
  Accept it when that container is the area the problem is about; otherwise
  re-anchor.
- `placed: false` with `reason` "behind a click" or "in another state": the
  area is not on screen yet, and Sketch boxes what shows it. Nothing to fix.
- `placed: false` with any other `reason` ("no match", "hidden", "more than
  one match"), or the wrong elements: re-anchor with another `add_notes` call
  carrying every finding, using better selectors or exact visible text.
- `placed` missing: the page has not been opened since. Tell the person to open
  it; the findings list opens on its own.

## 6. Reply

One or two lines: how many findings, on which pages. Never paste or summarise
the findings in chat; they are on the page.

> Added 4 findings on Settings and the New project dialog. Delete any you
> disagree with, then say "apply my notes".
 If more were worth adding, end with one line: "N smaller
things: want them added too?"

When nothing is worth flagging, say so in one line and add no findings.
