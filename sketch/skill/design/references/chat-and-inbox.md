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

- **Split**: a panes route (app-shell.md), so both sides reach the bottom.
  List `w-[22rem] shrink-0 border-e border-outline-gray-1`, the thread
  `flex min-w-0 flex-1 flex-col` with the messages in a `min-h-0 flex-1`
  `ScrollArea` and the composer under it. Each side owns one scrollbar.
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

## Excerpt: a queue of decisions

When each item asks for a decision (approve, reply, sign), group the list by
kind with a count per group, and open the item as who asks, what, the facts
that decide it in one row, then the actions. No composer.

```vue
<!-- list, a group header above its rows -->
<div class="flex items-center gap-1.5 px-3 pt-4 pb-1">
  <h2 class="text-sm text-ink-gray-6">Approvals</h2>
  <span class="text-sm tabular-nums text-ink-gray-5">4</span>
</div>

<!-- detail, in the right pane -->
<article class="mx-auto w-full max-w-2xl px-5 py-8 sm:px-10">
  <div class="flex items-center gap-3">
    <Avatar label="Priya Nair" size="2xl" />
    <div class="min-w-0">
      <div class="truncate text-base-medium text-ink-gray-9">Priya Nair</div>
      <div class="truncate text-sm text-ink-gray-5">Purchase request</div>
    </div>
  </div>
  <h2 class="mt-6 text-xl-semibold text-ink-gray-9">Two laptops for the design team</h2>
  <dl class="mt-6 grid grid-cols-2 gap-x-6 gap-y-4 sm:grid-cols-3">
    <div><dt class="text-sm text-ink-gray-5">Amount</dt><dd class="mt-1 text-base tabular-nums text-ink-gray-8">$3,840</dd></div>
    <div><dt class="text-sm text-ink-gray-5">Budget left</dt><dd class="mt-1 text-base tabular-nums text-ink-gray-8">$1,200</dd></div>
    <div><dt class="text-sm text-ink-gray-5">Needed by</dt><dd class="mt-1 text-base text-ink-gray-8">12 Oct</dd></div>
  </dl>
  <Alert class="mt-6" theme="amber" title="Over budget by $2,640" />
  <div class="mt-8 flex gap-2">
    <Button icon-left="lucide-check" label="Approve" />
    <Button label="Decline" />
  </div>
</article>
```

The row's right column says how long it has waited, amber when it is close
to due. The next item opens after a decision; the last shows "No pending
approvals" and a button to the next group.

## States

- **First use**: no threads, so the list area shows the empty state and the
  right side a quiet "Pick a conversation" placeholder (a `lucide-inbox`
  icon, one line).
- **No results**: a search that finds nothing, with Clear search.
- **Nothing left**: inbox zero gets its own calm message ("You're all caught
  up"), different from First use.
- **Long text**: previews truncate; message bodies wrap (`break-words`).

## On a phone

Two routes, `/inbox` and `/inbox/:id`: the list full width, then the thread with
Back in `PageHeaderMobile` and the composer pinned above the keyboard.

## Make it yours

Who talks to whom, the scopes, whether threads have status, inbox or chat
voice. Keep the frame, the row's three lines and the docked composer.
