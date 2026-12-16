# Settings

## When to use

Anything a person changes once and leaves: profile, notifications, team and
roles, workflow rules, integrations, billing. Settings open over the app, so
the person never loses their place.

## Components

The `SettingsDialog` family from `frappe-ui`, always. Never a settings *page*
built from sections and switches, and never a hand-built two-pane dialog.

- `SettingsDialog` with `v-model:open` and `v-model:tab`, `size="5xl"`.
- `SettingsSidebar` > `SettingsNavGroup label` > `SettingsNavItem value`, each
  with a `#prefix` icon (`lucide-* size-4 text-ink-gray-6`) or an `Avatar
  size="xs"` for the profile.
- `SettingsContent` > one `SettingsPanel value` per nav item.
- In a panel: `SettingsHeader title` (with `#actions` for a panel's one button,
  such as "Invite"), then `SettingsBody`.
- `SettingsRow title description` with the control in its default slot:
  `Switch`, `Select`, `Button`, or a `TextInput class="w-56"`. One setting
  per row. A row keeps its title readable: a control wider than `w-56` (a
  long text field, a textarea, an editor) is not a row; it goes in the section
  as a `FormControl` with its own label above it.
- Lists inside settings (members, stages, integrations) use the `List` family
  or `divide-y` rows with `Avatar`, a `Badge` for the role and a `Dropdown`
  for row actions.

## The decisions

- **Groups**: "Account" (profile, notifications) then the product's own groups
  ("Workspace": members, stages, templates). Five to eight items in all.
- **Panel body**: `<div class="space-y-11 pt-6">`, each `<section>` a
  `divide-y divide-outline-gray-1` stack of `SettingsRow`s, with an optional
  `text-base-semibold text-ink-gray-8` heading above it.
- **Saving**: a switch or select saves on change (a `toast.success` is
  enough). Only text fields wait for a Save button in the header's `#actions`.
- **Opening**: from the sidebar's account `Dropdown` ("Settings") or a
  sidebar item. If the app needs a URL for it, a `/settings/:tab` route opens
  the dialog with `tab` from the param over the last page.
- Destructive things ("Delete workspace") go last in their panel, as a red
  outline `Button` behind `dialog.danger`.

## States

- **First use**: a members panel with only you shows you and an "Invite your
  team" row with the action.
- **Limited permissions**: rows stay, controls are `disabled`, and one line in
  the header's description says who can change them.
- **Long text**: a long title wraps under its own width; the control never
  shrinks it to a sliver.

## Excerpt

From the discussions recipe (`AppSettings.vue`, `NotificationsPanel.vue`):

```vue
<SettingsDialog v-model:open="showSettings" v-model:tab="tab" size="5xl">
  <SettingsSidebar>
    <SettingsNavGroup label="Account">
      <SettingsNavItem value="profile">
        <template #prefix><Avatar size="xs" :label="me.name" class="shrink-0" /></template>
        Profile
      </SettingsNavItem>
      <SettingsNavItem value="notifications">
        <template #prefix><span class="lucide-bell size-4 shrink-0 text-ink-gray-6" /></template>
        Notifications
      </SettingsNavItem>
    </SettingsNavGroup>
  </SettingsSidebar>
  <SettingsContent>
    <SettingsPanel value="notifications">
      <SettingsHeader title="Notifications" />
      <SettingsBody>
        <div class="space-y-11 pt-6">
          <section class="divide-y divide-outline-gray-1">
            <SettingsRow title="Email digests" description="A summary of missed activity">
              <Switch v-model="digest" />
            </SettingsRow>
          </section>
        </div>
      </SettingsBody>
    </SettingsPanel>
  </SettingsContent>
</SettingsDialog>
```

## On a phone

The dialog fills the screen and puts its nav above the content by itself. Do
nothing extra.

## Make it yours

Which groups and settings exist, their wording, the defaults. Keep descriptions
to one short line or none, never a repeat of the title. Keep the dialog, the rows and the spacing.
