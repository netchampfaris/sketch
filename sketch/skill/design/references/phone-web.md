# Phone fixes for a web prototype

The small platform details that make a prototype feel like an app on a phone
instead of a website. Sketch owns the page's viewport tag; these are the parts
a prototype controls. Distilled from Emil Kowalski's mobile-native skill (see
credits.md).

| Symptom | Fix | Why |
|---|---|---|
| The page zooms into a field on focus | inputs at 16px on touch: `max-md:text-[16px]` on a hand-made input | iOS zooms on focus under 16px and does not zoom back |
| A bottom bar sits under the browser's toolbar | `h-dvh` or `min-h-dvh` on the app shell instead of `h-screen` | `100vh` is the height with the browser chrome hidden |
| A hover style sticks after a tap | gate hover-only reveals: `[@media(hover:hover)]:hover:…`, and show them on touch | touch fakes a hover that stays until the next tap |
| A gray flash on every tap | `[-webkit-tap-highlight-color:transparent]` on the shell, plus an `active:` state on everything tappable | the browser's flash fights your own press state |
| Taps feel late | `touch-manipulation` on tappable rows and tiles; style `active:`, not only `@click` | no double-tap-zoom wait; feedback on press, not release |
| Long-press selects a button's text | `select-none` on controls and rows, never on content | a control's label is not content |
| Scrolling a panel scrolls the page behind | `overscroll-contain` on inner scroll areas and sheets | stops scroll chaining |
| A horizontal strip scrolls the page | `overflow-x-auto` with `snap-x snap-mandatory` and `snap-start` on items | the browser's own physics, no gesture code |
| Content hides under the home indicator | `pb-[env(safe-area-inset-bottom)]` on a bottom bar or sheet you made | `MobileShell` and `BottomSheet` already pad themselves |

- Set the keyboard for the field: `inputmode="numeric"` for codes,
  `inputmode="decimal"` for amounts, `type="email"`, `type="tel"`,
  `enterkeyhint="search"` or `"send"` so the return key says what it does.
- Never disable zoom to stop the input zoom; fix the font size.
- Big targets: rows and sheet items at least `h-11` (44px); icon buttons in a
  phone header `size="lg"` (40px, the largest `Button`).
- `check` with `viewport: {"width": 390, "height": 844}` shows layout, not
  touch feel. Say what you could not verify.
