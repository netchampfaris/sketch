# Node diagrams


## When to use

Anything drawn as boxes joined by lines: an org chart, a reporting line, a
workflow or approval chain, a decision tree, a sitemap. People find one box,
see what hangs under it, and open it. Not for a list that only looks like a
tree: indent that instead.

## The decisions

- **A panes route** (app-shell.md) with a canvas that fills it: a dot grid
  that moves with the drawing, drag to pan, a zoom bar bottom left, a
  `Combobox` "Find a person" top left. No page header.
- **Nodes are small and alike**: `w-52`, a face or icon, a name, one gray
  line. Everything else opens in a card or sheet when the node is clicked.
- **Lines are borders**, so an elbow is one element with a real rounded
  corner (`rounded-tl-[12px]`), in `border-outline-gray-3`.
- **Collapse with a count**: a pill under the node, "3" and a chevron, opens
  its children. Open only the path to what matters first (you, the current step).
- A team where nobody has reports stacks in a column under its lead; teams
  that branch again spread in a row.

## Install

`add_block('node-diagram')` copies `NodeCanvas.vue` (dot grid, drag to pan,
zoom bar, Expand all, a `#card` slot for the clicked node) and `TreeNode.ts`
(the recursive node and its lines). Pass `root` (id, name, meta, icon,
children) and `startOpen`.

A flow of steps (a workflow, an approval chain) is the same node in a column:
a `h-8 border-l` line between nodes, a ghost `+` on the line to add a step,
and a branch drawn as a row of children joined like the tree.

## States

- **First use**: one node (the root, or "Start") and a solid button to add
  the first child.
- **Many items**: 200 people are fine collapsed; the search flies to anyone
  and opens the path to them.
- **Long text**: names and roles `truncate` inside `w-52`; the card shows the rest.

## On a phone

The same canvas at 80% zoom, the zoom bar without labels, and the clicked
node's card as a sheet from the bottom.

## Make it yours

What a node is, its one gray line, what opens on click, which path opens
first. Keep the small alike nodes, border lines and the count pill.
