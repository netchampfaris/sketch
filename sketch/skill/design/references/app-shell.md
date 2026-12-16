# App shell and navigation

## When to use

Any app with more than one place to go. On a computer: a sidebar. On a phone:
a tab bar of the four or five places people go most, plus "You".

## The decisions

- **Sidebar, `14rem`, `border-r`, on `bg-surface-sidebar`.** Its header is the
  workspace (`SidebarHeader` with `title`, `subtitle` and a menu: switch
  workspace, settings, log out). No logo row, no tagline.
- **Search first**, as a `SidebarItem` with the shortcut on the right
  (`KeyboardShortcut combo="Mod+K"`). It opens a palette, not a page.
- **Places are grouped under quiet labels** (`SidebarLabel`, sentence case,
  `mt-4` above each group). Group by what the person is looking for (Views,
  Teams, Projects), not by data type.
- **Every place shows its count** on the right, in gray (`suffix` or a ghost
  `Badge`). A count is how people know "how much" without clicking. Show the
  count of what needs attention (open, unread, due), not the total.
- **Every item has an icon.** One icon family, `size-4`, `text-ink-gray-6`.
- **The foot holds the person's things**: notifications (with an unread
  count), settings, and the account with its avatar. They sit at the bottom,
  apart from the places, so the top half is only about the work.
- **The active item is the only filled row.** No coloured accent bar.
- **The page beside it has no title row of its own**: its `PageHeader` holds
  the crumb and the actions.
- **Pages that own their scrolling** (a board, an inbox split, a calendar)
  carry `meta: { panes: true }` in the router, and the shell stops scrolling
  for them: `<DesktopShell :scroll="!route.meta.panes">`. Their root is
  `flex min-h-0 flex-1 flex-col`, so columns and composers reach the bottom.
- **Bare pages** (sign-in, onboarding, landing) carry `meta: { bare: true }`
  and App renders them without the shell: `<RouterView v-if="route.meta.bare" />`.

## Excerpt: a sidebar section with counts

Adapted from the support desk (`TicketsDesktop.vue`):

```vue
<Sidebar width="14rem" class="relative border-r">
  <SidebarHeader title="Fernwood Support" subtitle="Tickets" :menu-items="workspaceMenu" />
  <ScrollArea class="min-h-0 flex-1" viewport-class="px-2 pt-0.5 pb-10">
    <div class="space-y-0.5">
      <SidebarItem label="Search" icon="lucide-search" @click="searchOpen = true">
        <template #suffix>
          <KeyboardShortcut combo="Mod+K" class="mr-1" />
        </template>
      </SidebarItem>
    </div>
    <div class="mt-4 flex h-7 items-center">
      <SidebarLabel>Views</SidebarLabel>
    </div>
    <div class="mt-0.5 space-y-0.5">
      <SidebarItem
        v-for="view in views"
        :key="view.label"
        :label="view.label"
        :icon="view.icon"
        :suffix="String(viewCount(view.label))"
        :active="list.view === view.label"
        @click="openView(view.label)"
      />
    </div>
  </ScrollArea>
</Sidebar>
```

## On a phone

`MobileShell` with a `MobileNav` in its `#nav` slot. Four places plus "You"
(the avatar), which opens a sheet with what the sidebar's foot held. Search can
be a tab that opens the palette. The tab bar shows only on the top-level
screens; a detail page hides it and shows Back instead.

```vue
<MobileNav>
  <MobileNavItem label="Tickets" icon="lucide-ticket" active />
  <MobileNavItem label="Search" icon="lucide-search" @click="searchOpen = true" />
  <MobileNavItem label="Notifications" icon="lucide-bell" @click="notificationsOpen = true" />
  <MobileNavItem label="You" :active="youOpen" @click="youOpen = true">
    <template #default="{ active }">
      <Avatar :label="me.name" size="md" :class="active ? 'ring-2 ring-outline-gray-4' : ''" />
    </template>
  </MobileNavItem>
</MobileNav>
```

## States

First use: a count of 0 shows no suffix. Long text: names truncate.

## Make it yours

The places, their grouping, which counts show. Keep the width, the order and the labels.

## Pitfalls

- A sidebar with fifteen flat items: group them, or move the rare ones into
  the workspace menu.
- Counts on every item including totals nobody acts on: count what needs work.
