<script setup lang="ts">
import { onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { Dialog, FrappeUIProvider, useColorScheme } from 'frappe-ui'
import AppSettings from './components/AppSettings.vue'
import AppTopBar from './components/AppTopBar.vue'
import WhatsNew from './components/WhatsNew.vue'
import { showFlash } from './flash'
import { toSpaPath } from './router'
import {
  goToLogin,
  prototypes,
  session,
  sessionSettled,
  signedIn,
  signedOut,
  SIGNED_OUT,
  takeAfterLogin,
} from './store'

// Restores the saved preference and writes localStorage["theme"], which the
// Viewer reads to theme the iframe (spec 12).
useColorScheme()

const router = useRouter()

/**
 * One session read at boot, and what a failed one means.
 *
 * `get_session` throws for a Guest, and on a public route that is the ordinary
 * answer, not an error: /feed and /about render with no session
 * (`router.ts`, `meta.public`). Every other route needs one, so the browser
 * leaves to sign in (`goToLogin`) and comes back to the path it asked for.
 *
 * `router.isReady()` comes first and is not optional. Every route component is
 * a lazy import, so at `onMounted` the first navigation has not resolved yet
 * and `currentRoute` is still the router's initial location, whose `meta` is
 * empty. Reading it there sent a Guest on /feed to /login about half the time.
 *
 * The gallery is only loaded for a signed-in user. A Guest on /feed reads
 * `public_prototypes` instead, in batches (`feed.ts`).
 */
onMounted(async () => {
  showFlash()
  await router.isReady()
  await session.reload()
  sessionSettled.value = true
  if (session.error) {
    if (!router.currentRoute.value.meta.public) goToLogin()
    return
  }
  goBackToWhereTheyWere()
  prototypes.reload()
})

/**
 * Move to the path the visitor asked for before they signed in.
 *
 * `sketch/www/sketch.py` and `goToLogin` write that path to the
 * `sketch_after_login` cookie, because a `redirect-to` on the login URL comes
 * back on the wrong host. This is the one place that reads it.
 *
 * Only for a signed-in user, and only after `router.isReady()`. `replace`,
 * not `push`: the boot location was never a page the visitor chose, so the
 * Back button must not return to it.
 *
 * With no cookie nothing happens, and the visitor stays where the server sent
 * them. `toSpaPath` drops a `/sketch` prefix, because the cookie holds a
 * request path and the router serves the same routes under "/".
 */
function goBackToWhereTheyWere(): void {
  const back = takeAfterLogin()
  if (!back) return

  // A Prototype is not an SPA route. The server draws it, so the browser goes there for real:
  // this is how "Sign in to comment" brings a person back to the page they were reading.
  if (back.startsWith('/u/')) {
    window.location.replace(back)
    return
  }

  const route = toSpaPath(back)
  if (route !== router.currentRoute.value.fullPath) router.replace(route)
}
</script>

<template>
  <FrappeUIProvider>
    <!--
      No DesktopShell and no sidebar. Two screens and one action did not need a
      nav column, so the shell is one sticky bar over one scroll region.

      This div owns the only overflow, and the bar scrolls inside it as a
      sticky element. Both then measure the same content width, so a scrollbar
      shifts the bar and the page column by the same amount. It is also the
      element PageHeaderBase's `getScrollParent` finds, so a header click
      scrolls the page to the top.
    -->
    <!--
      `text-ink-gray-8` is the page default and it is set once, here. TOKENS.md
      > Hierarchy keeps gray-9 for the strongest values on a screen, unread row
      titles and KPI figures. Sketch draws neither, so gray-9 as the page
      default left nothing above the body copy.
    -->
    <div class="h-full w-full overflow-y-auto bg-surface-base text-ink-gray-8">
      <AppTopBar />
      <!--
        The centred column. With no sidebar the content would otherwise run the
        full width of a wide monitor. 1240px fits three cards across from lg and
        four from 2xl; the top bar below it is as wide, so the two stay aligned.
        A page of prose caps itself at its own measure.

        No horizontal padding here: PageHeader and every page body already
        apply the `px-3 sm:px-5` gutter, so a second one would double it.
      -->
      <div class="mx-auto w-full max-w-[1240px]">
        <router-view />
      </div>
    </div>
    <!-- Mounted once, so any screen can open it (`openWhatsNew`). -->
    <WhatsNew />
    <!-- Settings, signed in only: the gear and a /settings link open it (`settings.ts`). -->
    <AppSettings v-if="signedIn" />
    <!-- The session ended while the gallery was open: one place says so, over whatever dialog is up. Mounted only then,
         so it teleports after any open dialog and stacks above it (every frappe-ui Dialog is z-50). -->
    <Dialog
      v-if="signedOut"
      :open="true"
      :title="SIGNED_OUT"
      size="sm"
      :dismissible="false"
      :show-close-button="false"
      :actions="[{ label: 'Sign in', variant: 'solid', onClick: goToLogin }]"
    />
  </FrappeUIProvider>
</template>
