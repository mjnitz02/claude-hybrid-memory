# Docs

Start with the [main README](../README.md) for the quick start.

## Using it

| Doc | What it covers |
|---|---|
| [overview.md](overview.md) | Why it exists, how the store is laid out, and the two rules behind every decision |
| [commands.md](commands.md) | Every `mem` command, the hooks, and the `task` targets |
| [setup.md](setup.md) | What `task install` does, step by step, and how to do each step by hand |
| [antigravity.md](antigravity.md) | Antigravity: install, what differs from Claude Code, and how its hooks work |
| [other-agents.md](other-agents.md) | Codex: a best-effort setup, not tested by the maintainer |
| [fast-adoption.md](fast-adoption.md) | Bringing existing memory in all at once: summarise, one map checkpoint, land as-is, refine after |
| [migration.md](migration.md) | Moving one territory by hand, and the invariant every migration keeps |
| [self-verification.md](self-verification.md) | The retrospective: what is mechanical and what is judgment |

## Reference

| Doc | What it covers |
|---|---|
| [format-spec.md](format-spec.md) | The definitive format. `mem` enforces it. |
| [design.md](design.md) | The model, the load path, and the alternatives rejected along the way |
| [direction.md](direction.md) | The hybrid store (markdown + events + SQLite cache, hooks) and the phased build log |
| [stdlib-runtime.md](stdlib-runtime.md) | Run on a plain Python 3.12+: `pyyaml` dropped from the runtime, and `uv` made optional (built 2026-12-28) |
