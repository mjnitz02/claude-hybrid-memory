# A stdlib-only runtime

Status: step 1 BUILT 2026-12-11 (see "Step 1 as built" below); steps 2 and 3 are
outlines.

Amends `direction.md` §10 (Language). The language does not change: this is about what the
Python needs around it.

## The goal

`mem` should run on a plain Python 3.12 or newer, with no third-party packages and no `uv`.
`uv`, `pyproject.toml` and the dev tooling stay for development. Only the runtime gets
smaller.

## Why

**The trade, decided 2026-12-11.** `pyyaml` came in on 2026-10-21 to reuse a YAML reader
that was already tried and tested, rather than maintain one ourselves. That was a fair
call then. For an installed Claude Code plugin, having no dependencies at all is worth
more: no virtualenv, no `pip install`, no `uv`, nothing to set up before the hooks work.
The real frontmatter is a small, measured subset (below), so a strict parser for it,
checked against `pyyaml` in tests, is a small amount of code to own in exchange.

Measured on the first machine, 2026-12-11:

- **Speed is not the reason.** PostToolUse on a call that does not touch memory, which is
  most calls, takes about 16 ms through `bin/mem`, and about 10 ms of that is interpreter
  start. In the event log (2,389 events, Oct to Dec) the median memory read is 5.4 ms and
  the median write is 5.6 ms. `uv` is not on the hot path: once the venv exists,
  `bin/mem` is a straight `exec`. Dropping it changes install, not speed.
- **The runtime dependency list is one package.** `pyyaml`, for frontmatter and the
  migration plan. Everything else is stdlib.
- **What the current setup costs:**
  - `uv` has to be installed before anything works.
  - The first hook after a `uv.lock` change runs `uv sync`, which can take seconds against
    a 10 s hook timeout. It is the only real latency spike in the system.
  - `pyyaml` is one more package to keep patched.
- **Python versions are not a constraint.** The full suite (269 tests) passes on 3.11 and
  3.12. It fails about 35 tests on 3.9 and 3.10, all from `datetime.UTC`, which is new in
  3.11. So the code is nowhere near a version cliff at 3.12.

**The floor stays 3.12, and nothing below it is added** (decided 2026-12-11). Each older
version widens what has to be tested and what issues can come in, and 3.11 support is
already patchy upstream. The 3.9 to 3.11 runs above are recorded so nobody repeats them,
not to argue for going lower.

macOS does not give you a usable Python here either way: `/usr/bin/python3` on this
machine is 3.9.6 (Xcode command line tools). A Mac user needs a Python 3.12+ from
somewhere, such as Homebrew, python.org or `uv`. Step 3 is about accepting *whichever* of
those they have.

## Three steps, each its own change

1. **Drop `pyyaml` and stay on `uv`.** Detailed below.
2. **Settle the supported test matrix, still on `uv`.** CI today runs `ubuntu-latest` on 3.12
   and 3.13, plus a macOS 3.13 job that runs only on push to main and is not required.
   Candidates:
   - 3.12, 3.13 and 3.14 on ubuntu.
   - A guard that the runtime imports nothing outside the stdlib: run the CLI subprocess
     tests with `python -S` and `PYTHONPATH=src`, so site-packages are invisible.
   - Optionally, one job on ubuntu-24.04's own `/usr/bin/python3` (3.12) with no `uv` at
     all, kept out of the required checks.

   Every matrix entry is a required check name. Change the ruleset in the same commit, and
   read `meta/repo-automation` before touching either.
3. **Drop `uv` from the runtime.** `bin/mem` finds a Python 3.12+ and runs `src/` directly,
   with no venv, no stamp and no sync. To work out when we get there:
   - The search order, e.g. `python3.14`, `python3.13`, `python3.12`, then `python3`, each
     version-checked.
   - Whether `uv` stays as a last-resort source of an interpreter
     (`uv run --no-project --python 3.12`).
   - What SessionStart says when nothing qualifies (today's "Memory is not running" line is
     the model).
   - What happens to the venv under `~/.cache/claude-hybrid-memory/` on machines that
     already have one.

## Step 1: drop `pyyaml`

### Two cases, both covered

