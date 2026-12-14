# Sketch

High-fidelity frappe-ui prototypes, written by your own agent over MCP.

Sketch has no editor and no agent panel. You connect the agent you already use,
ask it to build something, and the prototype renders in the browser with real
frappe-ui components and real design tokens. Not a mock, not an image.

A Frappe app. Live at [sketch.frappe.io](https://sketch.frappe.io).

## How it works

1. You sign in with GitHub and copy your token from Settings.
2. Your agent connects to `https://<site>/mcp` with that token.
3. The agent writes Vue files into a Prototype: `src/pages`, `src/components`,
   `src/App.vue`, `src/router.ts`.
4. The agent verifies rendering and interactions in your authenticated browser.
   Without browser access, it uses hosted `check` for rendering errors and optional screenshots.
5. `commit` records a version, with the prompt that produced it. Gallery previews refresh in the background.

There is no backend inside a Prototype. Data lives in plain `ref`s in the
files, so a prototype is a self-contained tree that renders anywhere.

## Connect an agent

One command for Claude Code:

```bash
claude mcp add --transport http --scope user sketch \
  https://sketch.frappe.io/mcp \
  --header "Authorization: Bearer <your-token>"
```

`--scope user` is not optional. Without it, Claude Code binds Sketch to one
directory.

Settings carries a ready-made block for eight clients: Claude Code, Codex,
OpenCode, Cursor, VS Code, Claude Desktop, Gemini CLI and Windsurf. Each one
already holds your token.

The top-level config key is the usual failure. VS Code uses `servers`, OpenCode
uses `mcp`, Codex uses `mcp_servers`, everybody else uses `mcpServers`.

claude.ai custom connectors cannot work yet. The dialog takes a URL only and
sends no `Authorization` header.

## The tool surface

Twenty tools. Except for `get_skill`, `list_prototypes`, `list_runtimes`, and
`create_prototype`, each tool takes the `prototype` slug.

| Tool | What it does |
| --- | --- |
| `get_skill` | The frappe-ui skill for this server: components, tokens, icons, and the patterns that do not resolve. Read it first |
| `list_prototypes` | Your prototypes, with slug, pin, public flag and URL |
| `list_runtimes` | Installed runtime versions, newest first |
| `set_runtime` | Switch a prototype to an installed runtime version |
| `create_prototype` | An empty prototype. The slug and the public URL come from the name |
| `list_files` | Every file with its size, no content |
| `read_files` | Whole files, by relative path |
| `write_files` | Create a file, or replace one end to end |
| `edit_file` | Replace one exact string that occurs exactly once |
| `edit_files` | Apply ordered replacements across files after validating the complete batch |
| `upload_asset` | Embed an image as an importable data-URL module |
| `delete_file` | Remove one file |
| `check` | Check automatic or explicit routes, with optional viewport and full-page screenshots |
| `commit` | Record a version, with the user's prompt |
| `list_versions` | The version history, newest first |
| `restore_version` | Put the files back as they were after an earlier version. Recorded as a new version |
| `get_annotations` | The notes and tweaks the owner left on the live page with the toolbar |
| `clear_annotations` | Remove applied notes and tweaks, by id or all. The open page reloads empty |
| `set_name` | Rename. The slug never moves |
| `set_public` | Turn the public link on or off |

When using the hosted fallback for mobile detail pages, call `check` with `routes: ["/items/42"]`,
`viewport: {"width": 390, "height": 844}`, `full_page: true`, and `screenshot: true`.
The report lists visited routes. Each screenshot carries its route and capture size.
Gallery thumbnails retain their desktop size.

`upload_asset` takes a module path such as `src/assets/logo.js`, `mime_type`, and `data_base64`.
It accepts PNG, JPEG, GIF, WebP, and SVG images up to 512,000 decoded bytes.
Import the module's default export and bind it to an image's `src`.
The image stays inside the prototype and renders without external requests.
Normal file and tree quotas apply to the generated module.

`edit_files` takes an `edits` array containing `path`, `old_string`, and `new_string`.
Edits run in order. Repeated paths use the preceding edit's result.
A missing or ambiguous match rejects the batch before files change.

Use `list_runtimes` to find installed versions. Call `set_runtime` with the prototype slug and an exact `version`.
The result includes `previous_pin` so you can switch back.
Open owner viewers reload, and thumbnails become stale. Source files and URLs remain unchanged.
Verify compatibility in your browser after switching, or use `check` if browser access is unavailable.
Previews refresh in the background.

Tool arguments are validated against their published schemas.
Commit summaries allow 140 characters. The user's prompt remains unchanged.

`/mcp` speaks streamable HTTP, POST only, and answers both the 2025-06-18 and
2026-07-28 protocol revisions. Every failure is JSON that names the fix.

## Install

```bash
cd $PATH_TO_YOUR_BENCH
bench get-app https://github.com/netchampfaris/sketch --branch main
bench install-app sketch
```

The check step needs a browser. `checkd` is a small Node service that drives
it; `checkd/sketch-checkd.service` is the systemd unit.

## Develop

```bash
yarn install          # installs frontend/ too
yarn dev              # vite, the SPA
yarn build            # the SPA, then every changed Runtime
yarn build:runtime    # every changed Runtime alone
yarn runtime:add      # add a Runtime for frappe-ui `latest`
bench --site <test-site> run-tests --app sketch
```

Run the test suite on a test site only. It creates and drops users and
prototypes.

`pre-commit` handles formatting: ruff, eslint, prettier, pyupgrade.

```bash
cd apps/sketch && pre-commit install
```

## Layout

| Path | What lives there |
| --- | --- |
| `sketch/mcp/` | The `/mcp` endpoint: JSON-RPC transport, the tool surface, the error contract |
| `sketch/` | The Frappe app: doctypes, auth, the prototype file store, the viewer |
| `sketch/skill/` | The frappe-ui skill `get_skill` serves |
| `sketch/recipes/` | Starter trees offered at creation |
| `frontend/` | The Sketch SPA. Vue 3, vite, frappe-ui |
| `runtime/` | The shared browser bundle a Prototype renders with. One per frappe-ui version |
| `checkd/` | The Node service behind `check` |
| `.scratch/` | The MVP spec, the issue set and the design notes |

`CONTEXT.md` is the orientation document. Read it before changing anything.

## License

MIT
