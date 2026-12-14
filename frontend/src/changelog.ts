/**
 * What changed in Sketch, newest first: the data behind /changelog.
 *
 * One entry is one thing a person can now do. Small fixes of one release share one "Fixes and polish" entry, which draws
 * a checklist where the others draw a clip. `video` and `poster` are files in `sketch/public/whatsnew/`, named by the
 * entry's id: a silent clip of the one part of the screen that changed, on a gray stage. An entry with no `video` shows
 * text only, because a sentence says it as well as a clip would.
 */

export type ChangeKind = 'feature' | 'improvement' | 'fix'

export interface Change {
  id: string
  /** The merge date, as an ISO date. */
  date: string
  kind: ChangeKind
  title: string
  line: string
  video?: string
  poster?: string
  /** A tighter version of the clip for a phone, where the card has to fill the panel to be readable. */
  phone?: { video: string; poster: string; ratio: string }
  /** Fixes only: one line each, with the part of Sketch it touches. */
  fixes?: { text: string; area: string }[]
}

const asset = (file: string) => `/assets/sketch/whatsnew/${file}`
const clip = (id: string) => ({ video: asset(`${id}.mp4`), poster: asset(`${id}.jpg`) })

export const changes: Change[] = [
  {
    id: 'profile-photo',
    date: '2026-12-14',
    kind: 'feature',
    title: 'Your photo and name',
    line: 'Upload a photo, remove it or change your name in Settings, which is now a window with a sidebar.',
    ...clip('profile'),
    phone: { video: asset('profile-phone.mp4'), poster: asset('profile-phone.jpg'), ratio: '420 / 440' },
  },
  {
    id: 'delete-account',
    date: '2026-12-14',
    kind: 'feature',
    title: 'Delete your account',
    line: 'Settings > Profile can delete your account. You type your username first, so it never happens by accident.',
    ...clip('delete-account'),
    phone: { video: asset('delete-account-phone.mp4'), poster: asset('delete-account-phone.jpg'), ratio: '420 / 440' },
  },
  {
    id: 'agents-named',
    date: '2026-12-14',
    kind: 'improvement',
    title: 'See which agents are connected',
    line: 'Settings > Agents lists each connected app by name, and Add an agent opens the setup when you want another.',
  },
  {
    id: 'invite-search',
    date: '2026-12-10',
    kind: 'feature',
    title: 'Invite people as you type',
    line: 'Type two letters of a username or a name and Sketch suggests people. Pick one and they are invited.',
    ...clip('invite-search'),
  },
  {
    id: 'undo-shared',
    date: '2026-12-10',
    kind: 'improvement',
    title: 'Remove from Shared, with Undo',
    line: 'Take a prototype someone shared with you off your list. You have 8 seconds to bring it back.',
    ...clip('undo-shared'),
  },
  {
    id: 'new-prototype',
    date: '2026-12-10',
    kind: 'feature',
    title: 'New prototype writes the brief for you',
    line: 'Answer a few questions and copy a ready prompt for your agent. Nothing is created until your agent builds it.',
    ...clip('new-prototype'),
    phone: { video: asset('new-prototype-phone.mp4'), poster: asset('new-prototype-phone.jpg'), ratio: '420 / 440' },
  },
  {
    id: 'status-screens',
    date: '2026-12-10',
    kind: 'improvement',
    title: 'Status screens',
    line: 'A prototype that is empty, still being built or broken now says so, instead of showing a blank page.',
    ...clip('status-screens'),
    phone: { video: asset('status-screens-phone.mp4'), poster: asset('status-screens-phone.jpg'), ratio: '420 / 440' },
  },
  {
    id: 'profile-pages',
    date: '2026-12-10',
    kind: 'feature',
    title: 'A page for each person',
    line: 'Open /u/name to see that person’s public prototypes. The feed’s picker now reads Created by.',
  },
  {
    id: 'notes-in-dialogs',
    date: '2026-12-10',
    kind: 'improvement',
    title: 'Notes and pins inside dialogs',
    line: 'A note or pin placed in a dialog waits on the button that opens it. Escape puts the tool down first.',
  },
  {
    id: 'first-visit',
    date: '2026-12-10',
    kind: 'improvement',
    title: 'A clearer first visit',
    line: 'My prototypes opens with what to do first, and each row says whether your agent is still building.',
  },
  {
    id: 'fixes-2026-12-10',
    date: '2026-12-10',
    kind: 'fix',
    title: 'Fixes and polish',
    line: 'Smaller fixes from this release.',
    fixes: [
      { text: 'A comment pin stays on the element you clicked', area: 'Comments' },
      { text: 'A pin inside a closed popover, section or tab finds its way back', area: 'Comments' },
      { text: 'A page that redirects as it mounts no longer closes the canvas', area: 'Canvas' },
      { text: 'Canvas tiles and the Demo pill show a set whose options are dialogs', area: 'Canvas' },
    ],
  },
  {
    id: 'variant-branches',
    date: '2026-12-09',
    kind: 'feature',
    title: 'Variant branches',
    line: 'A variant that grew out of another is drawn as a tree on the canvas, so you can see where each idea came from.',
    ...clip('variant-branches'),
    phone: { video: asset('variant-branches-phone.mp4'), poster: asset('variant-branches-phone.jpg'), ratio: '470 / 450' },
  },
  {
    id: 'delete-variant',
    date: '2026-12-07',
    kind: 'feature',
    title: 'Delete one variant',
    line: 'Remove a single option from the canvas. Keep only this asks before it deletes the rest.',
    ...clip('delete-variant'),
    phone: { video: asset('delete-variant-phone.mp4'), poster: asset('delete-variant-phone.jpg'), ratio: '470 / 450' },
  },
  {
    id: 'tiles-fit',
    date: '2026-11-19',
    kind: 'improvement',
    title: 'Canvas tiles fit their variant',
    line: 'Each tile is as big as its variant, and zooming out stops at half size so nothing turns to dust.',
  },
  {
    id: 'canvas',
    date: '2026-10-30',
    kind: 'feature',
    title: 'Canvas',
    line: 'See every option of a component side by side, and comment on any of them.',
    ...clip('canvas'),
    phone: { video: asset('canvas-phone.mp4'), poster: asset('canvas-phone.jpg'), ratio: '470 / 285' },
  },
  {
    id: 'states',
    date: '2026-10-30',
    kind: 'feature',
    title: 'State machine',
    line: 'Pick an option, then see it loading, empty, failing and more, side by side.',
    ...clip('states'),
  },
  {
    id: 'team',
    date: '2026-10-30',
    kind: 'feature',
    title: 'Invite your team',
    line: 'Invite by GitHub username, see whose option is whose, and make the best one the default.',
    ...clip('team'),
    phone: { video: asset('team-phone.mp4'), poster: asset('team-phone.jpg'), ratio: '420 / 440' },
  },
  {
    id: 'comments',
    date: '2026-10-30',
    kind: 'feature',
    title: 'Comments on prototypes',
    line: 'Pin a comment anywhere on a page, reply, @mention, resolve.',
    ...clip('comments'),
  },
  {
    id: 'annotations',
    date: '2026-10-30',
    kind: 'feature',
    title: 'Annotations',
    line: 'Pin a note, tweak how it looks right on the page, then hand both to your agent in one prompt.',
    ...clip('annotations'),
    phone: { video: asset('annotations-phone.mp4'), poster: asset('annotations-phone.jpg'), ratio: '420 / 440' },
  },
]

export const KINDS: { value: 'all' | ChangeKind; label: string; none: string }[] = [
  { value: 'all', label: 'All', none: 'No changes yet.' },
  { value: 'feature', label: 'Features', none: 'No features yet.' },
  { value: 'improvement', label: 'Improvements', none: 'No improvements yet.' },
  { value: 'fix', label: 'Fixes', none: 'No fixes yet.' },
]

export const KIND_BADGE: Record<ChangeKind, { label: string; theme: 'blue' | 'green' | 'amber' }> = {
  feature: { label: 'Feature', theme: 'blue' },
  improvement: { label: 'Improvement', theme: 'green' },
  fix: { label: 'Fix', theme: 'amber' },
}
