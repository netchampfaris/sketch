/**
 * The agent apps Sketch names by their logo: floating on the feed hero, and in the "Works with" row under the first-use
 * connect card. The prompt works in all of them, so no screen asks which one the person uses.
 *
 * The logos are the apps' own marks, monochrome, from the SVGs in `assets/agents/` (each file names its source).
 */
import claude from './assets/agents/claude.svg?raw'
import codex from './assets/agents/codex.svg?raw'
import copilot from './assets/agents/copilot.svg?raw'
import cursor from './assets/agents/cursor.svg?raw'
import windsurf from './assets/agents/windsurf.svg?raw'

export interface AgentApp {
  name: string
  logo: string
}

export const agents = {
  claude: { name: 'Claude Code', logo: claude },
  cursor: { name: 'Cursor', logo: cursor },
  codex: { name: 'Codex', logo: codex },
  copilot: { name: 'GitHub Copilot in VS Code', logo: copilot },
  windsurf: { name: 'Windsurf', logo: windsurf },
} satisfies Record<string, AgentApp>

/** Every app, in the order the rows show them. */
export const agentApps: AgentApp[] = Object.values(agents)
