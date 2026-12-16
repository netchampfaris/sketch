/** The shapes `sketch.api` returns. One place, so screens agree on them. */

export interface SketchSession {
  user: string
  username: string
  full_name: string
  user_image: string
  /** `Upload` while an uploaded photo is the Avatar. `GitHub` before that, and after Remove (`sketch/profile.py`). */
  photo_source: 'GitHub' | 'Upload'
  has_token: boolean
  /**
   * When the agent last called /mcp with a good token. Null until it does.
   *
   * This is the connection signal, not `has_token`: `get_agent_token` mints a
   * token on read, so `has_token` turns true the moment a user opens Settings
   * (plan v2, step 1.5). Optional here because the server field is new; every
   * reader must survive an older reply.
   */
  last_used?: string | null
  /** The same instant as "2 minutes ago". Null until the agent connects. */
  last_used_pretty?: string | null
  /** Every agent app that used the token, most recent first. Optional for the same reason as `last_used`. */
  agents?: ConnectedAgent[]
  mcp_endpoint: string
  logout_url: string
  /** The account menu offers Reports to a System Manager only. */
  is_system_manager?: boolean
}

/** Someone who made something new on a prototype. `sketch.badges.card`. */
export interface NewPerson {
  username: string
  /** Full name, or the username when there is none. */
  name: string
  /** `User.user_image`, or "" for a user who has none. */
  image: string
}

/**
 * What changed on a prototype since this person last looked: the pill on its gallery card (`PrototypeMarker.vue`).
 * Counts are what is still unseen. `by` is the first three people, `more` how many others.
 * `mention` is set when someone named this person in a comment they have not opened.
 * `invited` is set for an invited editor until they first open the prototype, and `adopted` while the owner's
 * making their variant the default is still unseen.
 */
export interface PrototypeNew {
  /** When the newest of it happened, as "2 hours ago". */
  ago: string
  variants: number
  comments: number
  by: NewPerson[]
  more: number
  mention: { by: NewPerson; thread: string } | null
  invited: { by: NewPerson } | null
  adopted: { label: string; by: NewPerson } | null
}

export interface Prototype {
  name: string
  title: string
  slug: string
  pin: string
  is_public: boolean
  file_count: number
  /** Derived on the server. No field stores it (spec 2). */
  description: string
  modified: string
  updated: string
  /** Same-origin path the Viewer serves. The card links here. */
  viewer_path: string
  /** Absolute link a visitor can open. */
  public_url: string
  /**
   * The card picture, one same-origin path per theme.
   *
   * Null until an agent has run `check` with `screenshot: true`. A theme is
   * absent when that capture failed, so a reader falls back to `light`.
   */
  thumbnail: PrototypeThumbnail | null
  /** Who it is shared with, oldest invite first. Empty on a shared card: that is the owner's to know. */
  editors?: SharePerson[]
  /** How many people like it: the owner's own count, kept while it is private. 0 on a row shared with the reader. */
  like_count?: number
  /** Null when nothing is new. Absent on rows the gallery does not draw for a person. */
  new?: PrototypeNew | null
  /** The newest paths the agent wrote since its last commit, newest last. Owned rows only (`list_prototypes`). */
  writing?: string[]
  /** False until the Prototype has a version: one the agent made over MCP and has not committed yet. Owned rows only. */
  committed?: boolean
  /** Uncommitted or with pending writes, and written to in the last half hour: the agent is still at it. Owned rows only. */
  building?: boolean
}

/** The first-use steps after the prompt is copied (`ConnectStatus.vue`). */
export type ConnectStep = 'Waiting' | 'Building' | 'Arrival'

/** A person as the Share dialog and the shared cards draw them. */
export interface SharePerson {
  username: string
  full_name: string
  /** `User.user_image`, or "" for a user who has none. */
  user_image: string
}

/** What the Share dialog draws. `sketch.api.share_info`, `invite_editor` and `remove_editor`. */
export interface ShareState {
  is_public: boolean
  /** The address of the Viewer. It opens for the owner and the people invited, and for anyone when public. */
  public_url: string
  owner: SharePerson
  /** In the order they were invited. */
  editors: SharePerson[]
  /** People who commented and are not invited, first to comment first. They lose access when the link goes private. */
  commenters: { username: string; full_name: string }[]
}

/** A Prototype somebody invited you to edit (`sketch.api.shared_prototypes`), or one you only talked on (`conversations`). */
export interface SharedPrototype extends Prototype {
  owner: SharePerson
}

/**
 * One card on /feed: a public Prototype, and who wrote it.
 *
 * Not a `Prototype`. `sketch.api.public_prototypes` answers a different row
 * (`_public_row`): it names the owner, because the feed crosses users, and it
 * drops `pin` and `is_public`, because every row on it is public and the Pin
 * is a build detail. Nothing here may be written, so there is no `name`: the
 * document id is the owner's, and the address is `username` plus `slug`.
 */
