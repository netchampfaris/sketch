<script setup lang="ts">
/**
 * The one bar above every screen (spec 11).
 *
 * Sketch has two screens and one action, so a 14rem sidebar was furniture.
 * The mark goes left, the gallery switcher goes in the centre, and Settings
 * and the account menu go right. Settings is an icon button with a tooltip rather than a
 * menu row, because it is the one place a user has to find again: it holds the
 * agent token. It opens the Settings dialog (`AppSettings.vue`) over the screen.
 *
 * The bar is a fixed h-12. Nothing in it depends on the session: the Avatar
 * keeps its size with no label and no image, and the name only appears in
 * Settings. So the bar reads the same signed out, loading
 * and loaded, and it does not move on hover, on focus or on open.
 *
 * The theme rows are here because `useColorScheme` writes
 * `localStorage["theme"]` and `data-theme` on <html>. The Viewer reads that
 * same key inside its iframe, so these three rows theme the Sketch UI and
 * every Prototype (spec 12). They replace the old ThemeControl.vue.
 */
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import {
  Avatar,
  Button,
  Dropdown,
  TabButtons,
  Tooltip,
  useColorScheme,
  type ColorScheme,
  type DropdownOptions,
  type TabButton,
} from 'frappe-ui'
import { vPointerFocus } from '../pointerFocus'
import { openSettings } from '../settings'
import { goToLogin, logout, session, sessionSettled, signedIn } from '../store'
import GithubMark from './GithubMark.vue'
import SketchLogo from './SketchLogo.vue'

const REPO_URL = 'https://github.com/netchampfaris/sketch'

/** A new issue with the questions a maintainer needs already in the box. */
const REPORT_URL =
  REPO_URL +
  '/issues/new?body=' +
  encodeURIComponent(
    [
      '**Which agent?** (Claude Code, Codex, Cursor…)',
      '**What happened?**',
      '**What did it print?**',
      "Please don't paste your Sketch token.",
    ].join('\n\n'),
  )

/** External links open in a new tab, and take nothing of Sketch's with them. */
const openExternal = (url: string) =>
  window.open(url, '_blank', 'noopener,noreferrer')

const { colorScheme, setColorScheme } = useColorScheme()
const route = useRoute()

const fullName = computed(() => session.data?.full_name ?? '')

/**
 * Which side of the bar to draw, before the session read has answered.
 *
 * The route is the guess, and on every route but the public ones it is a
 * certainty: `sketch/www/sketch.py` refuses a Guest the bundle there, so
 * anybody reading / or /settings is signed in. On /feed a Guest is the
 * common reader, so the bar opens signed out and swaps once if a session
 * lands. It never swaps twice, and it never changes height either way.
 */
const account = computed(() =>
  sessionSettled.value ? signedIn.value : !route.meta.public,
)

/** Where the mark leads. A Guest has no gallery, so it leads to the feed. */
const home = computed(() => (account.value ? '/' : '/feed'))

/**
 * The two galleries, as a segmented switcher in the bar (signed in only).
 *
 * They were one route each and no way between them: the gallery was the root
 * and the feed was a row inside the account menu, so a user had to open a menu
 * to read what anybody else had built, and nothing on the gallery said the
 * feed was there.
 *
 * `route`, not `onClick`. Each option renders a real `<RouterLink>`
 * (`TabButtons.vue`, `tabElement`), so the pair works with the Back button,
 * with a middle click and with a hover preview, and neither costs a page load.
 */
const galleries: TabButton[] = [
  { value: '/', label: 'My prototypes', route: '/' },
  { value: '/feed', label: 'Public prototypes', route: '/feed' },
]

/**
 * The route is the model, and the model is read-only.
 *
 * The links do the navigating, so the setter has nothing to do: writing here
 * would move the pill before the route it points at had resolved. /settings
 * is the gallery under the Settings dialog, so it lights My prototypes. On
 * a route outside the two the value matches no option, and TabButtons then
 * draws no pill, which is the truth. It has to be a
 * string and not `undefined`, or the component falls back to holding its own
 * selection and the pill stops following the route.
 */
