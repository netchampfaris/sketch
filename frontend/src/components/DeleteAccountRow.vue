<script setup lang="ts">
/**
 * The last row of Settings → Profile: what Delete account does, and the button that asks first (`DeleteAccountDialog`).
 */
import { ref } from 'vue'
import { Button } from 'frappe-ui'
import DeleteAccountDialog from './DeleteAccountDialog.vue'

const open = ref(false)
</script>

<template>
  <div class="flex items-center justify-between gap-4 border-t border-outline-gray-1 pt-5">
    <div class="min-w-0">
      <p class="text-base-medium text-ink-gray-8">Delete account</p>
      <p class="mt-1 text-p-sm text-ink-gray-5">Your account and token are deleted.</p>
    </div>
    <Button class="shrink-0" label="Delete account" theme="red" variant="subtle" @click="open = true" />
    <DeleteAccountDialog v-model:open="open" />
  </div>
</template>
