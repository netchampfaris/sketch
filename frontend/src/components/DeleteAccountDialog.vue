<script setup lang="ts">
/**
 * The confirm step before a person deletes their own account.
 *
 * It reads the counts on every open (`delete_account_preview`), so the words say what goes. Delete stays off until
 * the counts are in and the username is typed. A refusal shows here and the person stays signed in; a success ends
 * the session, so the browser leaves for the feed with a toast that waits for the next page (`flash.ts`).
 */
import { computed, ref, watch } from 'vue'
import { Button, Dialog, ErrorMessage, FormControl, LoadingText, useCall } from 'frappe-ui'
import { confirms, deleteAccountLines } from '../deleteAccount'
import { flashAfterReload } from '../flash'
import { errorText, method, session } from '../store'
import type { DeleteAccountPreview } from '../types'

const open = defineModel<boolean>('open', { required: true })

const preview = useCall<DeleteAccountPreview>({
  url: method('delete_account_preview'),
  immediate: false,
})

const remove = useCall<{ deleted: boolean }, { confirm: string }>({
  url: method('delete_account'),
  method: 'POST',
  immediate: false,
})

const counts = ref<DeleteAccountPreview | null>(null)
const typed = ref('')
const failure = ref('')
const leaving = ref(false)

const lines = computed(() => (counts.value ? deleteAccountLines(counts.value) : []))
// The preview's answer, or the session's while it loads or when it was refused, so the placeholder is their handle.
const username = computed(() => counts.value?.username || session.data?.username || '')
const ready = computed(() => Boolean(counts.value) && confirms(typed.value, username.value))
const busy = computed(() => remove.loading || leaving.value)

watch(open, (value) => {
  if (value) loadPreview()
})

async function loadPreview(): Promise<void> {
  counts.value = null
  typed.value = ''
  failure.value = ''

  try {
    counts.value = await preview.submit()
  } catch (error) {
    failure.value = errorText(error)
  }
}

async function confirm(): Promise<void> {
  if (!ready.value || busy.value) return
  failure.value = ''

  try {
    await remove.submit({ confirm: typed.value })
  } catch (error) {
    failure.value = errorText(error)
    return
  }
  leaving.value = true
  flashAfterReload('Your account is deleted.')
  window.location.assign('/feed')
}
</script>

<template>
  <Dialog v-model:open="open" size="md" title="Delete your account?" :dismissible="!busy">
    <template #default>
      <div class="min-h-12 space-y-2">
        <LoadingText v-if="preview.loading" />
        <p v-for="line in lines" v-else :key="line" class="text-p-base text-ink-gray-7">{{ line }}</p>
      </div>

      <form class="mt-4" @submit.prevent="confirm">
        <FormControl
          v-model="typed"
          autocapitalize="off"
          autocomplete="off"
          :disabled="busy"
          label="Type your username to confirm"
          :placeholder="username ? `@${username}` : '@username'"
          spellcheck="false"
          type="text"
        />
      </form>

      <ErrorMessage v-if="failure" class="mt-3" :message="failure" />
    </template>

    <template #actions="{ close }">
      <div class="flex justify-end gap-2">
        <Button :disabled="busy" label="Cancel" variant="subtle" @click="close" />
        <Button
          :disabled="!ready"
          :loading="busy"
          label="Delete account"
          theme="red"
          variant="solid"
          @click="confirm"
        />
      </div>
    </template>
  </Dialog>
</template>
