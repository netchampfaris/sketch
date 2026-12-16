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
  `variant: 'solid'`). Never a hand-built overlay.
- `FormControl` for every field (`type="text" | "textarea" | "select"`), or
  the specific input: `Select`, `Combobox`, `MultiSelect`, `DatePicker`,
  `TimePicker`, `Switch`, `Checkbox`, `RadioGroup`, `FileUploader`. Each takes
  `label`, `description`, `error`, `required`. Never a raw `<input>` or a
  separate `<label>`.
- `Editor` from `frappe-ui/editor` with `RichTextKit` for long text.
- Wizard steps: `TabButtons` (read-only progress) or a row of step labels, and
  `Progress` for a long one. There is no `Stepper` component.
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

- **Error**: the field's `error` prop, and the submit `Button` `loading` while
  saving.
- **Long text**: textareas grow; titles truncate with `truncate`, never wrap
  the dialog wider.

## Excerpt

```vue
<Dialog v-model:open="open" title="New job" :actions="[{ label: 'Post job', variant: 'solid', onClick: post }]">
  <template #body-content>
    <div class="space-y-4">
      <FormControl v-model="job.title" label="Title" required :error="errors.title" />
      <div class="grid grid-cols-2 gap-4">
        <FormControl v-model="job.team" type="select" label="Team" :options="teams" />
        <FormControl v-model="job.location" label="Location" />
      </div>
      <FormControl v-model="job.summary" type="textarea" label="Summary" />
    </div>
  </template>
</Dialog>
```

## Leave to the app

Which fields, their order, the words. Ask only what the next screen needs.

## Pitfalls

- A wizard for five fields.
- Placeholders as labels.
- A form page with a sidebar and a header for something a dialog holds.
