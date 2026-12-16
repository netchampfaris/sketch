# Whole files

A complete small prototype, file by file: the router, an app shell, a list
page with a create form in a Dialog, and a record page. Copy the shape, then
change the data and the page.

## Contents

- `src/router.ts`
- `src/App.vue`
- `src/pages/Issues.vue`: a list page with a form in a Dialog
- `src/pages/IssueDetail.vue`

## `src/router.ts`

```ts
import Issues from './pages/Issues.vue'
import IssueDetail from './pages/IssueDetail.vue'

export default [
  { path: '/', component: Issues },
  { path: '/issues/:id', component: IssueDetail, props: true },
]
```

## `src/App.vue`

```vue
<script setup lang="ts">
import { RouterView, useRoute } from 'vue-router'
import { DesktopShell, Sidebar, SidebarHeader, SidebarItem, ScrollArea } from 'frappe-ui'

// meta.bare: no shell (sign-in, landing). meta.panes: the page scrolls its own panes (board, inbox).
const route = useRoute()
</script>

<template>
  <RouterView v-if="route.meta.bare" />
  <div v-else class="h-screen w-full bg-surface-base text-ink-gray-9">
    <DesktopShell :scroll="!route.meta.panes">
      <template #sidebar>
        <Sidebar width="14rem" class="border-r">
          <SidebarHeader title="Tracker" subtitle="Acme" />
          <ScrollArea class="min-h-0 flex-1" viewport-class="px-2 pt-0.5 pb-10">
            <div class="space-y-0.5">
              <SidebarItem label="Issues" icon="lucide-circle-dot" route="/" />
            </div>
          </ScrollArea>
        </Sidebar>
      </template>
      <RouterView />
    </DesktopShell>
  </div>
</template>
```

## `src/pages/Issues.vue`: a list page with a form in a Dialog

```vue
<script setup lang="ts">
import { computed, ref } from 'vue'
import { Breadcrumbs, Button, Dialog, FormControl, PageHeader, toast } from 'frappe-ui'
import { useDemoState } from 'sketch:variants'
import {
  List,
  ListHeader,
  ListHeaderCell,
  ListHeaderCellSort,
  ListRows,
  ListRow,
  ListCell,
} from 'frappe-ui/list'
import dayjs from 'dayjs'

type Issue = { name: string; title: string; status: string; modified: string }

const items = ref<Issue[]>([
  { name: '1', title: 'Sidebar collapses on reload', status: 'open', modified: '2026-08-24' },
  { name: '2', title: 'Empty state is missing', status: 'done', modified: '2026-08-21' },
])

// No server. Loading and Empty are states of the page, held until switched.
const view = useDemoState('State', ['Default', 'Loading', 'Empty'])
const loading = computed(() => view.value === 'Loading')
const rows = computed(() => (view.value === 'Empty' ? [] : items.value))

// Sort state is app code. The header cell only draws the direction you pass.
const direction = ref<'asc' | 'desc'>('desc')
function toggleSort() {
  direction.value = direction.value === 'asc' ? 'desc' : 'asc'
  const factor = direction.value === 'desc' ? -1 : 1
  items.value = [...items.value].sort((a, b) => factor * a.modified.localeCompare(b.modified))
}

// State is a dot and a word (status-and-colour.md): one lookup.
const statusDot = (s: string) =>
  ({ open: 'bg-surface-blue-7', done: 'bg-surface-green-7', error: 'bg-surface-red-7' })[s] ?? 'bg-surface-gray-4'

const showNew = ref(false)
const form = ref({ title: '', status: 'open' })

function create() {
  items.value.unshift({
    name: String(items.value.length + 1),
    ...form.value,
    modified: dayjs().format('YYYY-MM-DD'),
  })
  showNew.value = false
  form.value = { title: '', status: 'open' }
  toast.success('Issue created')
}
</script>

<template>
  <PageHeader>
    <Breadcrumbs :items="[{ label: 'Issues' }]" />
    <Button
      variant="solid"
      theme="gray"
      icon-left="lucide-plus"
      label="New issue"
      class="ml-auto"
      @click="showNew = true"
    />
  </PageHeader>

  <div class="px-3 pt-5 pb-10 sm:px-5">
    <List :columns="['minmax(0,1fr)', '8rem', '8rem']" :row-height="44">
      <ListHeader>
        <ListHeaderCell>Title</ListHeaderCell>
        <ListHeaderCell>Status</ListHeaderCell>
        <ListHeaderCellSort :direction="direction" class="justify-end" @click="toggleSort">
          Updated
        </ListHeaderCellSort>
      </ListHeader>
      <ListRows :items="rows" v-slot="{ item }">
        <ListRow :route="`/issues/${item.name}`">
          <ListCell>
            <span class="truncate text-base text-ink-gray-8">{{ item.title }}</span>
          </ListCell>
          <ListCell>
            <span class="flex items-center gap-2 text-base capitalize text-ink-gray-7">
              <span class="size-2 shrink-0 rounded-full" :class="statusDot(item.status)" aria-hidden="true" />
              {{ item.status }}
            </span>
          </ListCell>
          <ListCell class="justify-end">
            <span class="text-sm tabular-nums text-ink-gray-5">{{ dayjs(item.modified).format('MMM D') }}</span>
          </ListCell>
        </ListRow>
      </ListRows>
    </List>

    <div v-if="!loading && !rows.length" class="flex flex-col items-center gap-3 py-16 text-center">
      <div class="rounded-full bg-surface-gray-2 p-3 text-ink-gray-5">
        <span class="lucide-inbox size-6" aria-hidden="true" />
      </div>
      <p class="text-base-medium text-ink-gray-8">No issues yet</p>
      <Button variant="solid" theme="gray" icon-left="lucide-plus" label="New issue" class="mt-2" @click="showNew = true" />
    </div>
  </div>

  <Dialog v-model:open="showNew" title="New issue" :actions="[{ label: 'Create', variant: 'solid', onClick: create }]">
    <div class="space-y-4">
      <FormControl v-model="form.title" label="Title" required />
      <FormControl
        v-model="form.status"
        type="select"
        label="Status"
        :options="[
          { label: 'Open', value: 'open' },
          { label: 'Done', value: 'done' },
        ]"
      />
    </div>
  </Dialog>
</template>
```

## `src/pages/IssueDetail.vue`

`props: true` in the route hands the URL parameter in as a prop.

```vue
<script setup lang="ts">
import { Breadcrumbs, PageHeader } from 'frappe-ui'

defineProps<{ id: string }>()
</script>

<template>
  <PageHeader>
    <Breadcrumbs :items="[{ label: 'Issues', route: { path: '/' } }, { label: `#${id}` }]" />
  </PageHeader>

  <div class="mx-auto max-w-[940px] px-3 pt-5 pb-10 sm:px-5">
    <div class="flex items-center gap-3">
      <h1 class="text-2xl text-ink-gray-9">Sidebar collapses on reload</h1>
      <span class="flex items-center gap-2 text-base text-ink-gray-7">
        <span class="size-2 rounded-full bg-surface-blue-7" aria-hidden="true" />Open
      </span>
    </div>
    <p class="mt-3 text-p-base text-ink-gray-7">
      Collapsing the sidebar and reloading brings it back expanded.
    </p>
  </div>
</template>
```

