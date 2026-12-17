# Self-verification: the retrospective

Run by `/memory-retro`. The human analogy the user used is sitting down and asking: are my
thoughts in order, am I forgetting things, should I optimize something. That is the right
frame. The difference is only speed.

Default cadence: monthly. That is a guess, and the first few runs should calibrate it.
`ROUTER.md` carries `last_retrospective:`, and the SessionStart hook prints one line when
it is overdue. That line is the trigger, so the retrospective does not depend on the user
remembering.

## The split: what the tool decides and what Claude decides

The tool handles what is mechanically checkable. Claude handles what needs judgment. The
split is deliberate, because a script that renders verdicts it cannot support produces
confident nonsense, and the old memories had already recorded that objection twice, as
feedback against manufactured insight.

**Tool, via `mem.py audit`:**

| Check | Catches |
|---|---|
| `no-frontmatter`, `missing-*`, `bad-*` | files that do not meet spec |
| `dangling-link`, `ambiguous-slug`, `orphan` | a broken link graph |
| `router-ghost`, `router-unlisted` | a router that disagrees with its directory |
| `override-target-missing`, `supersede-self`, `supersede-cycle`, `supersede-ambiguous` | a contradiction sitting quietly |
| `superseded-still-indexed` | a hand-written index still routing to the old word |
| `stale`, `stale-live` | memories past their window: INFO counts, not work (see *Verify-on-use* below). Never a `tier: record` |
| `obsolete-field` | a retired `verify:`/`expect:`/`unrunnable:` field; `mem fix --write` strips it |
| `template-placeholder` | a line of `MACHINE.md`, `GATES.md` or `ROUTER.md` still as the template had it |
| `budget-high`, `standing-cap` | an always-loaded layer near the hook's truncation limit, or past its file-count cap |
| `silo-workdir-gone` | memory for a directory that no longer exists |
| `silo-mixed-state` | a slug living in two homes |
| `silo-dangling`, `router-unknown-territory`, `territory-ref-unknown` | a territory renamed or archived while something still points at it |
| `possible-duplicate` | the same description in two territories. **A hint, not a verdict.** |

**Claude, reading the report:**

1. **Is verify-on-use happening?** See the section below. The retro does not check every
   memory's truth itself; sessions check a claim when they act on it.
2. **Is it still useful?** Some memories are true and will never be load-bearing again.
   True is not the same as worth loading.
3. **Was the router predictive?** For each memory used since the last retro: would its
   `description` have caused a session to open it at the right moment? If not, rewrite the
   description. This is the check that keeps the routers honest, and nothing else does it.
4. **Is a boundary wrong?** A territory doing two jobs wants splitting. A territory
   exporting more than about six facts probably has its boundary in the wrong place.
5. **Are there standing directives hiding in territories?** The `uv` rule lived in 11
   silos because it was globally true with nowhere global to live.
6. **What did I re-derive?** See below.

## Verify-on-use: what the retro measures

Since 2026-11-03 nothing verifies a memory in advance (format-spec, *Verification happens
on use*). The retro's job is to check that the mechanism is working, not to do its work
for it. Report three things:

- **Checks since the last retro**: `verified` events (`mem verified`, each with a note on
  what was checked) and supersedes, from `events/` and the store's history.
- **`live` memories past their window** (`stale-live` in the audit): a count, and the few a
  session is most likely to act on soon. Do not work the list; a memory past its window
  costs nothing until someone relies on it.
- **One question, answered from evidence**: did a session act on a stale claim since the
  last retro? A correction from the user, or a wrong turn traced to a memory, is the evidence.
  So is `mem events stats`' stale-write section: a join over the store's own events,
  listing each session that wrote a memory past its window (as the store's history held it
  when that session began) with no `mem verified` from that session. The join is exact; its
  input is not quite. Write and Edit events are, but a Bash write is the hook's inference
  (a writing command that names the file, whose mtime then moved), so `mem diff` a
  surprising hit before acting on it. It is a missed check, not a wrong edit. "No evidence" is a legitimate answer when it is empty.

**Zero `verified` events across two retros is the signal that the directive is not being
followed**, which is a problem with the directive or its placement, not a reason to go back
to verifying in advance. Reads are deliberately not tracked: a hook to count them is
infrastructure the simple version has not yet been shown to need.

## "Am I forgetting things?"

The highest-value question and the hardest to answer honestly.

The tempting approach is mining `~/.claude/history.jsonl` for rediscovery signals.
Assessed honestly: that detector would be fuzzy, repeated file reads are also just normal
work, and it would emit confident nonsense. So it is not the primary mechanism.

**The primary mechanism is capture at the moment it happens.** During any session, when
either of these occurs, it is the signal:

- Claude re-derives something a memory should have supplied.
- The user corrects Claude on something that was previously established.

`/memory-retro` asks the question directly while evidence is fresh: *what did I have to
work out this session that a memory should have told me?* An honest answer to that beats
any detector over transcripts.

Transcript analysis stays available as a labeled experiment. It makes no headline claims,
and a finding from it is `confidence: inferred` until confirmed.

