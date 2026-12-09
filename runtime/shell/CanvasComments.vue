<script setup lang="ts">
// The canvas panel's Comments tab: search and the ⋯ menu, then the same list the live page shows. Registered with the canvas
// by the toolbar (Annotate.vue), so the panel draws it without importing comments.
import { Button, TextInput, Tooltip } from 'frappe-ui'
import { query, type Thread } from './comments'
import CommentsList from './CommentsList.vue'
import ResolvedMenu from './ResolvedMenu.vue'

// The canvas panel shows its own hide button by the tabs; the phone's list has only this one.
withDefaults(defineProps<{ hideButton?: boolean }>(), { hideButton: true })
const emit = defineEmits<{ choose: [thread: Thread, el: HTMLElement]; hide: [] }>()
</script>

<template>
	<div class="flex min-h-0 flex-col">
		<div class="flex items-center gap-1">
			<TextInput v-model="query" class="min-w-0 flex-1 [&_input]:focus:ring-outline-gray-3" placeholder="Search" aria-label="Search comments by text or name" autocomplete="off">
				<template #prefix><span class="lucide-search size-4 text-ink-gray-5" aria-hidden="true" /></template>
				<template #suffix>
					<Button v-if="query" class="-mr-[5px]" variant="ghost" size="xs" icon="lucide-x" aria-label="Clear search" @click="query = ''" />
				</template>
			</TextInput>
			<ResolvedMenu />
			<Tooltip v-if="hideButton" text="Hide panel">
				<Button variant="ghost" icon="lucide-panel-right" aria-label="Hide panel" @click="emit('hide')" />
			</Tooltip>
		</div>
		<CommentsList width="16.5rem" max="100%" @choose="(t, el) => emit('choose', t, el)" />
	</div>
</template>
