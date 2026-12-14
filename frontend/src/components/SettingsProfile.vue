<script setup lang="ts">
/**
 * Settings > Profile: the person's photo and display name, which every Sketch surface shows.
 *
 * It reads `session`, the same answer the top bar's Avatar reads, and every change reloads it, so the two never
 * disagree. A photo applies the moment it uploads. The name waits for Save, which appears only once it has changed.
 *
 * The GitHub picture is the default. An uploaded photo replaces it until Remove, which goes back to GitHub. The
 * username is shown, never edited: it is in every public link.
 *
 * Delete account is the last row, below a divider (`DeleteAccountRow`).
 */
import { computed, ref, watch } from 'vue'
import { Avatar, Button, FileUploadHandler, Spinner, TextInput, Tooltip, call, toast } from 'frappe-ui'
import DeleteAccountRow from './DeleteAccountRow.vue'
import { errorText, session } from '../store'
import { enter } from '../enter'

/** The same limits and words as `sketch/profile.py`. */
const NAME_MAX_LENGTH = 80
const PHOTO_MAX_BYTES = 5 * 1024 * 1024
const PHOTO_TYPES = ['image/jpeg', 'image/png']
const UPLOAD_ERROR = "That file didn't upload. Use a JPG or PNG under 5 MB."

const me = computed(() => session.data)
const fullName = computed(() => me.value?.full_name ?? '')
const username = computed(() => me.value?.username ?? '')
const uploaded = computed(() => me.value?.photo_source === 'Upload')

const draft = ref('')
// The field follows the stored name, so it is prefilled and resets after a save.
watch(fullName, (name) => (draft.value = name), { immediate: true })

const savingName = ref(false)
const changingPhoto = ref(false)
const photoError = ref('')

/** Loading: nothing to show yet. The Avatar spins and the buttons wait. */
const busy = computed(() => !me.value || changingPhoto.value)

const canSave = computed(() => {
  const name = draft.value.trim()
  return Boolean(me.value) && name !== '' && name !== fullName.value && name.length <= NAME_MAX_LENGTH
})

async function save(): Promise<void> {
  if (!canSave.value || savingName.value) return
  savingName.value = true
  try {
    await call('sketch.api.update_profile_name', { full_name: draft.value.trim() })
    await session.reload()
    toast.success('Profile saved')
  } catch (error) {
    toast.error(errorText(error))
  } finally {
    savingName.value = false
  }
}

/** One file picker, made when it is asked for, so the template holds no hidden input. */
function openPicker(): void {
  const input = document.createElement('input')
  input.type = 'file'
  input.accept = PHOTO_TYPES.join(',')
  input.onchange = () => {
    const file = input.files?.[0]
    if (file) void upload(file)
  }
  input.click()
}

async function upload(file: File): Promise<void> {
  // Checked here first, so a wrong file says so at once. The server checks again and re-encodes what it keeps.
  if (!PHOTO_TYPES.includes(file.type) || file.size > PHOTO_MAX_BYTES) {
    photoError.value = UPLOAD_ERROR
    return
  }
  photoError.value = ''
  changingPhoto.value = true
  try {
    await new FileUploadHandler().upload(file, {
      upload_endpoint: '/api/method/sketch.api.upload_profile_photo',
    })
    await session.reload()
    toast.success('Photo updated')
  } catch (error) {
    // The server's own words when it refused the file, the shared message otherwise.
    const messages = (error as { messages?: string[] })?.messages
    photoError.value = messages?.[0] || UPLOAD_ERROR
  } finally {
    changingPhoto.value = false
  }
}

/** Back to the GitHub picture. The uploaded file is deleted on the server. */
async function removePhoto(): Promise<void> {
  photoError.value = ''
  changingPhoto.value = true
  try {
    await call('sketch.api.remove_profile_photo')
    await session.reload()
  } catch (error) {
    photoError.value = errorText(error)
  } finally {
    changingPhoto.value = false
  }
}
</script>

<template>
  <div class="pt-3">
    <section class="space-y-6">
      <div class="flex flex-wrap items-center gap-x-4 gap-y-3">
        <div class="relative shrink-0">
          <Avatar :image="me?.user_image" :label="fullName" size="3xl" />
          <div
            v-if="busy"
            class="absolute inset-0 flex items-center justify-center rounded-full bg-surface-base/70"
          >
            <Spinner class="size-5 text-ink-gray-7" />
          </div>
        </div>

        <div class="min-w-0 flex-1 basis-20">
          <div class="truncate text-base-medium text-ink-gray-8" :title="fullName">{{ fullName }}</div>
          <p v-if="username" class="flex items-center gap-1 text-p-sm text-ink-gray-5">
            <span class="truncate">@{{ username }}</span>
            <Tooltip text="View your page">
              <a
                aria-label="View your page"
                class="flex shrink-0 text-ink-gray-5 transition-colors hover:text-ink-gray-8"
                :href="`/u/${username}`"
                rel="noopener"
                target="_blank"
              >
                <span aria-hidden="true" class="lucide-arrow-up-right size-3.5" />
              </a>
            </Tooltip>
          </p>
          <p v-if="photoError" class="mt-2 text-p-sm text-ink-red-5" role="alert">{{ photoError }}</p>
        </div>

        <div class="flex shrink-0 flex-wrap gap-2">
          <Button
            v-if="uploaded"
            :disabled="busy"
            icon-left="lucide-trash-2"
            label="Remove"
            theme="gray"
            variant="subtle"
            @click="removePhoto"
          />
          <Button
            v-else
            :disabled="busy"
            icon-left="lucide-upload"
            label="Upload photo"
            theme="gray"
            variant="subtle"
            @click="openPicker"
          />
        </div>
      </div>

      <div class="space-y-3">
        <TextInput
          v-model="draft"
          class="w-full"
          description="Shown on your prototypes and comments."
          :disabled="!me"
          label="Name"
          :maxlength="NAME_MAX_LENGTH"
          @keydown.enter="enter($event, save)"
        />
        <Button
          v-if="canSave"
          label="Save"
          :loading="savingName"
          theme="gray"
          variant="solid"
          @click="save"
        />
      </div>
    </section>

    <DeleteAccountRow class="mt-10" />
  </div>
</template>