## Who decides, and the shape of a run

The store is Claude's working memory, so Claude is the one who can tell what would make it
better. The maintainer's direction, 2026-12-08: if one session thought a split, a rewrite or
a fix was worth considering, the next session will too, so it should just be done. A retro
therefore surveys everything (audit, refine queue, judgment pass) into one plan, asks the
maintainer a single question (may it spend the time and tokens to fix this now?), and then
does all of it. Earlier it raised items one by one and a separate `/memory-refine` worked
them, which took three runs to close one loop.

Two things still go to the maintainer, in that same single prompt: an edit to a gate or
standing rule in an auto-loaded file, which auto mode refuses unless the maintainer names the
file, and a fact only the maintainer knows. Nothing is deleted outright; retiring a memory is
`mem archive`, which keeps it in `archive/` and in history.

## RETRO.md

The retrospective logs its own decisions, or it re-litigates them every month and stops
getting run.

    ## 2026-10-04

    Scanned: 163 files, 10 territories.

    ### Acted
    - gateway-adoption: a session acting on it found acme/gateway#123 merged; the memory
      said BLOCKED. Superseded with a SHIPPED memory.
    - Rewrote 3 descriptions that named a subject instead of a conclusion.

    ### Declined, with reasons
    - 23 `stale` findings in mine/misc. Those projects are dormant by choice, not rotted.
      Do not re-raise: dormancy is the expected state there.
    - possible-duplicate between chain/apps and chain/templates: read both, they are
      genuinely different facts about the same render. Not a duplicate.

    ### Pending
    - chain/templates still has no memory. Biggest content gap.

A later run reads the **Declined** sections and suppresses those findings. Anything
declined is declined with a reason, so a future session can tell whether the reason still
holds rather than guessing.

## What a good run looks like

Not zero findings. A store with zero findings is either brand new or not being used.

A good run means: the approved plan worked to the end, every error resolved or explicitly declined, at least one description rewritten to carry a conclusion, and an honest answer
to *"what did I re-derive?"* (the skill numbers it; do not cite a number here, because the
list has grown once already and a stale cross-reference is the exact failure this store is
about). If a run produces nothing under **Acted**, either the store is genuinely
healthy or the run was not honest, and the second is more likely.

## Failure modes to watch for in the system itself

- **The freshness report becomes noise.** If most memories sit `stale`, the volatility
  defaults are wrong, not the memories. Re-tune `STALE_AFTER`.
- **`standing/` creeps toward the cap.** The cap is 20 files and is hard on purpose.
  Hitting it means ranking, not raising.
- **The always-loaded layer overflows and nobody looks.** This one actually happened, on
  2026-10-02, and it is the sharpest illustration of why a retrospective must inspect
  *output* and not only reports. The layer sat ~19% past the hook's `MAX_CHARS` for roughly
  three weeks. The budget check dutifully reported a soft warn; three retrospectives read
  the warn and deferred, each reasonably, because a warn is by construction something that
  can wait. Meanwhile the hook was truncating its tail — and the tail of the injected order
  was `ROUTER.md`'s exports block, i.e. the binding gates. **Two general lessons:**
  - **A signal that does not change when the thing it guards begins to fail is worse than
    no signal**, because it converts a live defect into a recurring agenda item. The budget
    now reports an **error** past `MAX_CHARS`, not a louder warning.
  - **Never let the overflow policy be "drop whatever sorted last".** Assembly order has
    nothing to do with worth, so tail-truncation reliably sacrifices the most important
    thing if the most important thing happens to be written last. Degrade in a declared
    order, cheapest first, and make every degradation announce itself in-band.
  - **The output to look at has moved; the lesson has not.** Since 2026-11-03 the layer no
    longer travels in hook output: `~/.claude/rules/claude-hybrid-memory.md` imports
    `ALWAYS.md`, and the hook prints only `MEMORY STATUS`, so running the hook shows nothing
    about the layer. The output is now `ALWAYS.md` itself and whether it reached a session's
    context once and whole. The retro skill's procedure says how to check both.
- **Task state colonises an always-loaded file.** Directives acquire punch lists; the punch
  list outgrows the directive. It is paid in every session and is invisible in the audit,
  which only counts files and tokens. The retro's judgment pass asks about it directly.
- **A deferral to work that can never finish.** The 2026-11-03 retro declined 253 `stale`
  findings "until the refine queue has been worked", and the queue it pointed at could not
  be worked down: the retro handed the problem to refine, refine could not clear it, and
  the retro had been told not to look. **Decline a finding only with a reason that holds on
  its own, or a condition that will actually arrive** (a date, a named event). "Until X is
  done" is allowed only when X has an end.
- **A check that is mostly false positives.** Delete it. The wikilink extractor originally
  reported 11 dangling links of which 10 were Copier template delimiters, and a
  word-frequency "standing candidate" detector returned words like "how" and "2026". Both
  were fixed or removed rather than tuned. A category that is mostly noise trains everyone
  to ignore the category.
