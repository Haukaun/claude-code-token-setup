# Usage & cost notes

## The cost model

Two levers cut token cost in Claude Code, and this setup uses both. They are
independent, so they stack.

1. **Cheap subagents for narrow work.** Two subagents pin `model: haiku` in
   their frontmatter and return a compact receipt instead of file contents, so
   your main thread (the priciest model, re-sent every turn) stays small.

   | Agent | Model | Worth delegating when |
   |---|---|---|
   | `cavecrew-investigator` | haiku | A lookup needs several searches and only the locations matter |
   | `cavecrew-builder` | haiku | A 1-2 file edit is fully specified and needs no judgment |

2. **Shell-output compression (rtk).** [rtk](https://github.com/rtk-ai/rtk) is a
   CLI proxy that understands 100+ dev commands and strips the noise from their
   output (spinners, green "ok" lines, giant trees) before it reaches the
   context. `rtk init -g` installs a hook that rewrites Bash commands to their
   rtk equivalents, so every command and every subagent benefits with no
   per-command effort.

## Delegation is optional

Claude decides on its own when a subagent is worth it, based on each agent's
`description`. Nothing forces delegation: Anthropic's
[Unhobbling Agent Harnesses](https://claude.dev/blog/unhobbling-agent-harnesses)
found that mandatory delegation and fixed specialist roles raised cost rather
than lowering it. The descriptions therefore say *when* delegating pays off, not
that it must happen.

You can still ask for an agent by name: "use cavecrew-investigator to find the
callers of `foo`", "have cavecrew-builder fix the off-by-one in `bar.ts`".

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
| Locate code | `cavecrew-investigator`, or search directly |
| Trace callers / impact in a large repo | codegraph, if installed (`just mac-install-codegraph`, then `codegraph init --local-only`) |
| Small mechanical edit | `cavecrew-builder` |
| Review a diff | `/code-review` |
| Full security audit of a codebase | security-audit skill ("security audit this codebase"); token-heavy, run deliberately |
| Keep code lazy/minimal | ponytail (active globally) |
| Cut shell-output tokens | rtk (transparent Bash hook) |
| Find or build a skill | find-skills / skill-creator |
| Check your own prompts and skills for outdated patterns | `/doctor prompt-audit` |
