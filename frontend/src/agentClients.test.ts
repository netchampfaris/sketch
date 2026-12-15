// Run with `yarn test` (Node's own runner; Node 22.6+ strips the types).
import { test } from 'node:test'
import assert from 'node:assert/strict'
import { agentRows, describeAgent } from './agentClients.ts'

test('known clients get their display name, whatever spelling they send', () => {
  const cases: [string, string][] = [
    ['claude-code', 'Claude Code'],
    ['claude-ai', 'Claude'],
    ['Anthropic', 'Claude'],
    ['Anthropic/ClaudeAI', 'Claude'],
    ['codex', 'Codex'],
    ['codex-mcp-client', 'Codex'],
    ['cursor', 'Cursor'],
    ['cursor-vscode', 'Cursor'],
    ['gemini-cli', 'Gemini CLI'],
    ['gemini-cli-mcp-client', 'Gemini CLI'],
    ['vscode', 'VS Code'],
    ['visual-studio-code', 'VS Code'],
    ['Visual Studio Code', 'VS Code'],
    ['Visual Studio Code - Insiders', 'VS Code'],
    ['Code - OSS', 'VS Code'],
    ['opencode', 'OpenCode'],
    ['windsurf', 'Windsurf'],
    ['windsurf-client', 'Windsurf'],
    ['zed', 'Zed'],
    ['Zed', 'Zed'],
  ]
  for (const [client, name] of cases) assert.equal(describeAgent(client).name, name, client)
})

test('apps Sketch has a logo for use it, the rest a lucide icon', () => {
  assert.equal(describeAgent('claude-code').logo, 'claude')
  assert.equal(describeAgent('codex-mcp-client').logo, 'codex')
  assert.equal(describeAgent('gemini-cli').logo, null)
  assert.equal(describeAgent('gemini-cli').icon, 'lucide-sparkle')
})

test('a prefix only matches whole words', () => {
  // "zedd" is not Zed, and "claude" alone is neither Claude Code nor Claude.
  assert.equal(describeAgent('zedd').name, 'Zedd')
  assert.equal(describeAgent('claude').name, 'Claude')
  assert.equal(describeAgent('claude').logo, null)
})

test('an unknown client shows its own name, tidied, with the generic icon', () => {
  assert.deepEqual(describeAgent('my_agent-client'), { name: 'My agent client', logo: null, icon: 'lucide-bot' })
  assert.equal(describeAgent('mcp-remote').name, 'Mcp remote')
  assert.equal(describeAgent('MyAgent').name, 'MyAgent')
})

test('no name is the connection from before names were recorded', () => {
  for (const client of [null, undefined, '', '  ', '---']) {
    assert.deepEqual(describeAgent(client), { name: 'An agent', logo: null, icon: 'lucide-bot' }, String(client))
  }
})

test('two names for one app fold into its most recent row', () => {
  const rows = agentRows([
    { client: 'Anthropic/ClaudeAI', last_used_pretty: '1 minute ago' },
    { client: 'claude-code', last_used_pretty: '3 minutes ago' },
    { client: 'Anthropic', last_used_pretty: '2 days ago' },
  ])
  assert.deepEqual(
    rows.map((row) => [row.name, row.ago]),
    [
      ['Claude', '1 minute ago'],
      ['Claude Code', '3 minutes ago'],
    ],
  )
})
