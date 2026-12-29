<p align="center">
  <img src="assets/banner.jpg" alt="Claude Hybrid Memory" width="800">
</p>

<p align="center">
  <a href="https://github.com/mjnitz02/claude-hybrid-memory/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/mjnitz02/claude-hybrid-memory/ci.yml?branch=main&label=tests" alt="Tests"></a>
  <a href="https://github.com/mjnitz02/claude-hybrid-memory/actions/workflows/codeql.yml"><img src="https://img.shields.io/github/actions/workflow/status/mjnitz02/claude-hybrid-memory/codeql.yml?branch=main&label=codeql" alt="CodeQL"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/mjnitz02/claude-hybrid-memory" alt="License"></a>
  <img src="https://img.shields.io/badge/python-3.12%2B-3670A0?logo=python&logoColor=ffdd54" alt="Python 3.12+">
  <img src="https://img.shields.io/badge/Claude%20Code-2.1.275%2B-D97757" alt="Claude Code 2.1.275+">
</p>

<p align="center">
  <a href="docs/README.md">Docs</a> ·
  <a href="docs/overview.md">How it works</a> ·
  <a href="docs/commands.md">Command reference</a> ·
  <a href="docs/setup.md">Manual setup</a>
</p>

A memory system for [Claude Code](https://docs.claude.com/en/docs/claude-code) and
[Antigravity](docs/antigravity.md). It replaces Claude Code's per-directory memory folders with
one store per machine, organised by *territory* instead of by folder, with a `mem` CLI and hooks
that keep it accurate. Memories stay plain markdown, and both tools can share one store.

## Is it for you?

**It probably is if:**

- your work spans many repos, and memory written in one never reaches the others
- the same instruction ("use `uv`", "never push to main") is copied into a dozen memory folders
- you can't tell which memories are still true and which went stale months ago

**What it does:**

- **Territories, not directories.** Several repos share one memory home, and Claude Code
  still auto-loads it with no custom loader.
- **An always-loaded layer.** A machine profile, up to five hard rules, standing
  directives and a one-line-per-territory router reach every session, inside a fixed budget.
- **Checked when it matters.** Every memory is dated and says how fast it goes stale. A
  session about to act on one past its window checks that claim first, and `mem verified`
  records the check. Nothing has to be verified in advance.
- **History, not edits.** The store is its own local git repo, committed at the end of
  every session. It never has a remote.

**It probably isn't if** you work in one or two repos, or want memory synced across
machines. Content is machine-local by design.

## Quick start

**Needs:** macOS or Linux, `git`, Python 3.12 or newer, and Claude Code 2.1.275 or later. macOS
does not come with a new enough Python. If you have [uv](https://docs.astral.sh/uv/), that is
enough on its own: it is used first, and fetches a Python if you have none.

```sh
claude plugin install hybrid-memory --marketplace mjnitz02/claude-hybrid-memory
```

Start a new session. It will say memory is not set up yet; run `/hybrid-memory:memory-setup`
(or just ask for it). Setup creates the store at `~/.claude/memory/`, gives it its own git
history, and writes `~/.claude/rules/claude-hybrid-memory.md`, which imports the
always-loaded layer into every session. It never edits your `CLAUDE.md`, and it is safe to
re-run. The plugin carries the hooks and skills, and installs no Python packages.

Then name your machine in `~/.claude/memory/MACHINE.md`, and bring in the memory you
already have. `mem` is on the PATH inside Claude Code sessions, so run these through
Claude, or with `!` at the prompt:

```sh
mem migrate inventory   # find existing memory folders
mem migrate summarize   # summarise each file with Claude (calls `claude -p`)
mem migrate map         # review the proposed territories, then approve
mem migrate apply       # move everything in; `mem migrate undo --silo S` reverts one
mem audit               # check the result
```

For `mem` in your own terminal too, clone the repo and link `bin/mem` into a directory on your
PATH, such as `ln -s "$PWD/bin/mem" ~/.local/bin/mem`.

**Want the store somewhere else?** Set `CLAUDE_MEMORY_STORE` before you run setup. That and the
few other settings are in [`docs/commands.md`](docs/commands.md#settings).

**Using Antigravity?** The same plugin carries hooks for it:

```sh
agy plugin install https://github.com/mjnitz02/claude-hybrid-memory
```

then link `mem` onto your PATH and run `mem install`. [`docs/antigravity.md`](docs/antigravity.md)
has the details and what differs from Claude Code.

**Using Codex?** There is an untested, best-effort setup in
[`docs/other-agents.md`](docs/other-agents.md). The store and `mem` work the same; the hooks do not carry over.

**Updating:** `claude plugin update hybrid-memory@hybrid-memory`, then restart, or turn on
auto-update for the marketplace in `/plugin`. The plugin follows `main`; each merge is also
tagged as a [release](https://github.com/mjnitz02/claude-hybrid-memory/releases) with notes.

**Set up before the plugin** (with `make install`)? Install the plugin as above, then run
`mem install` once from a session: it removes the old `mem` hooks from
`~/.claude/settings.json` (backing it up first) and the old skill symlinks, which would
otherwise run twice.

> A `CLAUDE.md` rule against touching git needs no exception for the store. The store's
> history is made by `mem` (the SessionEnd hook commits it; sessions use `mem log`, `mem
> restore` and so on), and Claude never runs `git` on it.

## Day to day

Most of it runs without you: the hooks load the layer, log usage, ask an idle session once whether memory needs an update, and commit the store.
These are the things you run yourself.

**Skills** (in a Claude Code session):

| | |
|---|---|
| `/hybrid-memory:update` | bring memory up to date with this session's work. The idle memory check asks for it on its own after real work |
| `/hybrid-memory:quiet` | keep this session out of memory: no idle check, and memory is written only when you ask. It can also turn the idle check off for good |
| `/hybrid-memory:memory-retro` | monthly cleanup: checks that memories are still true and still findable, and fixes what it finds (descriptions, splits, field values); also run it once after a migration. The session tells you when it's due |
| `/hybrid-memory:memory-restructure` | merge, split or dissolve territories |
| `/hybrid-memory:memory-migrate` | move one territory over by hand instead of in bulk |
| `/hybrid-memory:memory-setup` | stand up or repair the store from inside a session |

**Don't want the idle check?** Ask Claude to turn it off for good, or add this to
`~/.claude/settings.json` yourself:

```json
"env": { "CLAUDE_MEMORY_NUDGE": "0" }
```

Set it to `"1"` to turn it back on. Everything else keeps working, and you can still run
`/hybrid-memory:update` yourself.

**Commands:**

```sh
mem audit             # everything wrong with the store, in one report
mem fix --write       # fix what can be fixed automatically
mem find <terms>      # search memories
mem show <slug>       # read one
mem show <territory>  # read a territory's index
mem log               # the store's history
mem restore <path>    # undo a change; never deletes
mem link --territory <path> --write   # reconnect a repo you cloned again
mem install           # repair the store's setup if anything drifts
```

The full list is in [`docs/commands.md`](docs/commands.md).

## Contributing

A single-maintainer project, open in case the approach helps someone. Issues are welcome;
open one before a non-trivial PR. To work on it, clone the repo and run `uv run task install`: it
loads your checkout as the plugin (`hybrid-memory@skills-dir`), so edits are live. `uv run task
install-agy` does the same for Antigravity. See [CONTRIBUTING](.github/CONTRIBUTING.md).

## License

MIT. See [`LICENSE`](LICENSE).
