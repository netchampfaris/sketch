<script setup lang="ts">
import { computed, ref } from 'vue'
import { RouterView, useRoute } from 'vue-router'
import { useMediaQuery } from '@vueuse/core'
import {
  DesktopShell,
  MobileNav,
  MobileNavItem,
  MobileShell,
  Sidebar,
  SidebarHeader,
  SidebarItem,
  ScrollArea,
  Avatar,
  KeyboardShortcut,
  KeyboardShortcutsDialog,
} from 'frappe-ui'
import SearchPalette from './components/SearchPalette.vue'
import { openSearch } from './lib/search'
import AreaNav from './components/AreaNav.vue'
import StorageMeter from './components/StorageMeter.vue'
import SidebarEdgeToggle from './shell/SidebarEdgeToggle.vue'
import SidebarFooter from './shell/SidebarFooter.vue'
import UploadTracker from './components/UploadTracker.vue'
import UploadCollisionDialog from './components/UploadCollisionDialog.vue'
import { ME } from './data'
import { byId, shortcutsOpen } from './state'
import { providePhone } from './shell/phone'
const route = useRoute()
const wide = useMediaQuery('(min-width: 768px)')
// The sidebar's edge line collapses it; the storage meter has no icon form, so
// it goes while collapsed.
const collapsed = ref(null)
// The sidebar's foot: notifications, settings and the account.
const user = {
  name: ME.full_name,
  email: `${ME.full_name.split(' ')[0].toLowerCase()}@files.example.com`,
}
const notifications = [
  {
    actor: 'Priya Nair',
    verb: 'shared',
    target: 'Q4 budget.xlsx',
    time: '5m ago',
    icon: 'lucide-share-2',
    unread: true,
  },
  {
    actor: 'Sam Rivera',
    verb: 'mentioned you in a comment on',
    target: 'Brand guidelines',
    time: '40m ago',
    icon: 'lucide-message-square',
    unread: true,
  },
  {
    actor: 'Ana Costa',
    verb: 'edited',
    target: 'Onboarding handbook',
    time: '2h ago',
    icon: 'lucide-pencil',
  },
  {
    actor: 'Joel Sutter',
    verb: 'requested access to',
    target: 'Harbor floor plan',
    time: 'Yesterday',
    icon: 'lucide-key-round',
  },
  {
    actor: 'Keiko Tanaka',
    verb: 'uploaded 12 files to',
    target: 'Site photos',
    time: 'Yesterday',
    icon: 'lucide-upload',
  },
]
const filesSettings = {
  group: 'Workspace',
  label: 'Files',
  icon: 'lucide-folder',
  title: 'Files',
  rows: [
    {
      title: 'Default view',
      description: 'How folders open.',
      value: 'List',
      options: [
        { label: 'List', value: 'List' },
        { label: 'Grid', value: 'Grid' },
      ],
    },
    {
      title: 'Empty trash after',
      description: 'Trashed files are deleted for good after this long.',
      value: '30',
      options: [
        { label: '30 days', value: '30' },
        { label: '60 days', value: '60' },
        { label: '90 days', value: '90' },
      ],
    },
    {
      title: 'Show file extensions',
      description: 'Keep .pdf, .xlsx and the rest in file names.',
      value: true,
    },
  ],
}
const showShortcuts = () => (shortcutsOpen.value = true)
// A document or file preview owns the whole screen, as in Suite.
providePhone(() => !wide.value)
const youOpen = ref(false)
const notificationsOpen = ref(false)
// Which location the page belongs to, for the tab bar. A folder takes its place from where it
// lives, as the sidebar does.
const area = computed(() => {
  const name = String(route.name)
  if (['personal', 'shared', 'recent', 'starred', 'trash'].includes(name))
    return name
  if (name !== 'folder') return null
  const folder = byId(String(route.params.id))
  if (!folder) return 'personal'
  if (folder.state === 'Trashed') return 'trash'
  return folder.space === 'shared' ? 'shared' : 'personal'
})
const filesArea = computed(() =>
  ['personal', 'shared', 'recent', 'starred', 'trash', 'folder'].includes(
    String(route.name),
  ),
)
</script>

