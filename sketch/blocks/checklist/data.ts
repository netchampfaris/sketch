// Sample steps. Replace them with your app's: `locked` holds the reason a step waits,
// `actions` the buttons of the open step (the first one finishes it).
export const title = 'Set up your workspace'

export const steps = [
  { id: 'domain', label: 'Connect your domain', owner: 'Ana Lima', due: 'Yesterday', late: true, done: true },
  { id: 'import', label: 'Import your contacts', hint: 'A CSV with a name and an email per row. Duplicates are merged.', owner: 'Ana Lima', due: 'Today', actions: ['Import CSV', 'Skip'] },
  { id: 'roles', label: 'Set roles and permissions', owner: 'Tom Berg', due: 'Fri', locked: 'Unlocks after Import your contacts' },
  { id: 'invite', label: 'Invite your team', owner: 'Tom Berg', due: 'Next Mon', actions: ['Send invites', 'Skip'] },
  { id: 'billing', label: 'Add a billing contact', owner: 'Raj Patel', due: '15 Oct', actions: ['Add contact'] },
]
