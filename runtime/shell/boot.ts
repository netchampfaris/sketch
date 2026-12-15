// The shell's boot JSON (sketch/viewer.py shell_payload). Never the tree: the frame has that.
export type Person = { username: string; full_name: string; user_image: string }

export type ShellBoot = {
	name: string
	title: string
	slug: string
	owner_username: string
	role: 'owner' | 'editor' | 'viewer' | 'guest' | ''
	me: Person | null
	is_public: boolean
	sign_in: boolean
	// The heart (sketch/likes.py state): on a public Prototype for everyone, and always for its owner. Null hides it.
	likes: { like_count: number; liked: boolean; own: boolean } | null
	comments_open: number
	badges: unknown
	annotations: unknown
	annotations_epoch: number
	rev: string
	// Whether the agent is still at work on it at load (sketch/build_state.py). The owner's poller keeps it current.
	building: boolean
	csrf_token: string
	prototype_theme: string | null
	frame_src: string
	// The owner's notice that a retired Runtime moved this Prototype, else null (sketch/viewer.py shell_payload).
	moved: { from: string; to: string } | null
}

export function readBoot(): ShellBoot {
	const el = document.getElementById('sketch-shell')
	const raw = (el?.textContent || '').trim()
	if (!raw || raw === 'SKETCH_SHELL') throw new Error('The sketch-shell slot is empty. Open a Prototype, not the shell page.')
	return JSON.parse(raw)
}