<template>
  <div class="h-screen w-full bg-surface-base text-ink-gray-9">
    <DesktopShell v-if="wide" :scroll="false">
      <template v-if="filesArea" #sidebar>
        <Sidebar
          v-model:collapsed="collapsed"
          width="14rem"
          class="relative border-r"
        >
          <SidebarHeader title="Files" subtitle="files.example.com" />

          <ScrollArea class="min-h-0 flex-1" viewport-class="px-2 pt-0.5 pb-10">
            <div class="space-y-0.5">
              <SidebarItem
                label="Search"
                icon="lucide-search"
                @click="openSearch()"
              >
                <template #suffix>
                  <KeyboardShortcut combo="Mod+K" class="mr-1" />
                </template>
              </SidebarItem>
            </div>
            <div class="mt-4"><AreaNav /></div>
          </ScrollArea>

          <div v-if="!collapsed" class="mt-auto px-2 pb-2">
            <StorageMeter />
          </div>

          <SidebarFooter
            :user="user"
            :notifications="notifications"
            :app="filesSettings"
            :shortcuts="false"
            @shortcuts="showShortcuts"
          />

          <SidebarEdgeToggle />
        </Sidebar>
      </template>
      <RouterView />
    </DesktopShell>

    <!-- Phone: the places you browse are the tab bar. Trash, the storage meter,
         notifications and settings sit behind You. -->
    <MobileShell v-else>
      <RouterView />
      <SidebarFooter
        v-model:you-open="youOpen"
        v-model:notifications-open="notificationsOpen"
        phone
        :user="user"
        :notifications="notifications"
        :app="filesSettings"
        :shortcuts="false"
        :more="[{ label: 'Trash', icon: 'lucide-trash-2', route: '/trash' }]"
      >
        <template #you>
          <div class="px-3 pb-3"><StorageMeter /></div>
        </template>
      </SidebarFooter>
      <template v-if="filesArea" #nav>
        <MobileNav>
          <MobileNavItem
            label="My files"
            icon="lucide-folder"
            route="/"
            :active="area === 'personal'"
          />
          <MobileNavItem
            label="Shared"
            icon="lucide-users"
            route="/shared-with-me"
            :active="area === 'shared'"
          />
          <MobileNavItem
            label="Recent"
            icon="lucide-clock-3"
            route="/recent"
            :active="area === 'recent'"
          />
          <MobileNavItem
            label="Starred"
            icon="lucide-star"
            route="/starred"
            :active="area === 'starred'"
          />
          <MobileNavItem
            label="You"
            :active="youOpen || area === 'trash'"
            @click="youOpen = true"
          >
            <template #default="{ active }">
              <Avatar
                :label="ME.full_name"
                size="md"
                :class="active ? 'ring-2 ring-outline-gray-4' : ''"
              />
            </template>
          </MobileNavItem>
        </MobileNav>
      </template>
    </MobileShell>

    <SearchPalette />
    <UploadTracker />
    <UploadCollisionDialog />
    <KeyboardShortcutsDialog v-model:open="shortcutsOpen" />
  </div>
</template>

<style>
/* No tooltips on a phone. A tap focuses its target and the tooltip opens and stays, saying what
   the label already says (a truncated file name, an icon button's name). One rule covers every
   Tooltip and every Button `tooltip` prop in the phone views: while a MobileShell is on the page,
   a tooltip's bubble does not render. Desktop pages have no MobileShell, so they keep theirs. */
:root:has([data-slot='mobile-shell'])
  [data-slot='content']:has([data-slot='bubble']) {
  display: none !important;
}

/* The checkbox column of a phone list slides in when selecting starts, and back out when it ends.
   frappe-ui's List reveals the column as an animated start padding on every row, with a quick
   scale on the checkbox. Here the same reveal is quieter: the column grows over 160ms, the checkbox
   eases in from 8px to the left with a fade, no scale. Leaving takes 120ms. A list opts in with
   the `phone-select` class and sets `data-selecting` while rows are being selected: a transition
   runs on the style of the state it is going to, so that attribute picks the duration. */
