# Sign-in and onboarding

## When to use

The first minutes: signing in, creating a workspace, inviting a team, getting
to the first useful thing. Its job is the first result, not a tour.

## Components

- A centred card with no app shell: `FormControl`/`TextInput`/`Password` for
  fields, `Button` `variant="solid"` full width for the action, `Divider` with
  "or" before a "Continue with Google" `variant="outline"` `Button`.
- Steps: plain step labels or `Progress`; `RadioGroup` or a grid of option
  tiles for a choice (tiles are bordered `button`s with a `lucide-*` icon).
- `Alert` for a sign-in error.
- In the app afterwards: a setup checklist (below), not a modal tour.

## The decisions

- **Page**: `min-h-screen grid place-items-center bg-surface-gray-1 px-4`; the
  card `w-full max-w-sm rounded-6 bg-surface-base p-6 shadow-sm` (a floating
  card earns its shadow) with the logo, a `text-xl-semibold` title, one line
  of `text-p-base text-ink-gray-5`, then fields `space-y-4`.
- **Steps**: at most four, each one question. Show "Step 2 of 3" and a Back.
  Skip is allowed on everything optional.
- **The last step lands in the app** with something already there: sample
  data or the thing they just made, plus the checklist.

## Excerpt: a checklist with progress

"3 of 8 done" and one bar segment per step. Locked steps say what unlocks
them. The current step is open with its actions; the rest are one line.

```vue
<script setup lang="ts">
import { computed, ref } from 'vue'
import { Avatar, Button, Progress } from 'frappe-ui'

const steps = ref([
  { id: 'domain', label: 'Connect your domain', owner: 'Ana Lima', due: 'Yesterday', late: true, done: true },
  { id: 'import', label: 'Import your contacts', owner: 'Ana Lima', due: 'Today', actions: ['Import CSV', 'Skip'] },
  { id: 'roles', label: 'Set roles and permissions', owner: 'Tom Berg', due: 'Fri', locked: 'Unlocks after Import your contacts' },
  { id: 'invite', label: 'Invite your team', owner: 'Tom Berg', due: 'Next Mon' },
])
const done = computed(() => steps.value.filter((s) => s.done).length)
const current = computed(() => steps.value.find((s) => !s.done && !s.locked)?.id)
const icon = (s) => (s.done ? 'lucide-circle-check text-ink-green-5' : s.locked ? 'lucide-lock text-ink-gray-4' : 'lucide-circle text-ink-gray-5')
</script>

<template>
  <section class="rounded-6 bg-surface-gray-1 px-3 py-4">
    <div class="flex items-center gap-2 px-2">
      <h2 class="min-w-0 flex-1 text-lg-semibold text-ink-gray-9">Set up your workspace</h2>
      <span class="shrink-0 text-sm tabular-nums text-ink-gray-5">{{ done }} of {{ steps.length }} done</span>
    </div>
    <div class="mt-4 px-2"><Progress :value="(done / steps.length) * 100" :intervals="steps.length" size="md" /></div>
    <div class="mt-4 flex flex-col gap-0.5">
      <div v-for="s in steps" :key="s.id" class="rounded-5 px-2" :class="s.id === current ? 'bg-surface-base py-3' : 'py-2'" :title="s.locked">
        <div class="flex items-center gap-3">
          <span :class="[icon(s), 'size-4 shrink-0']" aria-hidden="true" />
          <span class="min-w-0 flex-1 truncate text-base" :class="s.id === current ? 'text-base-medium text-ink-gray-9' : s.done || s.locked ? 'text-ink-gray-5' : 'text-ink-gray-8'">{{ s.label }}</span>
          <span class="hidden w-36 items-center gap-2 text-sm text-ink-gray-7 sm:flex"><Avatar :label="s.owner" size="sm" /><span class="truncate">{{ s.owner }}</span></span>
          <span class="w-20 shrink-0 text-right text-sm" :class="s.late && !s.done ? 'text-ink-red-5' : 'text-ink-gray-6'">{{ s.due }}</span>
        </div>
        <div v-if="s.id === current" class="mt-2 flex gap-2 ps-7">
          <Button v-for="(a, i) in s.actions" :key="a" :label="a" :variant="i ? 'subtle' : 'solid'" />
        </div>
      </div>
    </div>
  </section>
</template>
```

## States

- **Error**: wrong password as the field's `error`, not a toast.
- **Loading**: the action `Button` `loading`, fields disabled.
- **Checklist**: all done collapses it to one line ("All 8 done"); a skipped
  step counts as done and reads "Skipped" in gray.

- **First use** is this screen; **Long text**: a long workspace or product
  name wraps in the title, never widens the card.

## On a phone

The same card, `px-4` from the edges and no shadow; the actions stay full
width. The checklist drops the owner column; the due date stays.

## Make it yours

Which steps exist, the copy, the logo, whether there is a workspace at all,
who owns each checklist step. Keep the card, its width and one action per step.

## Pitfalls

- A carousel of feature slides.
- Asking for things the app can learn later.
- The app shell around a sign-in card.
