# Copyright (c) 2026, Faris Ansari and contributors
# For license information, please see license.txt

"""A Projects page whose "New project" dialog opens by plain state, as frappe-ui 1.1.0's Dialog does: the button sets
`open = true` and nothing ties it to the dialog. `tree(wired=True)` gives the button aria-controls and aria-expanded
on the dialog's body, as a trigger would. A sidebar of links, cards, and a Shared tab whose rows are buttons: the
places a pin left in the closed dialog used to land on. `tree(filters=True)` adds a Filters section that opens in
place. `twins()` is another page, with a Delete and a Rename dialog alike. Used by test_dialog_pins.py and
test_dialog_openers.py."""

PAGE = """<script setup lang="ts">
import { ref } from 'vue'
import { Badge, Button, Dialog } from 'frappe-ui'

const open = ref(false)
const filters = ref(false)
const tab = ref('mine')
const kind = ref('blank')
const projects = [
  { name: 'Onboarding revamp', meta: 'Edited 2 hours ago', tag: 'Design' },
  { name: 'Billing settings', meta: 'Edited yesterday', tag: 'Product' },
  { name: 'Mobile check-in', meta: 'Edited 3 days ago', tag: 'Design' },
  { name: 'Partner portal', meta: 'Edited last week', tag: 'Research' },
  { name: 'Help center', meta: 'Edited 2 weeks ago', tag: 'Content' },
  { name: 'Team directory', meta: 'Edited last month', tag: 'Product' },
]
const shared = ['Quarterly plan', 'Brand refresh', 'Support macros', 'Hiring loop']
const kinds = [
  { id: 'blank', label: 'Blank project' },
  { id: 'template', label: 'From a template' },
  { id: 'import', label: 'Import from a file' },
]
</script>

<template>
  <div class="flex min-h-screen bg-surface-gray-1">
    <nav class="w-52 shrink-0 border-r border-outline-gray-2 bg-surface-white p-3">
      <p class="px-2 py-1 text-sm font-medium text-ink-gray-5">Workspace</p>
      <ul class="mt-1 space-y-0.5">
        <li><a class="block rounded px-2 py-1.5 text-base text-ink-gray-7" href="#/">Home</a></li>
        <li><a class="block rounded bg-surface-gray-2 px-2 py-1.5 text-base font-medium text-ink-gray-9" href="#/">Projects</a></li>
        <li><a class="block rounded px-2 py-1.5 text-base text-ink-gray-7" href="#/">Templates</a></li>
        <li><a class="block rounded px-2 py-1.5 text-base text-ink-gray-7" href="#/">Settings</a></li>
      </ul>
    </nav>
    <div class="flex-1 px-8 py-6">
      <div class="flex items-center justify-between">
        <div class="flex items-center gap-1">
          <button type="button" class="rounded px-3 py-1.5 text-base" :class="tab === 'mine' ? 'bg-surface-white font-medium text-ink-gray-9 shadow-sm' : 'text-ink-gray-6'" @click="tab = 'mine'">My projects</button>
          <button type="button" class="rounded px-3 py-1.5 text-base" :class="tab === 'shared' ? 'bg-surface-white font-medium text-ink-gray-9 shadow-sm' : 'text-ink-gray-6'" @click="tab = 'shared'">Shared</button>
__FILTERS__
        </div>
        <Button variant="solid" label="New project" icon-left="lucide-plus" __WIRED_BUTTON__ @click="open = true" />
      </div>

__FILTERS_PANEL__
      <div v-if="tab === 'mine'" class="mt-6 grid grid-cols-3 gap-4">
        <div v-for="p in projects" :key="p.name" class="rounded-lg border border-outline-gray-2 bg-surface-white p-4">
          <div class="h-20 rounded bg-surface-gray-2" />
          <div class="mt-3">
            <p class="text-base font-medium text-ink-gray-9">{{ p.name }}</p>
            <p class="mt-1 text-sm text-ink-gray-5">{{ p.meta }}</p>
          </div>
          <span class="mt-3 inline-flex"><Badge :label="p.tag" /></span>
        </div>
      </div>
      <ul v-else class="mt-6 divide-y divide-outline-gray-1 rounded-lg border border-outline-gray-2 bg-surface-white">
        <li v-for="s in shared" :key="s"><button type="button" class="w-full px-4 py-3 text-left text-base text-ink-gray-8">{{ s }}</button></li>
      </ul>
    </div>

    <div class="fixed bottom-4 left-4 w-44 rounded-lg border border-outline-gray-2 bg-surface-white p-3 shadow-sm">
      <p class="text-sm font-medium text-ink-gray-9">What's new</p>
      <p class="mt-1 text-sm text-ink-gray-6">Share a project with a link.</p>
    </div>

    <Dialog v-model="open">
      <div __WIRED_BODY__>
        <div>
          <h3 class="text-xl font-semibold text-ink-gray-9">New project</h3>
        </div>
        <div class="mt-1">
          <p class="text-base text-ink-gray-6">Pick how you want to start. You can change it later.</p>
        </div>
        <div class="mt-4">
          <ul class="space-y-2">
            <li v-for="k in kinds" :key="k.id">
              <button type="button" class="w-full rounded border px-3 py-2 text-left text-base" :class="kind === k.id ? 'border-outline-gray-4 bg-surface-gray-2' : 'border-outline-gray-2'" @click="kind = k.id">{{ k.label }}</button>
            </li>
          </ul>
        </div>
        <div class="mt-6 flex items-center justify-between">
          <p class="text-sm text-ink-gray-5">Projects are private until you share them.</p>
          <div class="flex gap-2">
            <Button label="Cancel" @click="open = false" />
            <Button variant="solid" label="Create" @click="open = false" />
          </div>
        </div>
      </div>
    </Dialog>
  </div>
</template>
"""