.phone-select [data-slot='list-row'],
.phone-select [data-slot='list-group-header'],
.phone-select [data-slot='list-header'] {
  transition:
    padding 120ms ease-out,
    background-color 150ms;
}
.phone-select[data-selecting] [data-slot='list-row'],
.phone-select[data-selecting] [data-slot='list-group-header'],
.phone-select[data-selecting] [data-slot='list-header'] {
  transition:
    padding 160ms ease-out,
    background-color 150ms;
}

.phone-select [data-slot='list-row-checkbox'],
.phone-select [data-slot='list-header-checkbox'] {
  transition:
    transform 120ms ease-out,
    opacity 120ms ease-out;
}
.phone-select[data-selecting] [data-slot='list-row-checkbox'],
.phone-select[data-selecting] [data-slot='list-header-checkbox'] {
  transition:
    transform 160ms ease-out,
    opacity 160ms ease-out;
}
/* The start and end states of the Transition: slid left and faded, never scaled. */
.phone-select [data-slot='list-row-checkbox'].scale-0,
.phone-select [data-slot='list-header-checkbox'].scale-0 {
  scale: none;
  transform: translateX(-8px);
  opacity: 0;
}

@media (prefers-reduced-motion: reduce) {
  .phone-select [data-slot='list-row'],
  .phone-select [data-slot='list-group-header'],
  .phone-select [data-slot='list-header'],
  .phone-select [data-slot='list-row-checkbox'],
  .phone-select [data-slot='list-header-checkbox'] {
    transition: none !important;
  }
}

/* Every row on a phone is rounded and filled the way a desktop's hover surface is, not only the
   interactive ones: a row is a plain div until selecting starts, so a press (or a selection) on it
   was painting a square fill. A selected row takes gray-2 like Mail's, and its dividers step
   aside so the fill reads as one rounded surface. */
@media (max-width: 639px) {
  .phone-select [data-slot='list-row'] {
    border-radius: 10px;
  }
  .phone-select [data-slot='list-row'][data-selected] {
    background-color: var(--surface-gray-2);
  }
  .phone-select
    [data-slot='list-row'][data-selected]
    [data-slot='list-divider'],
  .phone-select
    [data-slot='list-row'][data-selected]
    + [data-slot='list-row']
    [data-slot='list-divider'],
  .phone-select [data-slot='list-row'][data-pressed] [data-slot='list-divider'],
  .phone-select
    [data-slot='list-row'][data-pressed]
    + [data-slot='list-row']
    [data-slot='list-divider'] {
    opacity: 0;
  }
}

/* Pressing a row. While a touch is down on it the row takes the desktop's hover fill and sinks to
   98%: 100ms in, 150ms back out. A selected row keeps its own fill and still sinks. The press
   starts at once and lasts until the hold turns into selecting, the finger lifts, or a scroll
   starts. Reduced motion keeps the fill and drops the scale. */
.phone-select [data-slot='list-row'] {
  transition:
    padding 120ms ease-out,
    background-color 150ms,
    transform 150ms ease-out;
}
.phone-select[data-selecting] [data-slot='list-row'] {
  transition:
    padding 160ms ease-out,
    background-color 150ms,
    transform 150ms ease-out;
}
.phone-select [data-slot='list-row'][data-pressed] {
  transform: scale(0.98);
  transition:
    padding 160ms ease-out,
    background-color 100ms,
    transform 100ms ease-out;
}
.phone-select [data-slot='list-row'][data-pressed]:not([data-selected]) {
  background-color: var(--surface-gray-1);
}
@media (prefers-reduced-motion: reduce) {
  .phone-select [data-slot='list-row'][data-pressed] {
    transform: none;
  }
}

/* The same press on a Files grid card: it sinks to 98% and takes the hover border. */
.phone-select-grid button[data-node] {
  transition:
    background-color 150ms,
    border-color 150ms,
    transform 150ms ease-out;
}
.phone-select-grid button[data-node][data-pressed] {
  transform: scale(0.98);
  border-color: var(--outline-gray-3);
  transition:
    background-color 100ms,
    border-color 100ms,
    transform 100ms ease-out;
}
@media (prefers-reduced-motion: reduce) {
  .phone-select-grid button[data-node][data-pressed] {
    transform: none;
  }
}
</style>
