# Setup: standing up the store on a machine

Run once per machine. Nothing here is shared between machines except this repo.

Prerequisites: Python 3.12 or newer (or `uv`, which can fetch one), Claude Code 2.1.275 or
later, and the `hybrid-memory` plugin
(the plugin layout is described under "The plugin" below).

## The short path: the plugin, then `mem install`

    claude plugin install hybrid-memory --marketplace mjnitz02/claude-hybrid-memory

That installs the hooks (steps 3 to 3c) and the skills (step 2). The next session reports
that memory is not set up and offers the `memory-setup` skill, which runs `mem install`
(`--dry-run` first to show what would change). `mem install` does steps 1, 1b and 3d: it
creates the store directories, copies each template that is missing, gives the store its
own history with a baseline commit, and writes the rules file. Running it is the go-ahead
for step 1b.

To work on the repo instead, `task install` from a checkout runs `mem install --dev`. That
also symlinks the checkout to `~/.claude/skills/hybrid-memory`, which Claude Code loads as
`hybrid-memory@skills-dir`, so edits are live (`task install-check` is the dry run).
`task install-agy` (`mem install --dev --agent antigravity`) does the same for Antigravity: it
symlinks the checkout to `~/.gemini/config/plugins/hybrid-memory`, where `agy plugin install`
would put a copy, and says whether `mem` on your PATH runs the checkout
([`antigravity.md`](antigravity.md)).

Every step looks before it changes anything, so it is also the repair: re-run it when
anything below has drifted. What is already right is reported and left alone. It never
overwrites a store file and refuses to `git init` a store sitting inside another checkout.
`mem install --dry-run` is also the health check: it changes nothing and reports what is
wrong.

**A machine set up before the plugin** has `mem` hooks in `~/.claude/settings.json` and one
symlink per skill in `~/.claude/skills`. With the plugin there as well, each would run
twice, so once `mem install` sees the plugin (installed from a marketplace, or the dev link)
it removes them. It writes `settings.json.bak-<timestamp>` first, changes only `mem`
entries (any other hook, including one sharing a group with a `mem` hook, stays as it was),
leaves a `settings.json` it cannot parse untouched, and removes a skill only when it is a
symlink to a `skills/` directory. Without the plugin it leaves them alone and warns,
because removing them would leave no hooks at all.

Then it runs the checks under steps 3 to 3c itself: each hook is run as Claude Code will
run it, through `bin/mem`, against a throwaway copy of the store, so nothing real is logged
or committed. Every hook fails open, so each check looks for the hook's effect, not its
exit code: session-start must hand over a non-empty context under the harness's
10,000-char limit and render `ALWAYS.md`, post-tool must log a memory read and print
nothing, and session-end must commit a probe file left in the copy. A failure is an error,
and `mem install` exits non-zero. `--dry-run` runs no hook.

It writes `~/.claude/rules/claude-hybrid-memory.md`, the import of the always-loaded layer
(step 3d). `mem` owns that file and rewrites it if it drifts. It never writes
`~/.claude/CLAUDE.md`; it reads it only to warn when it imports the layer too, which loads
it twice. No git exception is needed there any more (`direction.md` §16.1, amended
2026-11-03): sessions never run `git` on the store, only `mem`.

It does not edit `MACHINE.md` (it warns when it has just copied the template), and it does
not do steps 4 and 5. Finish with `mem audit`. The manual steps stay documented below;
they are what `mem install` does, or what the plugin provides.

