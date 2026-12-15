---
name: contribute
description: Adds an option to a Sketch prototype someone else owns, from the `src/variants/@<username>/` folder, with a `<variant>` tag that says which set it joins. Use when `list_prototypes` marks a prototype with the editor role, when the user asks to add their take, variant or option to another person's prototype, or when a write is refused outside `src/variants/@<username>/`.
---

# Adding an option to someone else's prototype

`list_prototypes` marks a prototype `role: "editor"` when its owner invited you.
Its `slug` is `<owner>/<slug>`: pass that as `prototype` everywhere. You can add
your take on a part of it. You cannot change the owner's page.

Asked to fix something on the owner's page (a typo, a bug, a wrong colour), say
you can't edit their files, then build the fix as an option of that part in
your folder, so the owner can make it the default with one click.

What you can do there:

- Read every file (`list_files`, `read_files`) and run `check`.
- Write, edit and delete files **only under `src/variants/@<your username>/`**.
  Sketch refuses any other path. Files are `.vue`, `.ts` or `.js`; no CSS files.
- `commit` with the user's message. Your commits carry your name. Use
  `list_versions` to see your own.
- Nothing else: no notes, tweaks, default, name, runtime or restore. Those are
  the owner's.

One option is one `.vue` component with a `<variant>` tag. The tag says where
the option goes. Sketch adds it next to the owner's options and labels it "Made
by you". It starts as an extra option, and a mistake in it shows in its own
option only.

When the owner makes your option the default, it moves into their files
(`src/variants/adopted/`) and leaves your folder. Only they can change it from
then on. To try another take, add a new option.

```vue
<!-- src/variants/@arohi/kpi-strip-compact.vue -->
<variant set="KPI strip" name="Compact" />

<script setup>
import { Badge } from 'frappe-ui'
</script>

<template>
  <div class="flex gap-4 text-p-sm">…</div>
</template>
```

- `set="KPI strip"` adds an option to the owner's existing
  `<Variants name="KPI strip">`. The component is standalone: copy the sample
  data it needs into your file. Read the owner's file first and match its look.
- `component="src/components/KpiStrip.vue"` starts a set around that component,
  for a part that has no options yet. The owner's original becomes option 1
  and stays the default; your component replaces it where it is used and
  receives the same props and slots, so keep its interface.
- `name` is the option's label ("Compact"), up to 60 characters.
- `from="compact"` when your option is a take on one existing option, named by
  its slot or variant value: `<variant set="KPI strip" name="Dense" from="compact" />`.
- No `<style>` block: use Tailwind classes. Import from `frappe-ui` and from
  your own folder. You may import the owner's components to reuse them, never
  change them.
- A file without a `<variant>` tag is a helper your options can import.
- Keep to 30 small files. Delete an option with `delete_file`.

How to choose what your option changes: the `variants` skill.
