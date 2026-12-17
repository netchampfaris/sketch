<script setup>
// The default card body: title, one value and a tag, the owner and when it is due.
// Change the fields to fit your records; the board does not read them.
import { Avatar, Badge, Button, Dropdown } from 'frappe-ui'

defineProps({ item: { type: Object, required: true } })

const actions = [
  { label: 'Edit', icon: 'lucide-pencil' },
  { label: 'Assign to…', icon: 'lucide-user-plus' },
  { label: 'Archive', icon: 'lucide-archive' },
]
</script>

<template>
  <div>
    <div class="flex items-center gap-2">
      <span class="min-w-0 flex-1 truncate text-base-medium text-ink-gray-9">{{ item.title }}</span>
      <Dropdown :options="actions" align="end">
        <Button variant="ghost" icon="lucide-ellipsis" label="Options" class="opacity-0 transition group-hover:opacity-100 [@media(hover:none)]:opacity-100" />
      </Dropdown>
    </div>
    <div v-if="item.value || item.tag" class="mt-2 flex items-center justify-between gap-2">
      <span class="truncate text-base-semibold tabular-nums text-ink-gray-8">{{ item.value }}</span>
      <Badge v-if="item.tag" variant="outline" :label="item.tag" />
    </div>
    <div class="mt-3 flex items-center justify-between gap-2">
      <span v-if="item.owner" class="flex min-w-0 items-center gap-1.5">
        <Avatar :label="item.owner" size="sm" />
        <span class="truncate text-sm text-ink-gray-6">{{ item.owner }}</span>
      </span>
      <span v-if="item.due" class="flex shrink-0 items-center gap-1 text-sm" :class="item.late ? 'text-ink-red-5' : 'text-ink-gray-5'">
        <span class="lucide-calendar size-3.5" aria-hidden="true" />
        {{ item.due }}
      </span>
    </div>
  </div>
</template>