export interface PublicPrototype {
  title: string
  /** The owner's handle. The first half of every Viewer address. */
  username: string
  /** The Avatar's fallback. It makes the initials when there is no image. */
  full_name: string
  /** `User.user_image`, or "" for a user who has none. */
  user_image: string
  slug: string
  file_count: number
  /** Derived on the server, like `Prototype.description`. */
  description: string
  modified: string
  updated: string
  viewer_path: string
  public_url: string
  thumbnail: PrototypeThumbnail | null
  /** The id `sketch.api.like` takes. */
  name: string
  /** How many people like it. */
  like_count: number
  /** Whether the reader likes it. Always false for a Guest. */
  liked: boolean
  /** The reader's own: the heart shows the count and cannot be pressed. */
  own: boolean
}

/** One batch of the feed. `next` is the cursor for the batch after it, or null at the end of the list. */
export interface PublicFeedPage {
  items: PublicPrototype[]
  next: string | null
}

/** Somebody with public Prototypes, for the feed's owner picker. `count` is their true total on the server. */
export interface PublicOwner {
  username: string
  full_name: string
  user_image: string
  count: number
}

/** See `Prototype.thumbnail`. Written by `sketch/thumbnails.py`. */
export interface PrototypeThumbnail {
  light?: string
  dark?: string
}

/** One row in the Files browser. `sketch.api.list_prototype_files`. */
export interface PrototypeFile {
  path: string
  /** Bytes on disk. */
  size: number
}

/** One file's source. `sketch.api.read_prototype_file`. */
export interface PrototypeFileSource extends PrototypeFile {
  content: string
  /** True when the file is longer than the server sends. */
  truncated: boolean
}

export interface PrototypeFileChange {
  path: string
  /** One of "added", "modified", "deleted". */
  action: string
}

export interface PrototypeVersion {
  name: string
  /** 1-based, per Prototype. */
  sequence: number
  /** The user prompt, stored verbatim. */
  prompt: string
  /** The invited editor whose agent made this version. Null for the owner's own. */
  author?: { username: string; full_name: string } | null
  summary: string
  changes: PrototypeFileChange[]
  files_added: number
  files_modified: number
  files_deleted: number
  creation: string
  created: string
  /**
   * What recorded the row: an agent request, a Restore, or the first tree.
   * A restore row reads differently in the history list.
   */
  kind: 'request' | 'restore' | 'created'
  /** On a restore row, the `sequence` it restored. Null on every other row. */
  restored_from: number | null
  /** On a restore row, who asked: the Sketch UI or the agent. Null otherwise. */
  source: 'App' | 'Agent' | null
  /**
   * False for a row recorded before the server kept snapshots. Such a row has
   * nothing to go back to, so it gets no Restore button.
   */
  restorable: boolean
}

/** The file counts a restore changes, dry run or not. */
export interface RestoreSummary {
  changes: PrototypeFileChange[]
  files_added: number
  files_modified: number
  files_deleted: number
}

/** `sketch.api.restore_version` with `dry_run: 1`. Nothing is written. */
export interface RestorePreview extends RestoreSummary {
  sequence: number
}

/**
 * `sketch.api.restore_version` with `dry_run: 0`.
 *
 * `recorded` is false when the tree already matched, and then no new version
 * exists, so `sequence` and `restored_from` may be absent.
 */
export interface RestoreResult extends RestoreSummary {
  recorded: boolean
  sequence?: number
  restored_from?: number
}

export interface AgentToken {
  token: string
  endpoint: string
  /** See `SketchSession.last_used`. Same field, same meaning. */
  last_used?: string | null
  /** See `SketchSession.last_used_pretty`. */
  last_used_pretty?: string | null
  /** See `SketchSession.agents`. */
  agents?: ConnectedAgent[]
}

/**
 * One agent app that used the token (`sketch.agents.rows`). `client` is the MCP `clientInfo.name` it sent; null for a
 * connection from before names were recorded. `agentClients.ts` turns it into a name and an icon.
 */
export interface ConnectedAgent {
  client: string | null
  last_used: string
  last_used_pretty: string
}

/** `sketch.api.delete_versions`, dry run or not. */
export interface PruneResult {
  deleted: number
  freed_bytes: number
}

/** `sketch.api.history_usage`: bytes the history takes, and the most it may take. */
export interface HistoryUsage {
  used_bytes: number
  cap_bytes: number
}

/** `sketch.api.delete_account_preview`: what deleting the account removes, and what of theirs stays elsewhere. */
export interface DeleteAccountPreview {
  username: string
  prototypes: number
  /** Of `prototypes`, how many are shared with someone, and with how many people in all. */
  shared_prototypes: number
  shared_people: number
  /** Their comments and replies on other people's prototypes. They stay, by "Deleted user". */
  comments_elsewhere: number
  /** Their variants on other people's prototypes, adopted ones too. They stay, by "Deleted user". */
  variants_elsewhere: number
}
