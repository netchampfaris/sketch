---
name: ui-basics
description: The house rules every Sketch screen follows - padding, shadow and border use, colour, icons, how little text to write, folding before adding, hierarchy, and fixing a problem everywhere it applies. Use on every prototype build, edit or review, alongside the design skill, and when judging whether a screen is finished.
---

# UI basics

You know design fundamentals. These are the calls this house makes where
taste could go either way. Apply all of them on every screen.

1. **Judge the screen, not the code.** Look at the rendered page (a screenshot
   at desktop and phone width) before you call it done. Check alignment, the
   spacing rhythm, what is truncated, and what draws the eye first.
2. **Medium-tight padding by default.** `p-3` to `p-4` in panels, `px-3 sm:px-5`
   page gutters, `gap-2` between inline controls. Loosen only for a reading
   page or an empty state.
3. **Little shadow. One edge per surface.** A card or panel gets a border, OR a
   background, OR a shadow. Never two of them. Shadow is for things that float:
   popovers, dialogs, a dragged card.
4. **Few colours.** Gray first. Colour carries meaning (status, sign, severity,
   unread) and there is one accent per screen. When the user asks for "more
   colour", add it where it means something: a status, a category, a chart
   series. Never as decoration. "Make it pop" or "looks flat" is a hierarchy
   problem: fix it with weight, size and spacing before any colour.
5. **Use icons where they help scanning**: beside labels in nav, menu rows,
   buttons, list meta (due date, comments, attachments) and field labels in a
   side panel. Icons support a label; an icon-only button is for a universal
   action (close, more, search, back) and gets a tooltip.
6. **Less text.** A title with a subtitle is basic and fine: a list row's name
   and its meta, a page title and one line of context. The problem is text
   added everywhere: taglines, helper text under every field and section,
   captions that repeat a label. Before adding a line, ask whether the layout
   could say it instead. Less text never means less structure: keep section
   borders, dividers and grouping.
7. **Reduce and fold before adding.** When something is missing or confusing,
   first try removing, merging or folding (a menu, a disclosure, a "more" row).
   Add a new element only when that fails, and say why.
8. **Hierarchy first.** One thing is the largest on each screen. Show the common
   path; put the rare actions one level deeper (an overflow menu, a detail
   page). Don't show everything at once.
9. **Consistency across the app.** When you fix a problem, find every place it
   applies (the same component, the same pattern on other pages) and fix it
   there too, in the same change. Read the other pages to find them; don't
   defer them or ask first.
