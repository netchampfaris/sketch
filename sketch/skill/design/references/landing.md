# Landing page

## When to use

A public page that explains the product to someone who has not used it and
gets them to one action (sign up, book a demo, apply). Not an app screen: no
sidebar, no app shell.

## Components

- `Button` for every call to action (`solid` gray for the main one, `subtle`
  or `ghost` for the second), `Badge` for a small eyebrow label, `Avatar` for
  testimonials, `FormControl` for an inline email capture.
- Real product screens as the hero picture: build a small, static slice of the
  app's own UI with frappe-ui components inside a framed surface, rather than
  a stock illustration.

## The decisions

- **Width**: content `mx-auto max-w-5xl px-5`; text blocks `max-w-2xl`.
- **Top bar**: `h-14`, logo left, two or three ghost links (`max-sm:hidden`)
  and the main action right. Sticky with `bg-surface-base border-b`.
- **Hero**: `pt-20 pb-16`, the headline `text-[32px] sm:text-[44px] leading-tight
  font-semibold text-ink-gray-9` (the type scale stops at 26px; a hero is the one place to go past it), one sentence of `text-lg text-ink-gray-6`,
  then the two actions `gap-2`. The product picture under it, `rounded-6
  border shadow-xl` (it floats; this is where a big shadow earns its place).
- **Sections**: `border-t border-outline-gray-1 py-16`, each a heading
  `text-[26px] leading-tight font-semibold text-ink-gray-9 max-w-2xl` and, `mt-8`
  under it, either a three-column feature grid (`grid gap-8 sm:grid-cols-3`, a
  `lucide-*` icon `size-5 text-ink-gray-6`, a `text-base-semibold` title, two
  lines of `text-p-base text-ink-gray-6`) or one picture with text beside it.
  Three or four sections, then a closing call to action (the hero's heading
  size, its two buttons) and a quiet footer `border-t py-8 text-sm
  text-ink-gray-5`.
- Gray first still holds: one accent, used on the main action or a single
  highlight.

## States

A landing page has none of the app's states; check Long text (a long product
name, a translated headline wraps within `max-w-2xl`).

## On a phone

One column; the hero picture scales down (`w-full`), never crops the UI to
illegibility; the top bar keeps the logo and the main action only.

## Make it yours

The voice, the headline, the story order, the picture, the one accent. This
page carries more personality than any app screen. Keep the widths, the type
sizes and the section rhythm.

## Pitfalls

- Generic gradient blobs and stock icons in coloured circles.
- Five calls to action.
- Raw palette colours: tokens hold here too.
