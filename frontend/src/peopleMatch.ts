/**
 * The people search's match rule (`sketch.sharing.search`), for rows already on screen: the username starts with
 * the query, or the name does at a word. The dialog keeps the last answer while the next search runs, and only the
 * rows that still fit what is typed may stay, so Enter never invites someone the text no longer names.
 */
export function matchesQuery(person: { username: string; full_name: string }, query: string): boolean {
  const typed = fold(query.trim().replace(/^@/, ''))
  if (!typed) return false
  return fold(person.username).startsWith(typed) || ` ${fold(person.full_name)}`.includes(` ${typed}`)
}

/** Case and accents ignored, as the database's collation ignores them: "Fábio" fits "fa". */
function fold(text: string): string {
  return text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase()
}