**On Windows** it needs Git for Windows, since Claude Code runs the hooks through Git Bash.
The code is written for POSIX; `_windows.py` translates at the edge (paths print with `/`, a
silo's link is a directory junction, which needs no admin rights), and `bin/mem` turns on
Python's UTF-8 mode. `mem` runs from the Bash tool only, since a plugin's `bin/` is not on
PowerShell's PATH; SessionStart says so there. A silo named for a network or WSL share does not
resolve to its directory.

## The plugin

The repo is both the plugin and its own marketplace (`.claude-plugin/plugin.json` and
`marketplace.json`, both named `hybrid-memory`; a name starting `claude-` is reserved for
Anthropic's own, so `claude plugin validate` refuses it). The plugin has **no `version`**:
Claude Code then versions it by commit sha, so every commit on `main` reaches users
(checked 2026-11-03: `claude plugin update` moved an install from one commit's sha to the
next). A `version` would pin users to it until it changed, so it would need a commit to
`main` on every release. Users update with `claude plugin update
hybrid-memory@hybrid-memory`, or turn on auto-update for the marketplace in `/plugin`.

Releases are tags. `.github/workflows/release.yml` tags each merge to `main` as the next
patch (`v1.0.1`, `v1.0.2`, ...) and cuts a GitHub release whose notes list the merged PRs.
`pyproject.toml` holds only major.minor: a PR that earns a new minor or major runs
`task bump-minor` or `task bump-major`, and the workflow releases whichever is higher, the
next patch or that version. Dependabot merges do not trigger it (a merge by `GITHUB_TOKEN`
fires no `push`); they only touch dev tools, and the next merge or a manual run releases
them.

- `hooks/hooks.json` declares the three hooks, each running `"${CLAUDE_PLUGIN_ROOT}/bin/mem"
  hook <name>`. `tests/test_plugin.py` holds it to `install.HOOKS`.
- `skills/` is discovered as the plugin's skills, namespaced: `/hybrid-memory:memory-setup`.
- `bin/mem` is a POSIX shim, and Claude Code puts `bin/` on the Bash tool's PATH, so
  sessions call `mem` as before. The Bash tool's shell gets no `CLAUDE_PLUGIN_*` variables,
  so the shim finds its root from `$0`, following symlinks. It runs `src/mem.py` in place on
  any Python 3.12+, with nothing installed. The first call finds an interpreter: the one `uv`
  names if `uv` is there, then PATH, then `~/.local/bin`, `/opt/homebrew/bin` and
  `/usr/local/bin`, then a `uv python install` (from session-start or the CLI only, since the
  other hooks have 10 s). It saves the path in
  `${XDG_CACHE_HOME:-~/.cache}/claude-hybrid-memory/python-3.12`, which later calls exec
  directly, and searches again if that interpreter goes away. To make it choose again, delete
  the file. With no Python, the session-start hook says so and every other hook exits 0
  silently. Why it works this way: `stdlib-runtime.md`, "Step 3".
- Until 2026-12-28 the shim built a venv with `uv sync`. A `venv/` left in
  `~/.cache/claude-hybrid-memory/` is unused and can be deleted.
- `prompts/` holds what `mem` hands to `claude -p`. It is not `agents/`, which a plugin
  loads as subagents.

Outside Claude Code, `mem` is not on the PATH. For a terminal `mem`, clone
the repo and link the shim: `ln -s "$PWD/bin/mem" ~/.local/bin/mem`. With `uv`,
`uv tool install -e .` works too, and on Windows it is the only way (Git Bash's `ln -s` copies). Editable matters: `mem` finds `templates/` and `prompts/`
relative to its source.

Run `claude plugin validate .` by hand when the plugin files change; CI runs only
`tests/test_plugin.py`, so it needs no Claude CLI. The expected warnings are the missing
`version` and, on a working tree, an untracked `.DS_Store`.

## 1. Create the store

The paths below are the defaults. To keep the store elsewhere, set the variables in
`commands.md`, "Settings", first, and read the paths as what `mem env` prints.

    mkdir -p ~/.claude/memory/{standing,territories,archive}
    cd <this repo>
    cp templates/MACHINE.md  ~/.claude/memory/MACHINE.md
    cp templates/GATES.md    ~/.claude/memory/GATES.md
    cp templates/ROUTER.md   ~/.claude/memory/ROUTER.md
    cp templates/RETRO.md    ~/.claude/memory/RETRO.md

Then edit `MACHINE.md`: set the machine name, and record any calibration that is true of
this box and not the other one. The point of the file is that a memory never has to guess
which machine it is on.

## 1b. Give the store its own history

The store has a git repository of its own: one for the whole store, not one per
territory, so a memory that moves between territories or into `archive/` keeps its history
as a rename. It has **no remote, ever** — memory content does not cross machines. History is
what lets a correction replace text instead of piling up beside it (`direction.md` §6).

The repository sits **beside** the store, at `~/.claude/memory.git`, never inside it, so the
store folder is not a git root. Inside it, a session that `cd`-ed into its memory directory
had Claude Code treat the store as the project: worktree subagents got worktrees of the
store (issue #29). Every `mem` call passes `--git-dir` and `--work-tree` itself, so nothing
else needs to know where the repository is.

    cd ~/.claude/memory
    printf '.cache/\n.DS_Store\n.bm25-index.json\n' > .gitignore
    g="git --git-dir=$HOME/.claude/memory.git --work-tree=$HOME/.claude/memory"
    $g init -q && $g config --unset core.worktree
    $g add -A
    $g commit -m "Baseline: store as of <date>, before mem tooling"

**A store set up before 2026-12-03** has its `.git` inside. `mem install` moves it beside
the store and checks it reads the same afterwards. It refuses while linked worktrees, or
any branch but the current one, remain (worktree agents' leftovers), and lists each with
the command that removes it and whether its commits are merged. The user removes those by
hand, which is the one time `git` is run on the store directly, and then re-runs it.

`.cache/` holds the SQLite index, which is always rebuildable and never committed.
`events/` is deliberately *not* ignored: usage history is committed with the store.

Check first that nothing above the store is already a repo (`git -C ~/.claude/memory
rev-parse --show-toplevel` should fail). After this, `mem` commits the store on its own
at the end of every session (step 3c), and sessions reach its history only through `mem
commit | log | diff | restore | revert`, never `git`. The `init` and baseline above are a
setup step, run by the user or on their go-ahead.

## 2. The skills

The plugin ships `skills/`; nothing is linked. Verify with `/hybrid-memory:memory-retro`
in the skill list. Until 2026-11-03 each skill was symlinked into `~/.claude/skills`, and a
plugin had been rejected because it "only buys marketplace distribution", which was not
wanted until the repo went public. `mem install` removes those links once the plugin is
present (see the short path).

## 3. The SessionStart hook

The hook is what removes the need for the user to nudge. It renders the always-loaded layer
into `ALWAYS.md` (which the rules file imports, step 3d), names the territory for the
current directory, and says when the retrospective is overdue. When the store is missing,
has no history, or the layer is not imported, it says so in one line and points the session
at the `memory-setup` skill.

`hooks/hooks.json` declares it, with a 60 s timeout because the first call may
have `uv` download a Python (the other two hooks keep 10 s).

Measured on the first machine (2026-10-21), as a uv tool: about 17 ms, against 23 ms for the
old `/usr/bin/python3 tools/session_start.py`, mostly because the tool runs on Python 3.13
rather than the system 3.9. Through the plugin shim (2026-11-03), post-tool on a Read
outside the store: p50 17.7 ms against 14.6 ms for the uv tool binary on the same box.

Check it in isolation first, because a broken SessionStart hook affects every session:

    mem hook session-start | head -40     # from a session; or <checkout>/bin/mem

It must exit 0 and print the status. If the store does not exist yet it prints a
one-line "not set up" status and exits 0.

### 3b. The PostToolUse hook (usage events)

Logs a `read` or `write` event to `<store>/events/YYYY-MM.jsonl` whenever a session reads or
writes a memory, refreshes the cache on writes, and hands the session a near-duplicate
note when a NEW memory closely resembles an existing one. A Write or Edit into a rendered
territory re-renders its index, so a memory written the harness's way still gets its line.
For a Bash call it logs every
store path the command names (`read`, `write` or `search`, by heuristic), since most memory
traffic goes through Bash. It has no `statusMessage`, because it fires on every Read,
Write, Edit and Bash call in every session.

Measured on the first machine (2026-10-21), fresh process, JSON on stdin: interpreter start
alone 10 ms; a Read outside the store, which is what nearly every call pays, p95 15 ms; a
memory Read 16 ms; a memory Edit with its reindex 34 ms. A Bash call outside the store
(2026-10-22, after `Bash` joined the matcher) 16 ms p50, 19 ms max: it is rejected on a
substring check before JSON is parsed. The plan's budget is 50 ms p95.
It fails open: any error exits 0 with no output.

Check it in isolation, then confirm a real event lands:

    echo '{"tool_name":"Read","tool_input":{"file_path":"/tmp/x.md"}}' | mem hook post-tool
    head -1 ~/.claude/memory/ROUTER.md >/dev/null    # run from a session: a Bash read
    mem events stats

The first must print nothing and exit 0. The second, run as a Bash call in a session, logs a
`read` with tool `Bash`. After that, `mem events stats` shows it, and the store's git
history provides an exact write count.

### 3c. The SessionEnd hook (the store commits itself)

First re-renders every adopted territory index (`mem render`, `direction.md` Phase 4),
so a description edited in the session reaches its index line. Then it commits everything
the store's `.gitignore` allows, memory and events together, in one
commit with a generated message: the subject counts changes per territory, the body names
the trigger, the session id and every path. It commits only into the store's own repository
(a store sitting inside another checkout is skipped, never committed into the parent),
never pushes, and skips when another git operation holds the index lock. A session that
dies before its SessionEnd leaves its changes for the next commit.

Measured on the first machine (2026-10-22) against a copy of the store with a day's
backlog: 181 ms, exit 0, no output. Nothing waits on it.

Every other git operation on the store goes through `mem` too, so a session never runs
`git` against it directly. A verb a session needs and `mem` lacks gets added to
`storegit.py`, not worked around:

    mem commit [-m SUBJECT]     # commit now; -m replaces the subject, the body stays generated
    mem log [PATH...] [-n N]    # the store's history, or one file's
    mem diff [PATH...] [--stat] # uncommitted changes, plus untracked new files
    mem show SPEC --at REV      # a memory or any store file as REV had it, deleted ones too
    mem restore PATH... [--from REV]  # files or directories back from REV (default HEAD)
    mem revert SHA...           # undo store commits as new commits, e.g. a --write checkpoint
    mem audit --at REV          # any read-only check (links, budget, ...) over REV's tree

Paths may be store-relative or territory-relative (`console/tools/MEMORY.md`). `restore`
commits the store first, so whatever it overwrites stays in history. It never deletes a
file added since REV, and if any path is missing at REV it writes nothing. `--at` exports
the tree to a temporary directory outside the store, with no checkout or worktree, and
reports the live store's paths, so the before and after compare line for line.

Check it on a copy, so the real store is not committed by the check:

    cp -R ~/.claude/memory /tmp/store-check
    echo '{}' | CLAUDE_MEMORY_STORE=/tmp/store-check mem hook session-end
    git -C /tmp/store-check log -1 --stat; rm -rf /tmp/store-check


### 3d. Import the always-loaded layer from a rules file

**The layer reaches a session through a memory-file import, not through the hook.** Claude
Code saves any single hook output over 10,000 characters to a file and shows the model only
its first 2 KB (2.1.309, `yhe()`, `bri=1e4`). The layer is ~25 KB, so between 2026-10-01 and
2026-10-23 every session got the opening of `MACHINE.md` and none of the gates, standing
directives or router. A memory-file import is loaded whole (the cap there is 4 MB per file).

So `mem` renders `MACHINE.md` + `GATES.md` + `standing/` + `ROUTER.md` into
`~/.claude/memory/ALWAYS.md`, in the hook's degrade order. It re-renders at every session start,
on `mem render`, and at session end. The file is generated and gitignored in the store; edit
its sources. `mem install` writes `~/.claude/rules/claude-hybrid-memory.md`, whose line that
matters is:

    @~/.claude/memory/ALWAYS.md

A user-level rules file with no `paths:` frontmatter loads in every session, imports included
(checked on 2.1.317, 2026-11-03), so nobody's `CLAUDE.md` is edited. Until then the line was
pasted into `~/.claude/CLAUDE.md`. That still counts, but with the rules file as well the layer
loads twice, so `mem install` and `mem budget` warn (`budget-imported-twice`): delete the
`# Memory` block from `CLAUDE.md`.
The hook now prints only the `MEMORY STATUS` block, a few hundred characters. If the import is
missing, the first status line says that the layer is not in context. If `ALWAYS.md` was stale
and had to be re-rendered at session start, it says so, because the session may have loaded the old copy.

Verify in a fresh session, not just with `mem budget`. Ask it to quote the last bullet in
`GATES.md`, without tools:

    echo "Without tools, quote the last GATES bullet verbatim." | claude -p --tools ""

`mem budget` errors (`budget-not-imported`) when nothing imports the layer, and
(`budget-hook-output`) when the hook's own output passes 10,000 characters. After a Claude
Code upgrade, re-read the threshold from the binary:

    strings -n 6 "$(realpath "$(which claude)")" | rg -o 'async function yhe\(.{0,80}'
    strings -n 6 "$(realpath "$(which claude)")" | rg -o '[,; ]bri=[^,;]{1,20}'

Done on the first machine 2026-10-23: the section was appended by hand, and a fresh
`claude -p` session quoted a gate and the router's last entry verbatim,
with no persisted-output preview. Moved to the rules file 2026-11-03.

### 3e. The Stop hook (the idle memory check)

`mem hook stop`, declared `asyncRewake` with a 120 s timeout. It runs in the background, so
no turn waits on it. Exit 2 wakes the model with the hook's stderr; stdout does not reach it.
The user sees `rewakeSummary` ("Memory check"). The turn that a rewake starts ends with
`stop_hook_active` set, so one nudge never schedules another. All of that was seen in a real
session on 2.1.352 (2026-12-18). `asyncRewake` is documented in the binary only, as
`@internal`: if a Claude Code update breaks it, the fallback is a plain blocking `Stop` hook
(`{"decision": "block", "reason": ...}`).

It nudges only when all of these hold:

- the session is attended: not `CLAUDE_CODE_SESSION_ATTENDED=0`, not an `sdk*`
  `CLAUDE_CODE_ENTRYPOINT` (a real `claude -p` had `0` and `sdk-cli`), not
  `CLAUDE_MEMORY_NUDGE=0`. `mem`'s own `claude -p` runs set that last one;
- the session is not quiet (`mem quiet`, run by the `quiet` skill, logs a `quiet` event);
- it did real work since its last memory write or last nudge: 15+ tool calls, or 6+ user
  prompts (`origin.kind: human` entries in the transcript);
- nothing happened in the 60 s it waits: no user or assistant entry in the transcript
  timestamped more than 5 s after the hook started. File size is no signal here, because the
  stopped turn's own last entries are written after the hook starts.

To turn it off for good, set the variable in `~/.claude/settings.json`, merged into any `env`
already there:

    "env": { "CLAUDE_MEMORY_NUDGE": "0" }

`"1"` turns it back on. Deleting the line does too, but only from the next launch: Claude Code
does not unset a removed variable in a running session. The `quiet` skill makes this edit when
the user asks. The switch stops only this hook; the rest of the memory layer is unaffected.

Each nudge logs a `nudge` event. `mem events stats` reports nudges, how many were followed by
a memory write, and how many sessions were quieted.

### 3f. Recommended: keep transcripts past 30 days

Claude Code deletes session transcripts after `cleanupPeriodDays`, which defaults to 30.
Nothing in the store depends on them, but checks that read them (how often a memory update
had to be asked for, say) then only ever see a month. In `~/.claude/settings.json`:

    "cleanupPeriodDays": 3650

A month of heavy use was ~470 MB on the first machine (2026-12-18).

## 4. Create the first territory

**Most machines should skip steps 4 and 5 and use fast adoption instead:**
`mem migrate inventory | summarize | map | apply` lands every existing silo at once, with one
checkpoint to approve the territory map (`fast-adoption.md`).

**Any territory after that, including one for brand-new work, is one command**, run from
the repo it is about:

    mem new-territory solo/flight-tracker -d "Fare watcher for the cruise flights" \
        -p "trip fares come up" --link

It writes the territory's MEMORY.md (rendered, so `mem new -g` works from the first write)
and its ROUTER.md line under its area, refreshes ALWAYS.md, and with `--link` does step 5.
An area that does not exist yet is refused, with the list of the areas that do: pick one, or
pass `--new-area`. A territory with no repo of its own (a shape, a trip, a person) takes no
`--link`, because ROUTER.md routes sessions to it. Add `EXPORTS.md` by hand only if other
territories must obey its contracts. Never `mkdir` a territory: a hand-built one skips the
router line, and `router-missing-territory` then fails the audit.

To move existing silo content into it, use `/memory-migrate` (`migration.md`).

## 5. Point repos at the territory

Preferred, because it leaves no footprint inside a repo you do not own. From the repo:

    mem link --territory utility/dep-policy           # dry run: says what it would do
    mem link --territory utility/dep-policy --write

It works out the harness's silo name, moves an empty `memory/` aside to
`memory.premigration`, symlinks the territory in its place, and adds the repo to the
territory's `members:` (as `{owner: self, mode: active}`; correct it if that is wrong). It
refuses a silo that still holds memory files, since that is a migration, not a link. When a
directory maps to no territory, the SessionStart hook names its best guess and this command.

By hand, the same thing is:

    SILO=~/.claude/projects/-Users-alice-workspaces-dep-policy
    mv "$SILO/memory" "$SILO/memory.premigration"
    ln -s ~/.claude/memory/territories/utility/dep-policy "$SILO/memory"

Keep `memory.premigration` until the retrospective after the migration confirms nothing
was lost. It is the rollback.

The alternative, when the mapping should be explicit and reviewable in the repo, is
`autoMemoryDirectory` in that repo's `.claude/settings.local.json`. Confirm the repo
gitignores that file first.

## 6. Verify

    mem audit

Expect errors on anything not yet migrated. What matters at this stage:

- no `silo-mixed-state` findings, which would mean a slug lives in two homes at once
- `silo-migrated` lines for whatever was linked in step 5
- `budget` inside the cap

## Upgrading: the migration plan is TOML (2026-12-11)

`mem` reads `<store>/migrate/plan.toml` and no longer has a YAML reader
(`stdlib-runtime.md`). A store migrated before 2026-12-11 has a `migrate/plan.yaml`, which
the retro queue and `mem mv` still read, so it converts once. Until it does, both stop with
an error that names this command. From a checkout of this repo:

    uv run scripts/plan-yaml-to-toml.py [STORE]    # STORE defaults to ~/.claude/memory

It converts `plan.yaml`, and `plan.prev.yaml` if there is one, and writes nothing unless
the TOML reads back equal and an approved plan stays approved. It leaves the `.yaml` files
in place; delete them by hand once `mem refine queue` runs. A store with no
`migrate/plan.yaml` (a clean install, or one never migrated) has nothing to do. The script
brings its own `pyyaml` through its inline metadata, so the package never depends on it.

## Ordering note

Steps 1 through 3, including 1b, are safe and reversible. Step 5 changes where a session reads memory
from, so do it for one territory, work in that repo for a day, and only then continue.
