# Usage & cost notes

## The cost model

Two levers cut token cost in Claude Code, and this setup uses both. They are
independent, so they stack.

1. **Cheaper models for delegated work.** `rules/MODELS.md` tells Claude which
   work to hand out of the main session, and which model to give it. The main
   thread (often the priciest model, re-sent every turn) stays small.

   | Model | Work |
   |---|---|
   | Opus | Planning, writing code, validating |
   | Sonnet | Exploring, a first look over finished work, mechanical edits and chores |

2. **Shell-output compression (rtk).** [rtk](https://github.com/rtk-ai/rtk) is a
   CLI proxy that understands 100+ dev commands and strips the noise from their
   output (spinners, green "ok" lines, giant trees) before it reaches the
   context. `rtk init -g` installs a hook that rewrites Bash commands to their
   rtk equivalents, so every command and every subagent benefits with no
   per-command effort.

## When delegation pays off

The rules say to hand work out when it takes more than a few tool calls. A
smaller step is cheaper done in place than explained to an agent that starts
cold. They name no fixed specialist agents: Anthropic's
[Unhobbling Agent Harnesses](https://claude.dev/blog/unhobbling-agent-harnesses)
found that fixed roles and mandatory delegation raised cost rather than lowering
it.

The rules are guidance Claude reads, not a setting that enforces anything. You
can always ask directly: "have a Sonnet subagent find the callers of `foo`".

## Recommended main-model posture

The installer sets `"model": "opusplan"` in `~/.claude/settings.json`:

- **Plan mode → Opus.** Hard reasoning (architecture, tricky debugging) runs on
  the strongest model, but only while you're planning.
- **Everything else → Sonnet.** Routine execution runs on Sonnet.

The Claude Code CLI and the desktop app share this settings file. A model picked
for a session (with `/model` or in the app) overrides it for that session. If
work looks shallow, raise the effort level before adding instructions.

## What covers what

| Need | Use |
|---|---|
| Plan a change | plan mode (Opus via `opusplan`) and the built-in Plan agent |
| Locate code | search directly, or a Sonnet subagent for a wide search |
| Trace callers / impact in a large repo | codegraph, if installed (`just mac-install-codegraph`, then `codegraph init --local-only`) |
| Mechanical edits across files | a Sonnet subagent |
| Review a diff | `/code-review` |
| Full security audit of a codebase | security-audit skill ("security audit this codebase"); token-heavy, run deliberately |
| Keep code lazy/minimal | ponytail (active globally) |
| Cut shell-output tokens | rtk (transparent Bash hook) |
| Check your own prompts and skills for outdated patterns | `/doctor prompt-audit` |
