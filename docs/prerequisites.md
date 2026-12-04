# Prerequisites

Created by Dipen Patel.

Read this page before running `install.sh`. The short install needs four tools. Everything else is an add-on you can set up later.

---

## Platform Support

| Platform | Status | Credential store |
|---|---|---|
| macOS | Full support | macOS Keychain (`security`) |
| Linux (Ubuntu, Fedora, Arch) | Full support | GNOME Secret Service (`secret-tool`); without it the installer refuses to store a token |
| Windows (WSL) | Full support | Runs as Linux inside WSL |
| Windows (native, Git Bash, PowerShell) | Not supported | The hooks use `fcntl`, which exists only on POSIX systems {src:hooks/state_file_io.py:14}. Use WSL. |

The installer detects your OS automatically and uses the appropriate credential store. No manual configuration needed.

---

## For the Short Install

| Tool | Notes |
|---|---|
| Claude Code | 2.1.295 or later, signed in. See [Claude Code](#claude-code) |
| git | See [git](#git) |
| Python 3.12 or later | It must be the `python3` on your `PATH`. See [Python](#python-312-or-later) |
| A terminal | You run the installer and `claude` in it |

No service token is needed. Then clone the repo, run `./install.sh`, open a new terminal, run `claude` and type `/tg-start`. See [Setup](setup.md).

---

## The Four Tools

### git

**macOS:** Usually pre-installed. Confirm: `git --version`. If missing: `brew install git`

**Linux:** `sudo apt install git` or `sudo dnf install git`

Configure your identity on all platforms:

```bash
git config --global user.name "Your Full Name"
git config --global user.email "your.email@example.com"
```

### Claude Code

Claude Code is the CLI this system runs on.

Download: https://claude.ai/download

After installing, authenticate (see **Claude Authentication** below before running this):

```bash
claude
```

Verify: `claude --version`

Claude Code 2.1.295 or later is needed. That is the first version with the hook setting `onFailure: "block"`, which lets the PHI and secret hooks fail closed. On an older build the installer warns {src:install.sh:8} {src:install.sh:588}, and `./install.sh --strict` stops with exit 1 instead {src:install.sh:597} {src:install.sh:599}.

### Python 3.12 or later

Required for the hooks, the settings merge and the vault search pipeline (index build and retrieval). The installer checks `python3` by running it and stops early with exit 1, printing the version it found (or that no working `python3` exists), when it is older than 3.12 {src:install.sh:175} {src:install.sh:177} {src:install.sh:182}. Python must be present first. For search, the installer creates a virtual environment and installs `scripts/requirements.txt` (`chromadb`, `pyyaml`, `beautifulsoup4`, each with a lower bound and an upper bound at the next major release) {src:scripts/requirements.txt:9} {src:scripts/requirements.txt:10} {src:scripts/requirements.txt:11}. Reading epub books needs `ebooklib` (AGPL-3 licence, per the file's own header), which lives in the optional `scripts/requirements-epub.txt` {src:scripts/requirements-epub.txt:5}; without it the index build skips epub files with one warning and indexes everything else {src:scripts/search/build_index.py:475} {src:scripts/search/build_index.py:478}. To add it: `<venv>/bin/pip install -r scripts/requirements-epub.txt` {src:scripts/requirements-epub.txt:3}. The context pass uses `scripts/requirements-extras.txt` (`anthropic`, `aiohttp`), also optional and never installed by `install.sh` {src:scripts/requirements-extras.txt:4} {src:scripts/requirements-extras.txt:5}. It then offers a local embedding model (`sentence-transformers` plus a one-time download of several hundred MB). The offer defaults to yes {src:install.sh:1774}. A non-interactive run skips it unless `TOLLGATE_DOWNLOAD_MODEL=1` {src:install.sh:1766} {src:install.sh:1763}, and `TOLLGATE_DOWNLOAD_MODEL=0` always skips {src:install.sh:1762}. Without the model a built-in embedder is used.

The check that matters is `python3 --version`: it must print 3.12 or newer, and the installer's own message says the same {src:install.sh:178}. Many systems ship an older `python3`, so put the Python 3.12 folder first on `PATH` before you run `./install.sh`.

**macOS:** `brew install python@3.12`, then put brew's folder first on `PATH` (`export PATH="$(brew --prefix python@3.12)/libexec/bin:$PATH"`). The Xcode Command Line Tools `python3` is often older.

**Linux (Ubuntu/Debian):** `apt install python3` may give a version older than 3.12 on older releases. Check with `python3 --version`, and if it is older, pick one:

- Ubuntu: the deadsnakes PPA (`sudo add-apt-repository ppa:deadsnakes/ppa`, then `sudo apt install python3.12 python3.12-venv`). Put a `python3` link to it first on `PATH`.
- Any distro: `pyenv install 3.12` then `pyenv shell 3.12`.
- Any distro: `uv python install 3.12`, then put the folder shown by `uv python find 3.12` first on `PATH`.

**Linux (Fedora):** `sudo dnf install python3.12`, then make sure `python3` resolves to it.

If a search environment from an earlier install runs on an older Python, the installer refuses and names the folder: delete it and re-run so it is rebuilt on 3.12 {src:install.sh:239}.

To run the test suites on a specific Python, set `TOLLGATE_PYTHON` to the path of a 3.12 `python3`: `tests/hooks/run.sh` and `tests/e2e/run.sh` put its folder first on `PATH` and print a warning when `python3` is still older than 3.12 {src:tests/hooks/run.sh:12} {src:tests/hooks/run.sh:15} {src:tests/e2e/run.sh:28} {src:tests/e2e/run.sh:31}.

Verify: `python3 --version` and `pip3 --version`

---

## Add-ons

Install these only for the parts you want.

### Package manager (to install other tools)
**macOS:**
```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```
Verify: `brew --version`

**Linux:** Your distro package manager is already available (`apt`, `dnf`, `pacman`). No setup needed.

**Windows (WSL):** Use `apt` inside WSL. No extra setup needed.

### Node.js (minimum version 18)

Needed only for services you connect with an API token in advanced setup. Jira added with `--add jira` and browser sign-in do not need it.

MCP servers run via `npx`. Node.js provides it. The installer registers the key based Atlassian, Notion and Slack servers with exact package versions (`mcp-remote@0.16.5`, `@notionhq/notion-mcp-server@2.6.1`, `@modelcontextprotocol/server-slack@2025.4.25`), so what runs with your stored keys does not change when a new release is published {src:install.sh:1645} {src:install.sh:1646} {src:install.sh:1647}. npm marks the Slack package as no longer supported. Re-running `install.sh` registers the pinned versions again.

**macOS:** `brew install node`

**Linux (Ubuntu/Debian):**
```bash
curl -fsSL https://deb.nodesource.com/setup_20.x | sudo -E bash -
sudo apt install -y nodejs
```

**Linux (Fedora):** `sudo dnf install nodejs`

**Linux (Arch):** `sudo pacman -S nodejs npm`

Verify: `node --version` and `npx --version`

### Credential store (Linux only)

Needed only if you store an API token.

On Linux, the installer uses GNOME Secret Service to store tokens securely. Install `secret-tool`:

**Ubuntu/Debian:** `sudo apt install libsecret-tools`

**Fedora:** `sudo dnf install libsecret`

**Arch:** `sudo pacman -S libsecret`

If `secret-tool` is not available, the installer refuses to store a token and prints `sudo apt install libsecret-tools`. It never writes a plain file for a secret. Install `secret-tool` first.

### VS Code (optional)

An editor. Claude Code can also run as an extension inside it.

Download: https://code.visualstudio.com

Install the Claude Code extension:

1. Open VSCode
2. Press `Cmd+Shift+X`
3. Search "Claude Code"
4. Install the Anthropic extension

### Obsidian (optional)

An app for reading the knowledge vault. The installer creates your vault folder structure. Point Obsidian at it after setup.

Download: https://obsidian.md

---

## Claude Authentication

Claude Code supports two connection methods. Choose one based on what you have access to.

### Option A: Claude.ai Account (recommended for most users)

Use this if you have a Claude Pro or Claude Team subscription.

1. Run `claude` in your terminal
2. It opens a browser and prompts you to sign in to claude.ai
3. Authorize Claude Code
4. Done. No API key needed.

Best for: individual users and teams on a Claude subscription.

### Option B: Anthropic API Key

Use this if your company has an Anthropic API account or you want usage-based billing.

1. Go to: https://console.anthropic.com
2. Sign in or create an account
3. Go to "API Keys" in the left sidebar
4. Click "Create Key"
5. Copy the key (starts with `sk-ant-`)
6. Run `claude` and choose the API key option when prompted, or set it directly:

```bash
export ANTHROPIC_API_KEY="sk-ant-your-key-here"
claude
```

Add the export to your `~/.zshrc` to persist across sessions.

Best for: enterprise accounts, developer billing, or when your company manages the Anthropic relationship.

---

## Connection Methods

These choices appear only in advanced setup (`./install.sh --advanced`). The short setup connects nothing. To add only Jira, run `./install.sh --add jira`, then `/mcp` in Claude Code to sign in.

For each service advanced setup asks how you want to connect:

**MCP / browser OAuth**: No token needed. The MCP server opens a browser on first use and handles authentication. Best when you do not have admin access to create API tokens. Available for Atlassian and Notion.

**API token**: You enter a token now. It is stored in the OS credential store (macOS Keychain or Linux Secret Service), never in any file. Best when you already have a token or want a permanent connection that does not require browser re-auth. Available for all services.

**Skip**: Leave the service unconfigured. Run `./install.sh --advanced` to add it later.

Slack requires a bot token regardless of connection method. If your company workspace restricts app creation to workspace admins, skip Slack and ask your IT team or admin to create the app and provide the token.

---

## Tokens to Collect

Only needed if you choose "API token" for a service. Advanced setup prompts you for it. Input is hidden as you type.

---

### Atlassian API Token (5 minutes)

One token covers both Jira and Confluence.

1. Go to: https://id.atlassian.com/manage-profile/security/api-tokens
2. Click "Create API token"
3. Label it "claude-code"
4. Copy the token. It is shown only once.

You also need:
- Your Atlassian base URL: `https://your-org.atlassian.net`
- Your Atlassian login email

---

### Slack Bot Token (15 to 20 minutes, optional)

Slack requires creating an app in your workspace. If your company Slack workspace restricts app creation to workspace admins, ask IT or your admin to create the app, or skip Slack for now and add it later with `./install.sh --advanced`.

If you have access to create apps:

**Create the app:**

1. Go to: https://api.slack.com/apps
2. Click "Create New App"
3. Choose "From scratch"
4. Name it (e.g. "Claude Code") and select your workspace
5. Click "Create App"

**Add OAuth scopes:**

1. Left sidebar: "OAuth and Permissions"
2. Scroll to "Bot Token Scopes"
3. Add these scopes:

| Scope | What it allows |
|---|---|
| `channels:history` | Read messages in channels |
| `channels:read` | List channels |
| `search:read` | Search messages |
| `users:read` | Look up users by name |
| `files:read` | Read file metadata |

**Install and copy token:**

1. Click "Install to Workspace"
2. Allow permissions
3. Copy the "Bot User OAuth Token" (starts with `xoxb-`)

**Get your Team ID:**

Open Slack in a browser. The team ID is in the URL: `app.slack.com/client/T01ABCD123/...`

---

### Notion Integration Token (5 minutes, optional)

Only needed if your team uses Notion.

**Admin requirement:** Creating a Notion integration token requires a workspace admin to enable developer connections first. This is a one-time workspace setting, not a per-user setting. Without it, the "New integration" button does not appear.

Admins can enable it at: https://app.notion.com/developers/connections

If your workspace does not have developer connections enabled, skip Notion and add it later with `./install.sh --advanced` once your admin enables it.

**Why a token is worth having:** An API token gives Claude persistent, stable access to Notion pages, databases, and meeting notes through the MCP server. It does not expire and does not require periodic browser re-authorization. Without a token, Claude cannot read or draft Notion content directly, and `/tg-pull-notes` cannot import meeting transcripts from Notion.

**If developer connections are enabled:**

1. Go to: https://www.notion.so/my-integrations
2. Click "New integration"
3. Name it and select your workspace
4. Enable: Read content, Update content, Insert content
5. Copy the "Internal Integration Secret" (starts with `secret_`)

After setup: share specific Notion pages with your integration. Open a page in Notion, click `...`, select "Add connections", and choose your integration. Claude can only read pages you have explicitly shared.

**If you do not have a token yet:** Choose "skip" when the installer asks about Notion. Run `./install.sh --advanced` to add it later once your admin enables the developer connections setting.

---

## Connecting MCP Servers

MCP servers give Claude Code live access to Jira, Slack, and Notion. This is an add-on.

### How to connect

1. Run `claude mcp list` in a terminal to see the registered servers.
2. In Claude Code, run `/mcp` and sign in to each server that asks.

### The Atlassian server uses OAuth

The Atlassian server opens a browser window to authorize access to your Atlassian account on first connect. Complete the OAuth flow and the connection persists.

### Verify a server is working

In Claude Code, type `@jira` or `@slack`. If the server is connected, tool autocomplete appears. If nothing shows, check the troubleshooting steps below.

### Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Server shows error on connect | Token not stored yet | Run `./install.sh --advanced` to add the token |
| `npx not found` error | Node.js not installed | `brew install node` |
| Atlassian OAuth loop | Session expired | Disconnect and reconnect the server |
| Slack server connects but returns no data | Missing OAuth scope | Add the missing scope in api.slack.com/apps and reinstall |

---

## Checklist Before Running install.sh

**For the short install:**
- [ ] Claude Code 2.1.295 or later installed and signed in (Option A or B above)
- [ ] git installed
- [ ] Python 3.12 or later (`python3 --version`)
- [ ] A terminal

**Add-ons (only if you want them):**
- [ ] Node.js 18 or higher, for API token services
- [ ] VS Code with the Claude Code extension
- [ ] Obsidian

**Tokens (advanced setup, API token method only):**
- [ ] Atlassian API token copied
- [ ] Atlassian base URL noted (e.g. `https://your-org.atlassian.net`)
- [ ] Atlassian login email ready
- [ ] Slack Bot token copied (optional, starts with `xoxb-`)
- [ ] Slack Team ID copied (optional, starts with `T`)
- [ ] Notion token copied (optional, starts with `secret_`). Requires workspace admin to enable developer connections at https://app.notion.com/developers/connections first.

Once this checklist is complete:

```bash
./install.sh
```

After the installer finishes, open a new terminal, run `claude` and type `/tg-start`.
