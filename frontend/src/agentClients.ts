/**
 * Settings > Agents names each connected agent from the `clientInfo.name` its MCP client sent (`sketch/agents.py`).
 * Clients spell it their own way ("claude-code", "codex-mcp-client", "cursor-vscode", "Visual Studio Code"), so a
 * name is normalised and matched by its leading words. A name this list does not know shows as itself, tidied, with a
 * generic icon. The version is never shown.
 *
 * Pure on purpose: no SVG import, so `node --test` can load it (`agentClients.test.ts`).
 */

/** A key of `agents` in `agents.ts`, for the apps Sketch carries a logo for. */
export type AgentLogoKey = 'claude' | 'codex' | 'cursor' | 'windsurf'

export interface AgentClient {
  name: string
  /** The app's own mark, when Sketch has it. */
  logo: AgentLogoKey | null
  /** A lucide class, used when there is no logo. */
  icon: string
}

const GENERIC_ICON = 'lucide-bot'

/** Normalised client-name prefixes, matched in this order. */
const KNOWN: [prefix: string, client: Omit<AgentClient, 'icon'> & { icon?: string }][] = [
  ['claude-code', { name: 'Claude Code', logo: 'claude' }],
  // Claude.ai's connectors send "Anthropic" or "Anthropic/ClaudeAI" as well as "claude-ai".
  ['claude-ai', { name: 'Claude', logo: 'claude' }],
  ['anthropic', { name: 'Claude', logo: 'claude' }],
  ['codex', { name: 'Codex', logo: 'codex' }],
  ['cursor', { name: 'Cursor', logo: 'cursor' }],
  ['gemini-cli', { name: 'Gemini CLI', logo: null, icon: 'lucide-sparkle' }],
  ['vscode', { name: 'VS Code', logo: null, icon: 'lucide-code-xml' }],
  // VS Code sends its product name: "Visual Studio Code", "Visual Studio Code - Insiders", or "Code - OSS".
  ['visual-studio-code', { name: 'VS Code', logo: null, icon: 'lucide-code-xml' }],
  ['code-oss', { name: 'VS Code', logo: null, icon: 'lucide-code-xml' }],
  ['opencode', { name: 'OpenCode', logo: null, icon: 'lucide-square-terminal' }],
  ['windsurf', { name: 'Windsurf', logo: 'windsurf' }],
  ['zed', { name: 'Zed', logo: null, icon: 'lucide-square-code' }],
]

/** The row for a token used before names were recorded (`client` null). */
const UNNAMED: AgentClient = { name: 'An agent', logo: null, icon: GENERIC_ICON }

/** A connected app as the Agents panel lists it. */
export interface AgentRow extends AgentClient {
  ago: string
}

/**
 * The server's rows (most recent first), one per app. Two raw names can be one app (Claude.ai sends "Anthropic" and
 * "Anthropic/ClaudeAI"), so rows with the same display name fold into the first, most recent one.
 */
export function agentRows(rows: { client: string | null; last_used_pretty: string }[]): AgentRow[] {
  const seen = new Set<string>()
  const out: AgentRow[] = []
  for (const row of rows) {
    const client = describeAgent(row.client)
    if (seen.has(client.name)) continue
    seen.add(client.name)
    out.push({ ...client, ago: row.last_used_pretty })
  }
  return out
}

export function describeAgent(client: string | null | undefined): AgentClient {
  const key = normalise(client ?? '')
  if (!key) return UNNAMED
  const match = KNOWN.find(([prefix]) => key === prefix || key.startsWith(`${prefix}-`))
  if (match) return { icon: GENERIC_ICON, ...match[1] }
  return { name: tidy(client ?? ''), logo: null, icon: GENERIC_ICON }
}

/** "Visual Studio Code" and "visual_studio_code" both become "visual-studio-code". */
function normalise(name: string): string {
  return name
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
}

/** "my_agent-client" becomes "My agent client". Case inside the name is kept, so "MyAgent" stays as sent. */
function tidy(name: string): string {
  const words = name.replace(/[-_]+/g, ' ').replace(/\s+/g, ' ').trim()
  return words.charAt(0).toUpperCase() + words.slice(1)
}
