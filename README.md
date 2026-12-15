<div align="center">

<a href="https://sketch.frappe.io">
    <img src="sketch/public/images/sketch-logo.svg" height="80" alt="Frappe Sketch Logo">
</a>

<h1>Frappe Sketch</h1>

**The open-source design tool for the agent era**

<a href="https://sketch.frappe.io">
    <picture>
        <source media="(prefers-color-scheme: dark)" srcset=".github/images/open-sketch-white.png">
        <img src=".github/images/open-sketch-black.png" alt="Open Sketch" height="28" />
    </picture>
</a>

<div>
    <picture>
        <source media="(prefers-color-scheme: dark)" srcset=".github/images/hero-dark.webp">
        <img width="1402" alt="Frappe Sketch: the public feed of prototypes, opening on a deals board, a mail inbox and a help desk" src=".github/images/hero-light.webp">
    </picture>
</div>

[Connect an agent](#connect-your-agent)
</div>

## Frappe Sketch

Sketch is a design tool for the AI agents you already use. You connect Claude Code, Codex, Cursor or any other agent over MCP and ask it for a screen. The agent writes a high-fidelity prototype with real [frappe-ui](https://github.com/frappe/frappe-ui) components and design tokens, and it renders live in your browser. Not a mock, not an image.

Sketch has no editor and no agent panel of its own. It gives your agent somewhere to write and something to render, and gives you a place to compare options, leave comments and share the result. No caps on MCP calls: your agent can read, write and check as often as it needs.

### Key Features

<br>

**Live prototypes**<br>
Real frappe-ui components and tokens, rendered in the browser and reloaded on every write your agent makes.

<div align="center">
<picture>
    <source media="(prefers-color-scheme: dark)" srcset="sketch/public/images/features/live-dark.webp">
    <img alt="A live prototype of a sales pipeline" src="sketch/public/images/features/live-light.webp">
</picture>
</div>

<br>

**Variants and canvas**<br>
Ask for several options of one component, branch more from the one you like, and see the whole tree side by side on a canvas.

<div align="center">
<picture>
    <source media="(prefers-color-scheme: dark)" srcset="sketch/public/images/features/canvas-dark.webp">
    <img alt="A tree of deal card options on the canvas, with Compact and Owner first branching into more options" src="sketch/public/images/features/canvas-light.webp">
</picture>
</div>

<br>

**States**<br>
Your agent draws a component's Loading, Empty and Error states side by side on the canvas, and a page-wide state switches from the Demo pill, without asking again.

<div align="center">
<picture>
    <source media="(prefers-color-scheme: dark)" srcset="sketch/public/images/features/states-dark.webp">
    <img alt="A component's Default, Loading, Empty and Error states side by side on the canvas" src="sketch/public/images/features/states-light.webp">
</picture>
</div>

<br>

**Personas**<br>
Ask for each person who uses your app — an admin, an agent, a customer — and switch between their views from the Demo pill.

<div align="center">
<picture>
    <source media="(prefers-color-scheme: dark)" srcset="sketch/public/images/features/personas-dark.webp">
    <img alt="The Demo pill open on a help desk, with its Role row switching the page between an agent and a customer" src="sketch/public/images/features/personas-light.webp">
</picture>
</div>

<br>

**Comments**<br>
Pin a comment anywhere on the live page, reply, @mention people and resolve the thread.

<div align="center">
<picture>
    <source media="(prefers-color-scheme: dark)" srcset="sketch/public/images/features/comments-dark.webp">
    <img alt="Comment pins and an open thread on a prototype" src="sketch/public/images/features/comments-light.webp">
</picture>
</div>

<br>

**Notes and tweaks**<br>
Leave notes on elements for your agent, or select one with the Tweak tool and change its spacing, colours and radius in place, then copy it all as one prompt.

<p align="center">
<picture>
    <source media="(prefers-color-scheme: dark)" srcset="sketch/public/images/features/notes-dark.webp">
    <img width="49%" alt="Note mode: three note pins on a deal board, one open with text for the agent" src="sketch/public/images/features/notes-light.webp">
</picture>
<picture>
    <source media="(prefers-color-scheme: dark)" srcset="sketch/public/images/features/tweak-dark.webp">
    <img width="49%" alt="The Tweak tool: a deal card selected with its padding, fill and border changed" src="sketch/public/images/features/tweak-light.webp">
</picture>
</p>

<br>

**Sharing**<br>
Invite editors by GitHub username, or turn on a public link that anyone can open read-only, without Sketch chrome.

<div align="center">
<picture>
    <source media="(prefers-color-scheme: dark)" srcset="sketch/public/images/features/share-dark.webp">
    <img alt="The Share dialog" src="sketch/public/images/features/share-light.webp">
</picture>
</div>

<br>

**Version history**<br>
Every commit keeps the prompt that produced it. Restore any earlier version; a restore is recorded as a new version.

<div align="center">
<picture>
    <source media="(prefers-color-scheme: dark)" srcset="sketch/public/images/features/history-dark.webp">
    <img alt="The version history dialog" src="sketch/public/images/features/history-light.webp">
</picture>
</div>

<br>

**Guided start**<br>
Start a prototype by answering four short questions, or just describe it. Sketch writes the brief and you paste it into your agent.

<div align="center">
<picture>
    <source media="(prefers-color-scheme: dark)" srcset=".github/images/new-prototype-dark.webp">
    <img alt="The New prototype dialog" src=".github/images/new-prototype-light.webp">
</picture>
</div>

<br>

**Public feed**<br>
Browse every public prototype on the site, newest first, each with a preview picture, as in the screenshot at the top.

<br>

**Hosted Check**<br>
When your agent has no access to your browser, a hosted check returns compile errors, console errors and screenshots of the routes it asks for.

There is no backend inside a prototype. Data lives in plain `ref`s in the files, so a prototype is a self-contained tree that renders anywhere.

### How it works

1. You sign in with GitHub. The same button creates your account.
2. Settings holds a setup prompt with your token in it. Paste it into your agent.
3. The agent writes Vue files into a prototype: `src/pages`, `src/components`, `src/App.vue`, `src/router.ts`.
4. The agent checks rendering and interactions in your browser, or with the hosted `check`.
5. `commit` records a version, with the prompt that produced it. Gallery previews refresh in the background.

### Under the Hood

- [Frappe Framework](https://github.com/frappe/frappe): A full-stack web application framework.
- [Frappe UI](https://github.com/frappe/frappe-ui): A Vue-based UI library, to provide a modern user interface.
- [Model Context Protocol](https://modelcontextprotocol.io): The `/mcp` endpoint your agent connects to.

## Getting Started

### Hosted

Sign in with GitHub at [sketch.frappe.io](https://sketch.frappe.io), then connect your agent.

<a href="https://sketch.frappe.io">
    <picture>
        <source media="(prefers-color-scheme: dark)" srcset=".github/images/open-sketch-white.png">
        <img src=".github/images/open-sketch-black.png" alt="Open Sketch" height="28" />
    </picture>
</a>

### Connect your agent

One command for Claude Code:

```bash
claude mcp add --transport http --scope user sketch \
  https://sketch.frappe.io/mcp \
  --header "Authorization: Bearer <your-token>"
```

`--scope user` is not optional. Without it, Claude Code binds Sketch to one directory.

Copy your token from Settings. For other agents, the setup prompt in Settings carries your token and tells the agent how to add Sketch to its own config. The top-level config key is the usual failure: VS Code uses `servers`, OpenCode uses `mcp`, Codex uses `mcp_servers`, everybody else uses `mcpServers`.

There is no cap on MCP calls: read, write and check as often as you need. The hosted `check` runs one at a time per account, and each prototype has size limits on files and total size.

claude.ai custom connectors cannot work yet. The dialog takes a URL only and sends no `Authorization` header.

### Set up locally with your agent

Paste this prompt into Claude Code, Codex, Cursor or any coding agent, and it sets up Sketch on your machine and connects itself to it.

```text
Set up Frappe Sketch (https://github.com/netchampfaris/sketch) on this machine for local use,
then connect yourself to it over MCP. Run each step, check it worked, and stop and tell me if one fails.

1. Prerequisites. Sketch needs Frappe 17, which runs on Python 3.14, Node 24 or later with Yarn 1,
   MariaDB and Redis. Install whatever is missing, following the Frappe install guide for this OS:
   https://docs.frappe.io/framework/user/en/installation
   Install the bench CLI (`pipx install frappe-bench`). Ask me for the MariaDB root password if you need it.
2. Make a bench on Frappe 17 (the develop branch) and step into it:
     bench init sketch-bench --frappe-branch develop --python python3.14
     cd sketch-bench
3. Get the app. This installs its packages and runs `yarn build`, which builds the Sketch app and
   one Runtime per frappe-ui version in runtime/versions (runtime/build-all.sh):
     bench get-app https://github.com/netchampfaris/sketch --branch main
   If the build step failed, fix the cause and run `bench build --app sketch`.
4. Make a site and install Sketch on it:
     bench new-site sketch.localhost --admin-password admin
     bench --site sketch.localhost install-app sketch
     bench use sketch.localhost
5. Make me a user:
     bench --site sketch.localhost add-user <my email> --first-name <my name> --password <a password> --add-role "Sketch User"
6. Start it with `bench start` and leave it running. Sketch is at http://sketch.localhost:8000
   (if that name does not resolve, run `bench --site sketch.localhost add-to-hosts`).
7. Sign me in. Sketch's /login offers GitHub only, and GitHub sign-in stays off until a GitHub OAuth app
   is set up (see Self-hosting), so open it signed in from the bench:
     bench --site sketch.localhost browse --user <my email>
   Ask me to open Settings > Agents and paste you my token. Then add Sketch as an MCP server named "sketch",
   over streamable HTTP, at http://sketch.localhost:8000/mcp, with the header `Authorization: Bearer <token>`.
   In Claude Code that is:
     claude mcp add --transport http --scope user sketch http://sketch.localhost:8000/mcp --header "Authorization: Bearer <token>"
   For any other client, merge the entry into its own MCP config without overwriting it.
8. Restart if your client reads its config only at start, call the Sketch tool that lists my prototypes,
   and tell me what it returned.

Optional: the hosted `check` tool and gallery previews need checkd, a small Node service on 127.0.0.1:8010
that drives a browser. From apps/sketch/checkd: `npm ci`, `npx playwright install chromium`, `node checkd.mjs`.
Skip it if you can open pages in my browser.
```

### Self-hosting

```bash
cd $PATH_TO_YOUR_BENCH
bench get-app https://github.com/netchampfaris/sketch --branch main
bench install-app sketch
```

Sketch needs Frappe 17 (`>=17.0.0-dev,<18.0.0`) and Python 3.14 or later.

People sign in with GitHub. Install creates a disabled GitHub Social Login Key: put your GitHub OAuth App's client id and secret in it and enable it. Until then Administrator signs in with a password; once the key is enabled, password and email-link login turn off.

The check step needs a browser. `checkd` is a small Node service that drives it; `checkd/sketch-checkd.service` is the systemd unit.

## The tool surface

Twenty tools. Except for `get_skill`, `list_prototypes`, `list_runtimes` and `create_prototype`, each tool takes the `prototype` slug.

<details>
<summary>All twenty tools</summary>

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

When using the hosted fallback for mobile detail pages, call `check` with `routes: ["/items/42"]`, `viewport: {"width": 390, "height": 844}`, `full_page: true`, and `screenshot: true`. The report lists visited routes. Each screenshot carries its route and capture size. Gallery thumbnails retain their desktop size.

`upload_asset` takes a module path such as `src/assets/logo.js`, `mime_type`, and `data_base64`. It accepts PNG, JPEG, GIF, WebP, and SVG images up to 512,000 decoded bytes. Import the module's default export and bind it to an image's `src`. The image stays inside the prototype and renders without external requests. Normal file and tree quotas apply to the generated module.

`edit_files` takes an `edits` array containing `path`, `old_string`, and `new_string`. Edits run in order. Repeated paths use the preceding edit's result. A missing or ambiguous match rejects the batch before files change.

Use `list_runtimes` to find installed versions. Call `set_runtime` with the prototype slug and an exact `version`. The result includes `previous_pin` so you can switch back. Open owner viewers reload, and thumbnails become stale. Source files and URLs remain unchanged. Verify compatibility in your browser after switching, or use `check` if browser access is unavailable. Previews refresh in the background.

Tool arguments are validated against their published schemas. Commit summaries allow 140 characters. The user's prompt remains unchanged.

`/mcp` speaks streamable HTTP, POST only, and answers both the 2025-06-18 and 2026-07-28 protocol revisions. Every failure is JSON that names the fix.

</details>

## Getting Started (Development)

```bash
yarn install          # installs frontend/ too
yarn dev              # vite, the SPA
yarn build            # the SPA, then every changed Runtime
yarn build:runtime    # every changed Runtime alone
yarn runtime:add      # add a Runtime for frappe-ui `latest`
bench --site <test-site> run-tests --app sketch
```

Run the test suite on a test site only. It creates and drops users and prototypes.

`pre-commit` handles formatting: ruff, eslint, prettier, pyupgrade.

```bash
cd apps/sketch && pre-commit install
```

### Layout

| Path | What lives there |
| --- | --- |
| `sketch/mcp/` | The `/mcp` endpoint: JSON-RPC transport, the tool surface, the error contract |
| `sketch/` | The Frappe app: doctypes, auth, the prototype file store, the viewer |
| `sketch/skill/` | The frappe-ui skill `get_skill` serves |
| `sketch/recipes/` | Starter trees a new prototype is created from |
| `frontend/` | The Sketch SPA. Vue 3, vite, frappe-ui |
| `runtime/` | The shared browser bundle a Prototype renders with. One per frappe-ui version |
| `checkd/` | The Node service behind `check` |
| `.scratch/` | The MVP spec, the issue set and the design notes |

[`CONTEXT.md`](CONTEXT.md) is the orientation document. Read it before changing anything.

<h2></h2>

### Links

- [Sketch](https://sketch.frappe.io)
- [Frappe UI](https://github.com/frappe/frappe-ui)

### License

MIT

<br>
<br>
<div align="center">
	<a href="https://frappe.io" target="_blank">
		<picture>
			<source media="(prefers-color-scheme: dark)" srcset="https://frappe.io/files/Frappe-white.png">
			<img src="https://frappe.io/files/Frappe-black.png" alt="Frappe Technologies" height="28"/>
		</picture>
	</a>
</div>
