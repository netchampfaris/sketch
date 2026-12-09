<script setup lang="ts">
import { Button } from 'frappe-ui'

/**
 * Under a question: Back and Copy on the left, the ways forward on the right. Back's label lines up with the content above it,
 * unless `inset` keeps its hover surface inside that edge instead.
 */
defineProps<{ ready: boolean; copied: boolean; hint: string; next: string; canGo: boolean; skip?: boolean; inset?: boolean }>()
defineEmits<{ back: []; copy: []; skip: []; next: [] }>()
</script>

<template>
  <div class="mt-3 shrink-0">
    <p v-if="hint" aria-live="polite" class="mb-2 text-p-xs text-ink-gray-6 sm:text-right">{{ hint }}</p>
    <div class="flex items-center gap-1 sm:gap-2">
      <Button class="shrink-0" :class="inset ? '' : '-ml-2'" icon-left="lucide-chevron-left" label="Back" theme="gray" variant="ghost" @click="$emit('back')" />
      <Button
        class="shrink-0"
        :disabled="!ready"
        :icon-left="copied ? 'lucide-check' : 'lucide-copy'"
        :label="copied ? 'Copied' : 'Copy prompt'"
        theme="gray"
        variant="ghost"
        @click="$emit('copy')"
      />
      <Button v-if="skip" class="ml-auto shrink-0" label="Skip" theme="gray" variant="ghost" @click="$emit('skip')" />
      <Button
        class="shrink-0"
        :class="skip ? '' : 'ml-auto'"
        :disabled="!canGo"
        :label="next"
        theme="gray"
        variant="solid"
        @click="$emit('next')"
      />
    </div>
  </div>
</template>