const gallery = computed<string>({
  get: () => {
    const path = route.path === '/settings' ? '/' : route.path
    return galleries.some((one) => one.value === path) ? path : ''
  },
  set: () => {},
})

const schemes: { label: string; value: ColorScheme; icon: string }[] = [
  { label: 'Light', value: 'light', icon: 'lucide-sun' },
  { label: 'Dark', value: 'dark', icon: 'lucide-moon' },
  { label: 'System', value: 'system', icon: 'lucide-monitor' },
]

/**
 * Profile and Theme lead the menu. Profile opens the Settings dialog on its Profile tab, the same `openSettings()` the
 * gear uses.
 *
 * The group has no header (`hideLabel`), like the two below it, so the menu opens straight on Profile.
 *
 * The group key is `options`. `{ group, items }` is a type error and renders
 * nothing (frappe-ui Menu/types.ts, `items?: never`).
 */
const menu = computed<DropdownOptions>(() => [
  {
    key: 'account',
    group: '',
    hideLabel: true,
    options: [
      { label: 'Profile', icon: 'lucide-user', onClick: () => openSettings('profile') },
      {
        label: 'Theme',
        icon: 'lucide-sun-moon',
        submenu: schemes.map((scheme) => ({
          label: scheme.label,
          icon: scheme.icon,
          selected: colorScheme.value === scheme.value,
          onClick: () => setColorScheme(scheme.value),
        })),
      },
    ],
  },
  {
    key: 'links',
    group: '',
    hideLabel: true,
    options: [
      // The operator's numbers: who came, from where, who stayed. System Manager only.
      ...(session.data?.is_system_manager
        ? [{ label: 'Reports', icon: 'lucide-chart-column', route: '/reports' }]
        : []),
      { label: "What's new", icon: 'lucide-sparkles', route: '/changelog' },
      {
        label: 'GitHub repository',
        icon: GithubMark,
        onClick: () => openExternal(REPO_URL),
      },
      {
        label: 'Report a problem',
        icon: 'lucide-bug',
        onClick: () => openExternal(REPORT_URL),
      },
    ],
  },
  {
    key: 'session',
    group: '',
    hideLabel: true,
    options: [{ label: 'Log out', icon: 'lucide-log-out', onClick: logout }],
  },
])
</script>

