# Command reference

`mem` is the `claude_hybrid_memory` package in `src/`. The `hybrid-memory` plugin runs it
through `bin/mem`, which is on the PATH inside Claude Code sessions (setup.md, "The
plugin"); for a terminal `mem`, link `bin/mem` from a clone onto your PATH. `mem --help` prints this
list too, grouped; `mem <command> --help` describes one. Flags (`--root`,
`--json`, and `-t` on every command that takes a territory) may go before or after the
command. `--json` gives machine output on most
commands. There are no runtime dependencies: everything under `src/` is the standard
library, and a test fails on any third-party import (`stdlib-runtime.md`).

Exit codes: 0 clean, 1 findings at error level, 2 tool error.

## Settings

Set nothing and everything lives where Claude Code expects it. These environment variables
move things, for the CLI and the hooks alike. `mem env` prints what is in force and which
variable set it; `mem env store` prints one value, for scripts.

| Variable | Default | What it is |
|---|---|---|
| `CLAUDE_MEMORY_STORE` | `~/.claude/memory` | the store. Its history is always beside it, at the same path plus `.git`, so it has no setting of its own |
| `CLAUDE_PROJECTS_DIR` | `projects` in the config folder | one folder per repo, each with a link to its territory. Claude Code reads these; other agents only need `mem` to |
| `CLAUDE_CONFIG_DIR` | `~/.claude` | Claude Code's own config folder. This is Claude Code's variable, and `mem` follows it. It does not move the store |
| `CLAUDE_MEMORY_MODEL` | `sonnet` | the model `mem migrate` summarizes and classifies with, e.g. `opus`: slower and dearer, perhaps better. `--model` overrides it for one command. Keep it the same for every stage, because summaries are cached per model |
| `CLAUDE_MEMORY_SUMMARIZER` | `claude` | the program `mem migrate` runs. A replacement has to take the same flags as `claude -p` and answer with the same JSON |
| `CLAUDE_MEMORY_NUDGE` | on | `0` turns the idle memory check off (setup.md step 3e) |

- Use an absolute path or `~/...`. Other variables, such as `$HOME`, are expanded by a shell
  but not in an agent's settings file.
- **If you move the store, set `CLAUDE_PROJECTS_DIR` too**, even to its default. `mem link`
  refuses otherwise, so that a scratch store never gets linked to your real repos.
- **Set them where both your agent and your terminal see them.** If only one does, the two use
  different stores and nothing warns you; run `mem env` in each to compare. A shell profile
  (`~/.zshrc`, `~/.bashrc`; user environment variables on Windows) covers terminals and the
  agents started from them. An app opened from the desktop may not read it, so use the agent's
  own settings as well: for Claude Code, `env` in `~/.claude/settings.json`; for Antigravity,
  `antigravity.md`; for Codex, `other-agents.md`.

**Moving a store you already have.** Every linked repo points at the old path, so leave a
link there:

    mv ~/.claude/memory ~/notes/memory
    mv ~/.claude/memory.git ~/notes/memory.git
    ln -s ~/notes/memory ~/.claude/memory

With that link in place you need no variables at all.

## Checking and repairing

    mem audit                  # everything, one report
    mem audit --refine         # plus the refine-only findings (index size, field vocabulary)
    mem audit --at REV         # any read-only check against the store as a past commit had it
    mem audit -t TERRITORY     # only that territory's findings (also links, fresh, drift, ...)
    mem audit --changed        # only files changed since the store's last commit: this session's writes
    mem dup                    # duplicate hints, incl. the BM25 near-duplicate pass (~2.5 s)
    mem fix --write            # autofix slugs, names, links, router refs; flatten harness `metadata:` blocks
    mem fresh                  # memories past their check-on-use window
    mem budget                 # the always-loaded layer, as the hook actually renders it
    mem render --check         # stale or degraded rendered indexes, and any MEMORY.md near the cap
    mem render [TERRITORY]     # re-render territory indexes
    mem render <t> --adopt [--write]   # migrate a hand-written index to a rendered one
    mem install [--dry-run] [--dev]   # set up or repair the store, its history and the rules
                                      # file; remove pre-plugin hooks and skill links

## Reading and writing memories

    mem new <slug> -d DESC -v VOL|-s STATUS [-g GROUP] [-t TERRITORY] < body   # write a memory and index it
    mem verified <slug> -m WHAT-WAS-CHECKED   # a claim checked on use held: stamp today, log it
    mem quiet                  # this session: no idle memory check (the quiet skill runs it)
    mem no-split <slug> -m REASON      # the user declined splitting it: `splittable: "no until N KB: …"`, N the next 10 KB step; the audit asks again past N
    mem find <words> [--territory T] [--all] [--superseded]   # prefix words, every word first; PAST WINDOW flagged
    mem show <slug> [--meta | --section H | --full] [--at REV]   # PAST WINDOW flagged; prints the path to Edit; --meta lists what links here
    mem show <territory>       # print a territory's MEMORY.md: the ROUTER's "PULL WHEN"
    mem history <slug>         # version chain both ways + the file's git log
    mem supersede <old> <new>  # `mem new` <new> first; writes `supersedes:`, relinks every live [[old]] (gate text is listed, not rewritten), drops <old> from its index; <old> is never touched
    mem index [--rebuild]      # refresh the derived cache (find/show do this themselves)
    mem events stats           # usage: reads/writes/searches by tool, hook cost, most-read

## The store's history

The store is its own git repo with no remote. Every git operation on it goes through `mem`.

    mem commit [-m SUBJECT]    # commit now (the SessionEnd hook does this on its own)
    mem log [PATH...] [-n N]   # the store's history, or one path's; a territory or slug works too
    mem diff [PATH...] [--stat]   # same PATH forms as log
    mem restore PATH... [--from REV]   # put files back; commits first, never deletes
    mem revert SHA...                  # undo store commits as new commits; commits first

## Moving things around

    mem mv SLUG... TERRITORY [--write]
    mem mv-territory OLD NEW [--write]
    mem archive TERRITORY|SLUG... --why TEXT [--as GROUP] [--write]
    mem link --territory <path> --write   # point a repo at its territory, and add it to members:
    mem status                 # migration state per silo

`/memory-restructure` composes these for merges and splits.

## Adoption and refinement

    mem migrate inventory [--source DIR ...]
    mem migrate summarize [--silo S ...] [--jobs N] [--model M] [--force] [--dry-run]
    mem migrate summaries [--silo S ...] [--json]
    mem migrate map [--rebuild] [--approve]
    mem migrate apply [--silo S ...] [--dry-run]
    mem migrate undo --silo S
    mem migrate volatility [--territory T] [--dry-run] [--write] [--sample N]
    mem refine queue [--territory T] [--limit N] [--json]
    mem backfill-verified [--baseline-date TERRITORY=DATE ...] [--write] [-v]

The process is in [`fast-adoption.md`](fast-adoption.md).

## Hooks

The plugin declares four hooks in `hooks/hooks.json`:

- `SessionStart` re-renders the always-loaded layer into `ALWAYS.md`, which
  `~/.claude/rules/claude-hybrid-memory.md` imports (a hook's output is cut to a 2 KB preview
  past 10,000 chars, so the layer cannot ride in it). It also names the territory for the
  current directory, reports when the retrospective is overdue, and points at
  the `memory-setup` skill when the store, its history or the import is missing.
- `PostToolUse` records usage, refreshes the cache on writes, and re-renders a rendered
  territory's index after a Write or Edit into it. It also tells the session when a Bash write
  left a territory file with no frontmatter.
- `Stop` is the idle memory check. It runs in the background (`asyncRewake`). After a turn
  that followed real work (15+ tool calls or 6+ user prompts since the session last wrote
  memory or was last asked), it waits 60 s. If nothing happened in that time, it wakes the
  session once to run the `update` skill. It never fires for headless runs, in a session
  marked `mem quiet`, or with `CLAUDE_MEMORY_NUDGE=0`. `mem events stats` counts its nudges
  and how many led to a write.
- `SessionEnd` re-renders indexes and commits the store.

In Antigravity the plugin's root `hooks.json` runs the same commands with `--agent antigravity`:
session start also hands over `ALWAYS.md` and the territory's `MEMORY.md`, a write's note is
appended to the tool's result, and `Stop` re-renders and commits at the end of every turn in
place of the idle check. Details in [`antigravity.md`](antigravity.md#how-it-works).

To see exactly what a session is handed:

    cat "$(mem env store)/ALWAYS.md"
    mem hook session-start | jq -r .hookSpecificOutput.additionalContext

## Development (`task`)

[Task](https://taskfile.dev) runs these; `task` alone lists them. It is pinned in the dev
group, so `uv run task <name>` always works, and `uv tool install go-task-bin` puts a bare
`task` on your PATH. The git hooks run under [prek](https://prek.j178.dev/), a Rust
drop-in for pre-commit that reads the same `.pre-commit-config.yaml`.

    task check        # every git hook (ruff, ruff format, ty, jscpd, whitespace, lockfile, Taskfile schema, secrets) + tests; what CI runs
    task test         # fixture stores: synthetic content, real shapes (args after `--` go to pytest)
    task test-live    # the installed `mem`, read-only, against this machine's real store
    task hooks        # git hooks: lint + secret scan on commit
    task install         # dev install: load this checkout as the plugin, then `mem install`
    task install-check   # what `task install` would change, writing nothing
    task install-agy     # the same for Antigravity: link this checkout as its plugin
    task install-agy-check  # what `task install-agy` would change, writing nothing

Each linter also runs on its own; `check` runs all of them through the hooks:

    task fix          # ruff check --fix, then ruff format
    task lint-typing  # ty, pinned exactly in pyproject.toml
    task lint-dupes   # jscpd copy-paste detection, settings in .jscpd.json