- **A clean install** never sees YAML. The plan is written as TOML from the start.
- **An existing, already-migrated store** (both of the maintainer's machines) has
  frontmatter, which the new parser reads with no change on disk, and a
  `migrate/plan.yaml`. That file is still live after migration:
  - `migrate/queue.py` turns its summaries into retro queue items.
  - `mem mv` rewrites the territory names in it.

  So it is converted once, not dropped (below). No store is partway through a migration
  today.

### Frontmatter

`store.py` (`parse_frontmatter`, `_Loader`) and `fix.py` (`quote_frontmatter`) call
`yaml.load`. Replace that call with a small strict parser in `store.py`. `_parse_loose`
stays as the fallback, as it is now.

**What the real store uses.** Measured 2026-12-11 on all 569 blocks, archive included,
through today's pyyaml path:

- 3,366 string scalars: plain, single-quoted and double-quoted, with escapes.
- 37 mappings: `members` (sometimes `{}`) and the harness's `metadata:` block.
  *Correction, found while building:* `members` goes **two** levels deep in 21 of them.
  Each entry is an inline flow mapping, `repo: {owner: self, mode: active}`, sometimes
  with a trailing comment. The first survey looked at top-level values only, so it missed
  this.
- 9 lists: `groups` and `supersedes`, in the inline `[a, b]` form. *Correction:* no real
  block uses the indented `- a` form. The reader accepts it anyway, since it is ordinary
  YAML that a hand edit could produce.
- No bools, ints, nulls, multi-line block values or anchors.
- No current parse problems.

So the parser returns strings, nested dicts of strings, and lists of strings. The one
exception is an empty `key:` with nothing nested under it, which comes back as `None`,
as it does in YAML.

**The strictness rule.** Claude Code reads these files with a real YAML parser, which is
why `frontmatter-not-yaml` exists. Whenever the subset parser cannot be sure real YAML
would read a value the same way, it **rejects** the value and raises the problem, rather
than guessing. Being stricter than YAML costs a suggestion to quote something that did not
strictly need it. Being looser than YAML is the bug this check exists to catch. The cases
to reject are already listed in `fix._needs_quote`:

- `: ` inside a plain value
- ` #` inside a plain value
- a value ending in `:`
- a plain value starting with an indicator character
- a line with no key
- an unterminated quote
- tab indentation

Plain `true`, `123` and `null` come back as strings. YAML would type them, but nothing in
the store uses them and every consumer wants a string. The one consumer that read a typed
value, `audit/split.no_split`, accepted YAML's `False` for a bare `splittable: no`, and its
regex already takes the text `no`.

*As built*, the reader also refuses, beyond the list above:

- a duplicate key, which pyyaml lets the last one win;
- a key YAML would type (`true:`, `123:`, and also `y:` and `n:`, which YAML 1.1 calls
  booleans although pyyaml does not);
- a value continued on a following line, in any form: a plain continuation, a quote that
  spans lines, a flow collection that spans lines, a `|` or `>` block scalar;
- a flow collection that nests, has a trailing comma or an empty item, or holds a plain
  item with `:`, `#`, a quote or another indicator;
- an unknown escape, text after a closing quote, and a value that is only a comment;
- control characters, U+2028, U+2029 and a lone CR, which YAML treats as line breaks
  and `str.split("\n")` does not.

The ` #` case is not a refusal. As before, the value is kept whole, with the same
"unquoted ' #'" problem, because `test_unquoted_hash_keeps_the_full_value` requires it.
The reader now catches it at any depth. The pyyaml path only caught it at the top level,
and silently cut a nested value short.

**Do not regress the reasons pyyaml came in.** The 2026-10-21 swap (`direction.md` §15)
replaced a hand parser that lost text silently:

- it skipped a keyless line with no warning
- `strip("\"'")` ate a closing quote
- escaped quotes kept their backslashes
- an unquoted ` #` cut a description short

`test_store.py` encodes each of these and must keep passing unchanged. In particular,
`test_yaml_reads_quoting_the_hand_parser_got_wrong` is the regression test for this whole
step. Keep its assertions, and rename it if the name no longer fits. (Built: renamed
`test_reads_the_quoting_the_hand_parser_got_wrong`, assertions unchanged.)

**How the parser is checked.**

- `pyyaml` moves from `dependencies` to the dev group, as the reference to compare
  against.
- A `-m live` test runs both parsers on every real block (archive included) and requires:
  - identical `meta` wherever pyyaml accepts the block;
  - a problem from the new parser wherever pyyaml raises;
  - any extra problems the new parser raises are listed and justified by the strictness
    rule.
- This repo is public, so **real memory content never goes into a committed fixture.** The
  real-data check lives only in the live test, which reads the store on the machine it runs
  on.
- Non-live tests use synthetic blocks for each rejection case above.

`quote_frontmatter` checks its work by re-parsing. It switches to the new parser, with the
same check: every value it quoted reads back verbatim.

**Speed.** A cold `mem index --rebuild` on the real store takes about 130 to 140 ms today
(2026-12-11, libyaml loader). Pure-Python pyyaml made it about 500 ms in October, which is
why `_Loader` prefers `CSafeLoader`. A line-based parser should come in at or under today's
time. Measure it, and record before and after here.

### The migration plan

`migrate/plan.yaml` becomes `migrate/plan.toml`, and `plan.prev.yaml` becomes
`plan.prev.toml`.

- **Read** with `tomllib` (stdlib since 3.11).
- **Write** with a small emitter in `migrate/plan.py` for the plan's one known shape:
  - top-level scalars, then `[approved]`, `[[silos]]` and `[[silos.files]]`;
  - `None` values are dropped, because TOML has no null;
  - strings are written with `json.dumps(s, ensure_ascii=False)`. *Correction:* that is a
    valid TOML basic string except for one character. `json.dumps` leaves DEL (U+007F) raw,
    and TOML forbids it raw, so the emitter escapes it as `\u007f`;
  - all keys are bare.
- **Approval must survive the format change.** `decisions()` hashes `f.get(k)` per field.
  A dropped `None` reads back as `None`, so the hash should not change. Test it rather than
  assume it.
- Port the `HEADER` comment block and rewrite its examples in TOML (`to = "area/name"`).
- **Tests:**
  - `tomllib.loads(emit(plan))` equals the plan with `None`s removed, for the fixture plan
    `tests/test_migrate.py` drafts;
  - and, as a `-m live` test, for the real plan converted from YAML;
  - `decisions()` is identical before and after in both.

### Converting an existing plan

`scripts/plan-yaml-to-toml.py` is a standalone script with its own inline dependency on
`pyyaml` (PEP 723 `# /// script` metadata). `pyyaml` therefore never comes back into the
package. Run it as `uv run scripts/plan-yaml-to-toml.py [STORE]`. It:

1. reads `migrate/plan.yaml` (and `plan.prev.yaml` if it exists);
2. writes the TOML only after checking that the round trip matches and the `decisions()`
   hash is unchanged, so an approved plan stays approved;
3. leaves the `.yaml` files where they are, to be deleted by hand.

The store's history keeps every version either way.

*As built:* a PEP 723 script runs isolated from the project, so it cannot import the
installed package. It puts the checkout's `src/` on `sys.path` and imports
`migrate/plan.py`, which is stdlib only, for `emit()` and `decisions()`. That way the
emitter is not written twice. It refuses to overwrite a `plan.toml` that differs from the
YAML, and a second run reports "already converted".

When `migrate/plan.yaml` exists and `plan.toml` does not, `plan.load` fails with an error
that names the command, so `mem mv` and the retro queue cannot quietly lose the plan.
*As built:* `PlanNeedsConversion`, a `SystemExit`, so the CLI prints the line and exits 1,
with no traceback. Neither hook reads the plan, so sessions are unaffected.

The conversion is a manual step the system depends on, so it goes in `setup.md`.

### Housekeeping

- `pyproject.toml`: `dependencies = []`. `pyyaml` goes in the dev group. Refresh `uv.lock`.
- `tests/test_import_discipline.py`: the hook-path rule stays. Add a test that no module
  under `src/` imports anything outside `sys.stdlib_module_names`, so a runtime dependency
  cannot come back unnoticed.
- Docs that name `pyyaml` or `plan.yaml`:
  - `commands.md` (the "one dependency" line);
  - `design.md` §316;
  - `fast-adoption.md` (the stage 3 table, the commands block, the `plan.prev.yaml` note);
  - `direction.md`: the §12 dependency list gets a dated note. Its history entries stay as
    written.
- `skills/` and `prompts/`: `frontmatter-not-yaml` keeps its name. It still means "real
  YAML might misread this".

### Done when

- No module under `src/` imports `yaml`, and the stdlib-only test enforces it.
- The full suite passes on 3.12 and 3.13, and `-m live` passes on the maintainer's store.
- The real `plan.yaml` converts with its approval intact, and the retro queue returns the
  same items before and after the conversion.
- The cold rebuild time is recorded here.

### Step 1 as built, 2026-12-11

- **Real data.** The live test (`tests/live/test_live_stdlib_runtime.py`) compares the new
  reader with the pyyaml reader as it was at 23bc8dd (`tests/yaml_oracle.py`) on 2,387
  blocks: the store's 569 (523 territories, 31 archive, 15 standing) and the 1,818 in the
  legacy silos, which `mem audit --scan legacy` reads through the same function. All
  2,387 match on meta, body and problems. It refuses nothing that pyyaml accepted. The
  first build refused the 69 routers with flow-mapping `members` entries, which is how the
  correction above was found.
- **Speed.** Cold `mem index --rebuild` on the real store, `.venv/bin/mem`, n=15:
  **139 ms** median before (132 to 149, libyaml), **126 ms** after (126 to 130). Parsing
  alone, one pass over the store's 593 files: 9.6 ms with the stdlib reader against
  10.8 ms with pyyaml and libyaml.
- **The real plan.** In a scratch copy, it converts with 15 silos, approved, and
  `decisions()` unchanged (`445a7395…`). The plan drives 73 landed files and 12 summary
  items, all of them declined today, so the queue it feeds is empty either way. The live
  test therefore compares `landed()` and `_summary_items()` before declines, as well as the
  finished queue. The maintainer's store has not been converted yet. Until it is,
  `mem refine queue` stops with the conversion message. Expect that in
  `test_live_installed.py`.
- **Tests.** 346 pass on 3.12.11 and 3.13.7, and `-m live` passes apart from that one
  expected failure. Synthetic rejection and acceptance cases, each checked against pyyaml,
  are in `tests/test_frontmatter_subset.py`.
- **`uv.lock`.** Homebrew's `uv` 0.8.17 rewrites the lock from `revision = 5` to `3`, so it
  was re-locked with `uvx --from 'uv>=0.9' uv lock` (0.13.14). The only change is pyyaml
  moving to the dev group.
