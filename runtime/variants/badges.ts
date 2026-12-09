// What is new for this reader, as the Viewer shell says (runtime/shell/badges.ts holds the server's snapshot and
// reports what the person looks at, over the session). The shell sends only the option values new to this person
// (`display.newOptions`); this keeps them for the visit, for the tile's "New" badge. Nothing here talks to the server.
//
// A badge stays on screen for the visit it was loaded in, so it never vanishes under the pointer, until its tile is
// clicked: that tile is then the one being looked at, and its badge goes at once. The shell hears which tile is live and
// leaves it out when it names the new options to a reloaded frame, so the badge stays gone for the visit. What counts as
// seen on the server is the shell's business; this says nothing to it.
import { reactive } from 'vue'

export const badges = reactive({
  // Options new to this person when the page loaded, less the ones whose tile was clicked since.
  fresh: {} as Record<string, true>,
})

// New since the person last looked, as of this visit's start. The tile's "New" badge.
export const isNew = (option: string) => !!badges.fresh[option]

// A tile was clicked: its option is no longer new for the rest of this page's life.
export const forget = (option: string) => {
  delete badges.fresh[option]
}
