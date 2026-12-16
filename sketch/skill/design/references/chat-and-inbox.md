# Chat and inbox

## When to use

- **Inbox**: messages from many people or threads that each need handling
  (client requests, support mail, approvals). A list on the left, the open
  thread on the right.
- **Chat**: a running conversation where speed matters more than triage.

## Components

- The thread list: the `List` family in feed mode (no `:columns`), with
  `v-model:active` for the open thread. Never a stack of hand-built divs.
- `Avatar` for people; `Badge` for a count or status; unread as a
  `size-2 rounded-full bg-surface-blue-7` dot plus `text-base-semibold` name.
- `TabButtons` for Inbox / Assigned / Done scopes; `TextInput` with a
  `lucide-search` `#prefix` for search.
- The composer: `Editor` from `frappe-ui/editor` with `CommentKit` (or
  `Textarea` for plain text) and a `Button` to send. Never a raw `<textarea>`
  or `<input>`.
- `Dropdown` for message and thread actions; `Tooltip` on icon buttons.

## The decisions

- **Split**: list `w-[22rem] shrink-0 border-e border-outline-gray-1`, the
  thread fills the rest. Under 768px, two routes: `/inbox` and `/inbox/:id`.
- **Row**: `h-auto py-2.5`, three lines: name and time (`text-sm
  text-ink-gray-5`, right aligned, fixed width), subject in `text-base
  text-ink-gray-8 truncate`, a one-line preview in `text-sm text-ink-gray-5
  truncate`.
- **Thread**: messages in `max-w-[770px] mx-auto space-y-6 px-5 py-5`; each
  message an `Avatar`, the name `text-base-medium`, the time `text-sm
  text-ink-gray-5`, then the body `text-p-base text-ink-gray-8`. Chat bubbles
  only for a 1:1 chat: theirs `bg-surface-gray-2`, yours `bg-surface-blue-2
  text-ink-gray-9`, `rounded-[18px] px-3 py-2 max-w-[70%]`.
- **Composer**: pinned to the bottom of the thread, `border-t
  border-outline-gray-1 p-3`, its own surface; Send is `variant="solid"`,
  disabled while empty. Enter sends in chat; Mod+Enter in an inbox.

## States

- **First use**: no threads, so the list area shows the empty state and the
  right side a quiet "Pick a conversation" placeholder (a `lucide-inbox`
  icon, one line).
- **No results**: a search that finds nothing, with Clear search.
- **Nothing left**: inbox zero gets its own calm message ("You're all caught
  up"), different from First use.
- **Long text**: previews truncate; message bodies wrap (`break-words`).

## Leave to the app

Who talks to whom, the scopes, whether threads have status. Keep the frame.

## Pitfalls

- A hand-built list with `<button>` rows and raw inputs.
- Bubbles for a business inbox: they waste width and hide who said what.
- Two scrollbars fighting: the list and the thread each own one `ScrollArea`.
