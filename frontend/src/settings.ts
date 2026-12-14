/**
 * Settings is a dialog over whatever screen is open (`AppSettings.vue`), not a page.
 *
 * The gear in the top bar opens it, on Agents: the token is what a person comes back for. A link to
 * `/settings?tab=<panel>` opens it too, over the gallery, so the address the MCP server and About send people to still
 * works (`router.ts`, the `/settings` route).
 */
import { ref } from 'vue'

export type SettingsTab = 'profile' | 'appearance' | 'agents'

/** The sidebar's groups, in order. A panel's `group` must be one of these. */
export const SETTINGS_GROUPS = ['Account', 'Sketch'] as const

export interface SettingsPanelInfo {
  value: SettingsTab
  title: string
  /** A lucide class for the sidebar, or '' for Profile, which shows the person's own Avatar there. */
  icon: string
  group: (typeof SETTINGS_GROUPS)[number]
}

export const SETTINGS_PANELS: SettingsPanelInfo[] = [
  { value: 'profile', title: 'Profile', icon: '', group: 'Account' },
  { value: 'appearance', title: 'Appearance', icon: 'lucide-sun-moon', group: 'Account' },
  { value: 'agents', title: 'Agents', icon: 'lucide-plug', group: 'Sketch' },
]

export const DEFAULT_SETTINGS_TAB: SettingsTab = 'agents'

export const settingsOpen = ref(false)
export const settingsTab = ref<SettingsTab>(DEFAULT_SETTINGS_TAB)

export function isSettingsTab(value: unknown): value is SettingsTab {
  return SETTINGS_PANELS.some((panel) => panel.value === value)
}

export function openSettings(tab: SettingsTab = DEFAULT_SETTINGS_TAB): void {
  settingsTab.value = tab
  settingsOpen.value = true
}
