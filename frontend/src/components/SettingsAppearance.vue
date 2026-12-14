<script setup lang="ts">
/**
 * Settings > Appearance. The same `useColorScheme` as the Theme rows in the avatar menu, so the two always agree, and
 * the Viewer themes each Prototype from the same `localStorage["theme"]`.
 */
import { computed } from 'vue'
import { SettingsRow, TabButtons, useColorScheme, type ColorScheme } from 'frappe-ui'

const { colorScheme, setColorScheme } = useColorScheme()

const schemes: { label: string; value: ColorScheme }[] = [
  { label: 'Light', value: 'light' },
  { label: 'Dark', value: 'dark' },
  { label: 'System', value: 'system' },
]

const scheme = computed<ColorScheme>({
  get: () => colorScheme.value,
  set: (value) => setColorScheme(value),
})
</script>

<template>
  <SettingsRow description="System follows your device." title="Theme">
    <TabButtons v-model="scheme" :options="schemes" />
  </SettingsRow>
</template>
