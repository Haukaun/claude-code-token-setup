# Handing work out, and choosing its model

The main session runs on the model the user picked, often the strongest and most costly one. Spend it on judgment and hand the rest out: do not do work in the main session that a cheaper model does as well. This file is the user asking for that delegation; it does not wait for a request in each conversation.

When you start a subagent or a separate session, set its model by the kind of work:

- **Opus** (5.6, `claude-opus-5-6`): writes the plan, writes the code and validates the result. The last check before a merge stays in the main session, and so does work that touches security, payments or production.
- **Sonnet** (5.6, `claude-sonnet-5-6`): exploring (reading and searching without changing anything), a first look over finished work, and mechanical work such as copy edits, renames, status documents, and build and release chores (bumping a version, running a build or the tests and reporting what came out).

Do not use Fable or Haiku unless the user asks: since 21 Dec 2026 the user is trying out the 5.6 models, which only Opus and Sonnet have.

Hand a piece of work out when it takes more than a few tool calls. A step that takes only a few is cheaper done where you are than explained to an agent that starts cold.

When the kind of work is unclear, take Opus. Leave the model of a session or agent that is already running as it is.

A long session costs more on every turn, because each turn reads its history again. When the next piece of work does not need that history, tell the user that a fresh session would be cheaper.
