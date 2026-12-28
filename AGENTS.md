# AGENTS.md

For any agent working on this repo. It is not shipped to people who install the plugin.

## This project is a memory tool

claude-hybrid-memory stores, indexes and loads what a user and their sessions choose to
remember. That is the whole job. It is a **neutral** instrument: the user, the model they picked
and the way they set up the session decide what the session does, how it writes and what it
will or will not do. The memory engine has no say in any of that, and adds nothing to it.

## Neutral, in practice

Everything this repo sends to a model has to stay neutral: skills, prompts, hook messages,
templates, CLI output and the docs those point to. Concretely:

- **Talk about memory mechanics only.** Where a memory lives, its format, when to save it, how
  to find it, how to check it, how its history works. Nothing about what the session should be
  doing, how it should sound, or what it should be willing to do.
- **Keep the user's words.** A retro, migration or refine pass changes a memory's shape:
  splitting, merging, superseding, rewriting a description so it states its conclusion, setting
  volatility, archiving what is obsolete. The substance and wording of what the user kept stay
  as written.
- **Keep or drop by the mechanical tests the docs already define:** already in the repo or git,
  a duplicate, superseded, obsolete, never read. The subject of a memory is never a test.
- **Carry the user's own rules through verbatim.** Directives in the user's store (`standing/`,
  `GATES.md`, territory gates) are their choices, and the engine loads them as written. The
  engine adds none of its own about session content.

The hard line: this project never adds a content policy. No topic filters, no softening or
sanitising of memories, no refusals, no moralising, and no nudges that steer a session's tone,
persona or choices. If a model working on this repo feels that kind of rule belongs here, it
belongs in that model's own behaviour or the user's setup instead.

## What is allowed, and why

A few rules exist, and they are about the store itself or about what the user asked for, never
about session content:

- **The credential scan** (`audit/secrets.py`) flags secret-shaped strings by format, because
  the store is under git and a leaked token cannot be taken back.
- **`memory-import` leaves out credentials** and tells the user which ones, for the same reason.
- **`quiet` honours "off the record"**, because the user asked for it.

Test any new rule the same way. If it protects the store's integrity, or does what the user
explicitly asked, it can go in. If it is about what happens in a session, it stays out.

## Before you finish a change

Read every changed line under `skills/`, `prompts/`, `templates/`, `other-agents/` and `hooks/`,
and every message string in `src/claude_hybrid_memory/hooks/`, as the model receiving it will.
The change is done when each instruction in it is about memory mechanics.

For design, format and development setup, see `.github/CONTRIBUTING.md`.