APP = (
	"<script setup lang='ts'>\nimport { RouterView } from 'vue-router'\n</script>\n\n"
	"<template>\n  <div class='min-h-screen w-full bg-surface-base text-ink-gray-8'>\n"
	"    <RouterView />\n  </div>\n</template>\n"
)
ROUTER = (
	"import type { RouteRecordRaw } from 'vue-router'\nimport Projects from './pages/Projects.vue'\n\n"
	"const routes: RouteRecordRaw[] = [{ path: '/', name: 'Projects', component: Projects, meta: { title: 'Projects' } }]\n\n"
	"export default routes\n"
)


#: A Filters section that opens in place, by a button that says so: notes in it pile on that button while it is shut.
FILTERS = """          <button type="button" class="rounded px-3 py-1.5 text-base text-ink-gray-6" aria-controls="filters-panel" :aria-expanded="filters" @click="filters = !filters">Filters</button>\n"""
FILTERS_PANEL = """      <div v-if="filters" id="filters-panel" class="mt-4 flex gap-6 rounded-lg border border-outline-gray-2 bg-surface-white p-3">
        <p class="text-base text-ink-gray-7">Only design projects</p>
        <p class="text-base text-ink-gray-7">Hide archived projects</p>
      </div>\n"""


def tree(wired: bool = False, filters: bool = False) -> dict:
	"""`filters` adds the Filters section; without it the page is as it always was."""
	page = PAGE.replace("__FILTERS__\n", FILTERS if filters else "").replace(
		"__FILTERS_PANEL__\n", FILTERS_PANEL if filters else ""
	)
	page = page.replace(
		"__WIRED_BUTTON__", 'aria-controls="new-project-body" :aria-expanded="open"' if wired else ""
	)
	page = page.replace("__WIRED_BODY__", 'id="new-project-body"' if wired else "")
	page = page.replace("<div >", "<div>").replace("  @click", " @click")
	return {"src/App.vue": APP, "src/pages/Projects.vue": page, "src/router.ts": ROUTER}


#: One page that writes two dialogs alike, each opened by a plain button and each with a Cancel: a note on Delete's
#: Cancel must never sit on Rename's. From its second opening on, Delete's dialog says so above its buttons, which moves
#: its Cancel down, and offers a plain button before it, so the path saved to Cancel finds it no more. Below the card, a
#: password field whose Show button keeps focus in it by preventing its pointerdown, as frappe-ui's Password does, and a
#: Copy button that prevents its mousedown, as the editor's code block does. A Follow button whose words become
#: Following: they sit beside a dot, so Vue changes the text node's data, not the button's children.
TWINS = """<script setup lang="ts">
import { ref } from 'vue'
import { Button, Dialog } from 'frappe-ui'

const remove = ref(false)
const rename = ref(false)
const opens = ref(0)
const secret = ref('')
const shown = ref(false)
const following = ref(false)
// For the test to change Follow's words while a tool is on, when a click would be a pick.
window.toggleFollow = () => (following.value = !following.value)
function askDelete() {
  opens.value++
  remove.value = true
}
</script>

<template>
  <div class="p-8">
    <div class="flex items-center gap-2 rounded-lg border border-outline-gray-2 bg-surface-white p-4">
      <p class="flex-1 text-base font-medium text-ink-gray-9">Onboarding revamp</p>
      <Button label="Rename" @click="rename = true" />
      <Button label="Delete" @click="askDelete" />
    </div>
    <div class="mt-4 flex items-center gap-2">
      <input v-model="secret" aria-label="Password" type="password" class="rounded border border-outline-gray-2 px-2 py-1.5 text-base" />
      <button type="button" class="px-2 text-base text-ink-gray-6" @pointerdown.prevent @click="shown = !shown">Show</button>
      <button type="button" class="px-2 text-base text-ink-gray-6" @mousedown.prevent>Copy</button>
      <button type="button" class="px-2 text-base text-ink-gray-6" @click="following = !following">{{ following ? 'Following' : 'Follow' }}<span class="ml-1 inline-block size-1.5 rounded-full bg-surface-gray-5" /></button>
    </div>

    <Dialog v-model="remove">
      <div>
        <h3 class="text-xl font-semibold text-ink-gray-9">Delete project</h3>
        <p class="mt-1 text-base text-ink-gray-6">This cannot be undone.</p>
        <div v-if="opens > 1" class="mt-2"><p class="text-sm text-ink-gray-5">You opened this before.</p></div>
        <div class="mt-6 flex justify-end gap-2">
          <button v-if="opens > 1" type="button" class="px-2 text-base text-ink-gray-6">Keep a copy</button>
          <Button label="Cancel" @click="remove = false" />
          <Button variant="solid" label="Delete" @click="remove = false" />
        </div>
      </div>
    </Dialog>
    <Dialog v-model="rename">
      <div>
        <h3 class="text-xl font-semibold text-ink-gray-9">Rename project</h3>
        <p class="mt-1 text-base text-ink-gray-6">Give it a new name.</p>
        <div class="mt-6 flex justify-end gap-2">
          <Button label="Cancel" @click="rename = false" />
          <Button variant="solid" label="Rename" @click="rename = false" />
        </div>
      </div>
    </Dialog>
  </div>
</template>
"""


def twins() -> dict:
	return {"src/App.vue": APP, "src/pages/Projects.vue": TWINS, "src/router.ts": ROUTER}
