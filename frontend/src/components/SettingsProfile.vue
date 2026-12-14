<script setup lang="ts">
/**
 * The Profile section of Settings: the person's photo and display name.
 *
 * A photo applies the moment it uploads, with no Save. Only the name waits for
 * Save. Every change reloads `session`, because the top bar Avatar reads it.
 *
 * The username is shown and never editable: it is in every public link.
 */
import { computed, onMounted, ref, watch } from 'vue'
import { Avatar, Button, FileUploadHandler, FormControl, Spinner, toast, useCall } from 'frappe-ui'
import { errorText, method, session } from '../store'
import type { Profile } from '../types'

/** The same limits and words as `sketch/profile.py`. */
const NAME_MAX_LENGTH = 80
const PHOTO_MAX_BYTES = 5 * 1024 * 1024
const PHOTO_TYPES = ['image/jpeg', 'image/png']
const UPLOAD_ERROR = "That file didn't upload. Use a JPG or PNG under 5 MB."

const profile = ref<Profile | null>(null)
const draft = ref('')
const uploading = ref(false)
const uploadError = ref('')
const picker = ref<HTMLInputElement>()

/** Every write answers with the whole profile. The top bar reads `session`, so that reloads too. */
function apply(next: Profile): void {
  profile.value = next
  void session.reload()
}

const load = useCall<Profile>({
  url: method('get_profile'),
  immediate: false,
  onSuccess: (data: Profile) => (profile.value = data),
  onError: (error) => toast.error(errorText(error)),
})

const saveName = useCall<Profile>({
  url: method('update_profile_name'),
  method: 'POST',
  immediate: false,
  onSuccess: (data: Profile) => {
    apply(data)
    toast.success('Profile saved')
  },
  onError: (error) => toast.error(errorText(error)),
})

const resetPhoto = useCall<Profile>({
  url: method('use_github_photo'),
  method: 'POST',
  immediate: false,
  onSuccess: (data: Profile) => {
    uploadError.value = ''
    apply(data)
  },
  onError: (error) => toast.error(errorText(error)),
})

onMounted(() => load.reload())

// The field follows the stored name, so it is prefilled and resets after a save.
watch(
  () => profile.value?.full_name,
  (name) => (draft.value = name ?? ''),
)

const canSave = computed(() => {
  const name = draft.value.trim()
  return Boolean(profile.value) && name !== '' && name !== profile.value?.full_name && name.length <= NAME_MAX_LENGTH
})

const busy = computed(() => !profile.value || uploading.value || resetPhoto.loading)

function save(): void {
  if (canSave.value) void saveName.submit({ full_name: draft.value.trim() })
}

async function onPick(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  // Cleared, so picking the same file again still fires `change`.
  input.value = ''
  if (!file) return
  if (!PHOTO_TYPES.includes(file.type) || file.size > PHOTO_MAX_BYTES) {
    uploadError.value = UPLOAD_ERROR
    return
  }

  uploadError.value = ''
  uploading.value = true
  try {
    const next = await new FileUploadHandler().upload(file, {
      upload_endpoint: `/api/method/sketch.api.upload_profile_photo`,
    })
    apply(next as Profile)
    toast.success('Photo updated')
  } catch (error) {
    // The server's own words when it refused the file, the shared message otherwise.
    const messages = (error as { messages?: string[] })?.messages
    uploadError.value = messages?.[0] || UPLOAD_ERROR
  } finally {
    uploading.value = false
  }
}
</script>

<template>
  <div>
    <div class="flex items-center gap-4">
      <div class="relative shrink-0">
        <Avatar class="size-16" :image="profile?.user_image" :label="profile?.full_name" />
        <div
          v-if="uploading"
          class="absolute inset-0 flex items-center justify-center rounded-full bg-surface-base/70"
        >
          <Spinner class="size-5 text-ink-gray-7" />
        </div>
      </div>
      <div class="min-w-0">
        <div class="flex flex-wrap gap-2">
          <Button
            :disabled="busy"
            icon-left="lucide-upload"
            label="Upload photo"
            theme="gray"
            variant="subtle"
            @click="picker?.click()"
          />
          <Button
            v-if="profile?.photo_source === 'Upload'"
            :disabled="busy"
            :loading="resetPhoto.loading"
            label="Use GitHub photo"
            theme="gray"
            variant="ghost"
            @click="resetPhoto.submit()"
          />
        </div>
        <p class="mt-2 text-p-sm text-ink-gray-5">Your GitHub picture is used until you upload your own.</p>
      </div>
      <input
        ref="picker"
        accept="image/png,image/jpeg"
        class="sr-only"
        tabindex="-1"
        type="file"
        @change="onPick"
      />
    </div>
    <p v-if="uploadError" class="mt-3 text-p-sm text-ink-red-5" role="alert">{{ uploadError }}</p>

    <form class="mt-4 max-w-sm space-y-4" @submit.prevent="save">
      <FormControl
        v-model="draft"
        :disabled="!profile"
        label="Name"
        :maxlength="NAME_MAX_LENGTH"
        type="text"
      />
      <div>
        <FormControl
          disabled
          label="Username"
          :model-value="profile ? `@${profile.username}` : ''"
          type="text"
        />
        <p class="mt-1.5 text-p-sm text-ink-gray-5">Comes from GitHub and can't be changed here.</p>
        <a
          v-if="profile?.username"
          class="mt-1 inline-flex items-center gap-1 text-p-sm text-ink-blue-link hover:underline"
          :href="`/u/${profile.username}`"
          rel="noopener"
          target="_blank"
        >
          View your page<span aria-hidden="true" class="lucide-arrow-up-right size-3.5" />
        </a>
      </div>
      <Button
        :disabled="!canSave"
        label="Save"
        :loading="saveName.loading"
        theme="gray"
        type="submit"
        variant="solid"
      />
    </form>
  </div>
</template>
