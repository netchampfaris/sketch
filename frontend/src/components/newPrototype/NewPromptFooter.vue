<script setup lang="ts">
import { Button } from 'frappe-ui'

defineProps<{ ready: boolean; copied: boolean; hint: string }>()
defineEmits<{ copy: [] }>()
</script>

<template>
  <div class="mt-3 shrink-0">
    <p v-if="hint" aria-live="polite" class="mb-2 text-p-xs text-ink-gray-6 sm:hidden">{{ hint }}</p>
    <div class="flex items-center gap-2">
      <slot />
      <p aria-live="polite" class="ml-auto hidden min-w-0 text-right text-p-xs text-ink-gray-6 sm:block">{{ hint }}</p>
      <Button
        class="ml-auto shrink-0 sm:ml-0"
        :disabled="!ready"
        :icon-left="copied ? 'lucide-check' : 'lucide-copy'"
        :label="copied ? 'Copied' : 'Copy prompt'"
        theme="gray"
        variant="solid"
        @click="$emit('copy')"
      />
    </div>
  </div>
</template>
