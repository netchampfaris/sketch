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

## Install: a checklist with progress

`add_block('checklist')`: "3 of 8 done", one bar segment per step, locked steps
that say what unlocks them, the current step open with its actions (the first
finishes it, Skip skips it). Pass `title` and `steps`, or edit its `data.ts`.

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
