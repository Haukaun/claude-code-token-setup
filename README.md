# claude-code-token-setup

A batteries-included, token-efficient [Claude Code](https://claude.com/claude-code) setup — the Claude Code counterpart of [`opencode-token-setup`](https://github.com/Haukaun/opencode-token-setup). Clone it and one command reproduces the whole thing on a fresh machine: plugins, skills, rtk, hooks, and model rules.

The core idea: keep the main thread small. Model rules tell Claude which work to hand to a cheaper model, and rtk shrinks shell output before it reaches the context. The setup follows Anthropic's [Unhobbling Agent Harnesses](https://claude.dev/blog/unhobbling-agent-harnesses) guidance: no fixed subagent roles, no prompt boosters or scripted process.

## What's included

**Plugin** (installed from its marketplace via `claude plugin`; its hooks, commands, and skills come bundled):

- [ponytail](https://github.com/DietrichGebert/ponytail) — lazy-code discipline (YAGNI, stdlib-first) and short replies.

Earlier versions also installed **superpowers** and **caveman**. superpowers was dropped because its session-start text relies on what Anthropic's unhobbling guidance calls anti-patterns: boosters ("EXTREMELY_IMPORTANT", "MUST"), mandatory process (brainstorm first, TDD) and verification rituals. caveman was dropped because it overlapped ponytail (both inject reply-style text on every prompt) and shipped duplicate `caveman:cavecrew-*` agents. To remove them from a machine that has them: `claude plugin uninstall superpowers` and `claude plugin uninstall caveman` (or `just mac-uninstall-plugins`, which removes all plugins).

**Skills** — installed via the [`npx skills`](https://github.com/vercel-labs/skills) CLI into `~/.claude/skills`:

- [security-audit](https://github.com/cloudflare/security-audit-skill) — Cloudflare's multi-phase security audit: maps the codebase, hunts with isolated subagents, has fresh agents try to disprove each finding, and writes `REPORT.md` + `findings.json`. Loads only when you ask for an audit; a full run is token-heavy, so use it deliberately.

> **Where the skills show up:** these are Claude Code skills, so they load in the `claude` CLI and in the desktop app's **Code** tab only. They do **not** appear in the app's **Chat** tab or in the Skills list of your claude.ai settings; those are account skills, managed separately. In Claude Code, a skill loads on its own when your request matches its description (e.g. "run a security audit on this repo"), or you can call it directly by typing `/` and its name (e.g. `/security-audit`).

Earlier versions also installed the **find-skills**, **skill-creator** and **frontend-ui-engineering** skills and the **cavecrew** subagents (pinned to Haiku). They were dropped because they went unused while their descriptions loaded into every session. `just mac-update` removes the agents. It leaves the skills alone, in case you use them; delete their folders in `~/.claude/skills` if you don't.

**rtk** — [rtk-ai/rtk](https://github.com/rtk-ai/rtk), the Rust "token killer": a CLI proxy that compresses shell-command output (60–90% less noise) before it reaches the context. `rtk init -g` installs a transparent hook that rewrites Bash commands automatically.

**Hooks & settings** — merged into `~/.claude/settings.json` (non-clobbering):

- a **security guard** `PreToolUse` hook (`scripts/security_guard.py`, installed to `~/.claude/hooks/`) that inspects every Bash command and **blocks catastrophic ones** (`rm -rf /`, fork bombs, disk wipes, reverse shells, history wiping, printing `.env` files, committing secrets) while **forcing a confirm on risky-but-legit ones** (`curl … | sh`, `git push --force`, `git reset --hard`, `sudo`, reading credential files);
- `"model": "opusplan"` — **Opus while in plan mode, Sonnet for execution**. Since the CLI and desktop app share this file, the model setting applies to both.

(rtk manages its own hook via `rtk init -g`.)

**Model rules** — `rules/MODELS.md`, copied to `~/.claude/MODELS.md` and imported from `~/.claude/CLAUDE.md` with one `@MODELS.md` line (the rest of that file is left alone). It tells Claude to hand work out of the main session instead of doing everything on the costliest model, and which model to pick when it does: **Opus** plans, writes the code and validates, **Sonnet** explores, takes a first look and makes the mechanical changes. Fable and Haiku are left out unless you ask for them, because the rules currently target the 5.6 models. It also has Claude say so when a long session has grown costly and a fresh one would be cheaper. It is guidance Claude reads, not a setting that enforces anything, and it does not change the main session's model: that is still `opusplan` or whatever you pick. Edit `~/.claude/MODELS.md` to change the tiers; an update overwrites it with this repo's version.

Planning agents are intentionally **not** shipped: plan mode (Opus via `opusplan`) and Claude Code's built-in Plan agent cover them.

## Prerequisites

- [Claude Code](https://claude.com/claude-code) (the `claude` CLI on `PATH`)
- [`just`](https://just.systems) — `brew install just` / `winget install Casey.Just`
- [`uv`](https://astral.sh/uv) — Windows only: runs the settings-merge script
- Node / `npx` — for the `npx skills` CLI (security-audit)
- [`rtk`](https://github.com/rtk-ai/rtk) — `brew install rtk` (the `mac-install-rtk` recipe does this for you)
- `python3` — for the settings-hook merge (standard on macOS/Linux)

## Install

```sh
git clone <this-repo>
cd claude-code-token-setup

# macOS / Linux
just mac-install-all

# Windows (PowerShell)
just win-install-all
```

Restart Claude Code afterward to load the new plugins, skills, hooks, and rules.

Install piece by piece if you prefer:

```sh
just mac-install-plugins    # ponytail
just mac-install-skills     # security-audit (npx skills)
just mac-install-rtk        # rtk binary + transparent Bash-rewrite hook
just mac-install-hooks      # security guard + opusplan model (idempotent, non-clobbering)
just mac-install-rules      # model choice for delegated work → ~/.claude/MODELS.md + one import line in CLAUDE.md
```

`just --list` shows every recipe (each has a `win-` twin).

## Update

Re-running `install-all` does not update plugins that are already installed, so use the update recipe:

```sh
git pull                     # new rules, hooks and recipes from this repo
just mac-update              # Windows: just win-update
```

It refreshes the plugin marketplaces and updates ponytail, re-installs the security-audit skill from its repo, upgrades rtk (Homebrew, the install script, or on Windows the latest release zip / `cargo install --force`), re-copies the security guard and `MODELS.md`, and removes the old cavecrew agents. Restart Claude Code afterward.

Nothing is pinned to a version, so an update pulls whatever each upstream project has released, untested against this setup.

## Optional: codegraph

[codegraph](https://github.com/colbymchenry/codegraph) (MIT) builds a local code graph (symbols, callers, callees, impact) in SQLite and gives Claude Code MCP tools to query it. It can answer "what calls this" and "what breaks if I change this" in one call where grep takes several. It is **not** part of `install-all`: for small repos, grep does the same job with nothing to keep running.

```sh
just mac-install-codegraph       # Windows: just win-install-codegraph
cd ~/code/some-large-repo
codegraph init --local-only      # builds .codegraph/ and keeps it out of git
```

The recipe installs the npm package `@colbymchenry/codegraph`, turns its anonymous telemetry off, and wires it into Claude Code only (`--target=claude`). That adds an MCP entry, a small marked section in `~/.claude/CLAUDE.md`, and an auto-allow rule for `mcp__codegraph__*`. It skips codegraph's optional per-prompt hook. A file watcher keeps each index up to date. Update with `codegraph upgrade`.

`just mac-uninstall-codegraph` reverses it (config and CLI). Each project's `.codegraph/` stays; remove it with `codegraph uninit` in that repo. `mac-uninstall-all` does not touch codegraph.

The project reports 62% fewer tokens and 88% fewer tool calls on architecture questions in seven large open-source repos. Those are its own numbers, and its savings varied from 13% to 78% by repo.

## Uninstall

```sh
just mac-uninstall-all       # removes everything this repo installed
```

`mac-uninstall-all` reverses the whole setup and tidies up after it:

- **agents / skills** — removes the `npx skills` dirs and the cavecrew agent files (including the skills and agents only earlier versions installed), then prunes the now-empty `~/.claude/{agents,skills,hooks}` dirs.
- **plugins** — uninstalls ponytail + its marketplace (plus superpowers, caveman, i-have-adhd and claude-hud, which earlier versions installed), and clears ponytail's and caveman's leftover state files.
- **graphify (legacy)** — earlier versions of this setup installed graphify; the uninstall still runs `graphify uninstall` if it is present.
- **rtk** — removes the hook, the binary (if brew-managed), and rtk's config (`~/.config/rtk`).
- **settings** — strips only *this repo's* hooks (matched by the `security_guard` marker, plus the legacy `graphify-out` hint hook) and reverts `model` only if it's still `opusplan`; everything else in `settings.json` is left untouched.
- **model rules** — removes `~/.claude/MODELS.md` and the `@MODELS.md` line from `~/.claude/CLAUDE.md`; the rest of that file stays, and it is deleted only if that line was all it held.

It deliberately does **not** touch things it didn't create — your `~/.claude/cache/`, other plugins' caches, or any Obsidian vault. Any per-project `graphify-out/` folder left from the old graphify setup also stays in place; delete it by hand.

## Security guard

The `PreToolUse` hook (`scripts/security_guard.py`) is a **seatbelt for the Bash tool** — it runs before every command Claude Code tries to execute and returns one of:

- **deny** (hard block):
  - `rm -rf` or `find … -delete` on `/`, your home folder, its main folders (`~/Documents`, `~/Library`, …) or system dirs; `diskutil erase…`, `dd`/`mkfs` on raw devices, `shred`.
  - fork bombs, reverse shells (`/dev/tcp`, `nc -e`), recursive `chmod 777 /`, shell-history wiping.
  - commits that would add a secret: AWS, Google, GitHub, Slack, Anthropic, OpenAI, Stripe and Supabase keys, private keys, and quoted passwords or tokens. Files staged by a `git add` in the same command are scanned too.
  - commands that would print a `.env` file: `cat`/`sed`/`grep` on it, a recursive `grep` over a folder that holds one, or inline code (`node -e`, `python -c`, heredocs) that opens it. `.env.example`, `--env-file .env`, `set -a; . ./.env; set +a` and `grep --exclude='.env*'` pass.
- **ask** (force a confirm): downloaded scripts run in a shell (`curl … | sh`, `bash <(curl …)`), `git push --force` or `+branch`, `git reset --hard`, `git clean -f`, `sudo`, copying a `.env` file, reading credential files (`~/.ssh/id_*`, `~/.aws/credentials`, …), writing shell rc / Claude settings, `kill -9 -1`, and `rm -rf *` / `.`.
- **pass**: everything else flows through normal permission handling.

Dangerous words in text that is only searched for, printed or stored (`grep sudo README.md`, a commit message) don't trigger it.

The guard covers only the Bash tool. To keep Claude's Read tool out of `.env` files as well, add this to `~/.claude/settings.json` (the installer doesn't):

```json
{ "permissions": { "deny": ["Read(//**/.env)", "Read(//**/.env.local)", "Read(//**/.env.production)"] } }
```

Its real value is protecting you **even in auto-accept mode and inside subagents**, where the usual permission prompt is relaxed.

**Honest limits:** it matches command *text*, so obfuscation (base64, variables, aliases) or a script file that reads `.env` itself can slip past — it's an accident-stopper, not a defense against a determined adversary. It **fails open** (any parse error → allow) so a bug never bricks your shell, and it only covers the Bash tool. Tune the `DENY_PATTERNS` / `ASK_PATTERNS` lists in the script to taste, then run `python3 scripts/test_security_guard.py`.

## Obsidian (manual)

Connecting Claude Code to an [Obsidian](https://obsidian.md) vault is **not automated** — the vault path (and, for the REST route, an API key) are machine-specific, so wire it up yourself with an MCP server. Two options:

**A. Filesystem MCP over the vault** (simplest — no Obsidian plugin needed). Point a filesystem MCP server at your vault folder so Claude can read/write notes as `.md` files:

```jsonc
// ~/.claude.json (or project .mcp.json) — under "mcpServers"
"obsidian": {
  "command": "npx",
  "args": ["-y", "@modelcontextprotocol/server-filesystem", "<YOUR_VAULT_PATH>"]
}
```

**B. Local REST API MCP** (Obsidian-aware — search, backlinks, live edits). Install Obsidian's **Local REST API** community plugin, copy its API key, then add an obsidian MCP server:

```jsonc
"obsidian": {
  "command": "npx",
  "args": ["-y", "obsidian-mcp-server"],
  "env": { "OBSIDIAN_API_KEY": "<YOUR_API_KEY>", "OBSIDIAN_BASE_URL": "https://127.0.0.1:27124" }
}
```

Replace the placeholders and restart Claude Code. Because the memory system uses `[[wikilinks]]`, notes written into the vault show up in Obsidian's own graph view.

## Usage & cost model

See [`docs/usage.md`](docs/usage.md). Short version: rtk shrinks command output, and the model rules send work that doesn't need the strongest model to a cheaper one.