<template>
  <!--
    Sticky, not fixed, and inside the page's scroll container. It has to share
    that container with the router view: the two centre their columns on the
    same width, so the mark stays in line with the page title once a scrollbar
    appears. z-20 clears PageHeader's own z-10.
  -->
  <header
    class="sticky top-0 z-20 flex h-12 items-center border-b border-outline-gray-1 bg-surface-base"
  >
    <!-- Same centred column and same gutters as the router view below, so the
         mark lines up with the page title. -->
    <div
      class="mx-auto flex w-full max-w-[1240px] items-center gap-2 px-3 sm:px-5"
    >
      <!--
        Three parts, and from 640px the outer two are `flex-1 basis-0`. They
        claim the same width whatever they hold, so the switcher between them
        sits on the centre of the bar and not on the centre of the space left
        over. `justify-between` cannot do that: it parks the switcher against
        the mark, and the bar shifts it again every time the right side changes
        width.

        Under 640px the mark leaves the bar, signed in. The switcher, Settings
        and the Avatar already fill a 375px line, and the mark is the one of
        the four that repeats itself: "My prototypes" goes to the same route.
        A Guest has no switcher, so a Guest keeps the mark at every width.
      -->
      <div
        class="min-w-0 items-center"
        :class="account ? 'hidden sm:flex sm:flex-1 sm:basis-0' : 'flex'"
      >
        <router-link
          class="-mx-1 flex items-center gap-2 rounded-4 px-1 py-1 focus-visible:ring-0 focus-visible:focus-ring"
          :to="home"
        >
          <SketchLogo class="size-6 shrink-0" />
          <!--
            The wordmark hides under 640px, for a Guest too. It repeats a name
            the tab title already gives, and it costs the width the What's new /
            GitHub / Sign in row needs on a phone.
          -->
          <span class="hidden text-base-semibold text-ink-gray-8 sm:inline"
            >Frappe Sketch</span
          >
        </router-link>
      </div>

      <!--
        The gallery switcher, signed in only. A Guest has no gallery of their
        own, so there is nothing to switch between and the bar keeps the
        What's new / GitHub / Sign in row instead.

        `ghost` paints no track. The pair reads as two labels on the bar, and
        only the open one carries a surface. `subtle` boxed them in a grey
        rail, which put a second border across a bar that already has one.
        `sm` is 28px, so the switcher sits inside the 48px bar without setting
        its height. The pill follows the route, so it never moves on hover and
        the bar never changes height.
      -->
      <TabButtons
        v-if="account"
        v-model="gallery"
        :options="galleries"
        size="sm"
        variant="ghost"
      />

      <div class="flex flex-1 basis-0 items-center justify-end gap-2">
        <!--
          Signed out, on /feed. What's new, the source, and the way in. None
          is solid, which is the standing rule, and the row is the same 32px
          tall as the signed-in one, so the bar does not move when the
          session lands. Under 640px GitHub keeps its mark and drops its
          word, so the row still fits a 390px line.
        -->
        <template v-if="!account">
          <Button
            label="What's new"
            theme="gray"
            variant="ghost"
            route="/changelog"
          />
          <Button
            class="max-sm:hidden"
            :icon-left="GithubMark"
            label="GitHub"
            theme="gray"
            variant="ghost"
            @click="openExternal(REPO_URL)"
          />
          <Button
            class="sm:hidden"
            :icon="GithubMark"
            label="GitHub repository"
            theme="gray"
            variant="ghost"
            @click="openExternal(REPO_URL)"
          />
          <Button
            icon-left="lucide-log-in"
            label="Sign in"
            theme="gray"
            variant="subtle"
            @click="goToLogin('top_bar')"
          />
        </template>

        <!--
          Settings is its own control in the bar, not a row inside the account menu: the token lives there, and
          a user reconnecting on a second machine should not have to open a menu to find it. Icon only at every width,
          with a tooltip. `label` stays: on an icon-only Button it becomes the `aria-label` (`Button.vue:334`), so the
          control is still named to a screen reader.
        -->
        <Tooltip v-if="account" text="Settings">
          <Button
            v-pointer-focus
            icon="lucide-settings"
            label="Settings"
            theme="gray"
            variant="ghost"
            @click="openSettings()"
          />
        </Tooltip>

        <Dropdown v-if="account" align="end" :options="menu">
          <template #default="{ open }">
            <!-- Only the Avatar's opacity changes on hover and on open (a
                 slight dim, no grey circle), so the bar never moves. The
                 Avatar holds its size with no label and no image. A mouse
                 click leaves no ring (`v-pointer-focus`); Tab still does.

                 The 32px target is 4px wider than the 24px `md` Avatar inside
                 it (frappe-ui Avatar.vue:109, `w-6 h-6`), so centring the
                 Avatar pushed it 4px inside the right rail that the page
                 header, the card menus and the dropdowns all share. `-mr-1`
                 hangs that 4px past the gutter and puts the Avatar back on
                 the rail. -->
            <button
              v-pointer-focus
              aria-label="Account"
              class="-mr-1 flex size-8 shrink-0 items-center justify-center rounded-full transition focus-visible:ring-0 focus-visible:focus-ring"
              :class="open ? 'opacity-80' : 'hover:opacity-80'"
              type="button"
            >
              <Avatar :image="session.data?.user_image" :label="fullName" size="md" />
            </button>
          </template>

          <!-- The check marks the live scheme. Only the theme rows set
               `selected`, and an unset row returns a comment node, which
               `hasRenderableContent` rejects. So the Theme row keeps its own
               submenu chevron. -->
          <template #item-suffix="{ selected }">
            <span
              v-if="selected"
              aria-hidden="true"
              class="lucide-check size-4 shrink-0 text-ink-gray-7"
            />
          </template>
        </Dropdown>
      </div>
    </div>
  </header>
</template>
