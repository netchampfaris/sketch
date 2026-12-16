# Forms and wizards

## When to use

- **Dialog form**: creating a record with up to about six fields ("New job",
  "New ticket"). The default.
- **Page form**: a long record that is written, not filled (a job description,
  an article): a focused page, `max-w-[770px]`, no sidebar.
- **Wizard**: only when later steps depend on earlier answers, or the whole
  thing is long enough that people stop halfway. Three to five steps.

## Components

- `Dialog` with `v-model:open`, `title`, and `actions` (the primary first,
  `variant: 'solid'`). The fields go in its default slot (frappe-ui 1.3.0 has
  no `#body-content`). Never a hand-built overlay.
- `FormControl` for every field (`type="text" | "textarea" | "select"`), or
  the specific input: `Select`, `Combobox`, `MultiSelect`, `DatePicker`,
  `TimePicker`, `Switch`, `Checkbox`, `RadioGroup`, `FileUploader`. Each takes
  `label`, `description`, `error`, `required`. Never a raw `<input>` or a
  separate `<label>`.
- `Editor` from `frappe-ui/editor` with `RichTextKit` for long text.
- Wizard steps: `TabButtons` (read-only progress) or a row of step labels, and
  `Progress` for a long one. frappe-ui has no stepper component.
- On a phone, a dialog form becomes a `BottomSheet`.

## The decisions

- Fields `space-y-4`; two short fields may sit in `grid grid-cols-2 gap-4`.
- Required fields carry `required`; no asterisk legend.
- Errors appear on submit, beside the field (`error` prop), plus a focus on the
  first one. Never an alert at the top listing them.
- **Wizard**: one question group per step; Back (`variant="subtle"`) and
  Continue (`solid`) bottom right; the step count ("Step 2 of 4") in
  `text-sm text-ink-gray-5`. A summary step before the final action.
- Sensible defaults filled in; optional fields behind "More options" (a ghost
  `Button` that reveals them).

## States

- **Error**: the field's `error` prop, and the submit action's `loading` while
  saving.
- **Long text**: textareas grow; titles truncate with `truncate`, never wrap
  the dialog wider.
- **First use**: defaults filled in, so the form never opens blank.

## Excerpt

```vue
<Dialog v-model:open="open" title="New job" :actions="[{ label: 'Post job', variant: 'solid', onClick: post }]">
  <div class="space-y-4">
    <FormControl v-model="job.title" label="Title" required :error="errors.title" />
    <div class="grid grid-cols-2 gap-4">
      <FormControl v-model="job.team" type="select" label="Team" :options="teams" />
      <FormControl v-model="job.location" label="Location" />
    </div>
    <FormControl v-model="job.summary" type="textarea" label="Summary" :rows="4" />
  </div>
</Dialog>
```

A wizard step is the same body inside a focused page (`mx-auto max-w-xl px-5
pt-10`): "Step 2 of 4" in `text-sm text-ink-gray-5` above a `text-xl-semibold`
question, the fields, then a footer `mt-8 flex justify-end gap-2` with Back
(`subtle`) and Continue (`solid`).

## On a phone

A dialog form becomes a `BottomSheet` with the same fields, one column (the
two-up `grid-cols-2` becomes `grid-cols-1`); the action stays full width at
the bottom.

## Make it yours

Which fields, their order, the words, and whether it is one dialog or steps.
Ask only what the next screen needs.

## Pitfalls

- A wizard for five fields.
- Placeholders as labels.
- A form page with a sidebar and a header for something a dialog holds.
