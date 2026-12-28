---
name: memory-retro
description: Clean up the Claude memory store - survey it (audit, refine queue, the judgment pass on whether memories are true, useful and findable), ask once to go ahead, then fix all of it. Use when the user asks to clean up or refine memory or work the queue, when the SessionStart hook says the retrospective is overdue, after a migration lands, or when memory feels stale or wrong.
---

# memory-retro

The store is your memory: you are the one who reads it, so you are the one who judges what
would make it better. A retro surveys everything that needs fixing, asks the user **one**
question (may I spend the time and tokens to fix this now?), then fixes all of it and records
what it did. If one session thought a change was worth considering, the next session will too,
so the default for anything you find is to fix it, not to raise it.

The first retro after a migration is also that migration's refine pass (fast-adoption stage 5).

Read `docs/self-verification.md` first; it defines the split between what the tool decides
and what you decide. Read `docs/format-spec.md` before writing any field.

## 1. Measure

    mem audit
    mem events stats --since <last_retrospective>
    mem audit --scan store | grep stale-live   # one grouped line: the count is its `xN`
    tail -5 "$(mem env store)/ALWAYS.md"
    mem refine queue                           # rebuild it; prints the head (--json for all)

Read the Declined sections of previous `RETRO.md` runs. A finding declined with a reason that
still holds is not raised again.

**Verify-on-use.** Claims are checked when a session acts on them (format-spec, *Verification
happens on use*); the retro measures whether that is happening (`docs/self-verification.md`,
*Verify-on-use: what the retro measures*). Collect the `verified` count with a few of their
notes, the `stale-live` count, and the last section of `mem events stats`, *written while past
window, no `mem verified` from that session*: each line is a session that edited a memory past
its window and never ran `mem verified` on it. Open the few `live` ones and check whether the
claim held; a claim that drifted goes in the plan. Zero `verified` events across two retros is
a finding about the directive. The retro checks no claims in bulk.

**The `tail` is the step a retrospective skips.** In Claude Code the layer reaches a session
through `~/.claude/rules/claude-hybrid-memory.md`, which imports `ALWAYS.md`; the SessionStart
hook prints only the short `MEMORY STATUS` block. In Antigravity the SessionStart hook hands
over `ALWAYS.md` itself, after that block. `mem audit` covers the numbers
(`budget-not-imported`, `budget-imported-twice`, `budget-always-stale`, `budget-truncating`).
Then look: this session is itself a fresh session, so check that the lines `tail` printed are
in your own context, once. On 2026-10-02 the layer had been ~19% past `MAX_CHARS` for three
weeks; three retrospectives read the soft warn and deferred, and the end of `ROUTER.md`, where
the gates lived, never reached a session. Looking is the safeguard.

## 2. Survey: build the plan

Everything you would change goes into one plan. Sources:

- **Every queue item.** What each type takes to drop, and its subagent directive, is in
  [`queue-items.md`](queue-items.md): read it now. Decide each item; when deciding means
  reading a large file, hand it to a subagent (in Claude Code, an Agent with `model: sonnet`)
  with the type's directive, and read only the answer.
- **Every audit WARN and ERROR** not declined with a reason that still holds. A warning that
  bothers you is a fix. A whole category that is never worth acting on is a defect in the
  tool: the plan records it as a repo fix (a `meta/claude-memory` memory, like the
  `retro-*-repo-fixes` ones) rather than declining it every month.
- **The judgment pass**, below.

Each plan line is one change, written as what you will do: "split `x` into a state memory
plus 3 records", "rewrite `y`'s description to state the conclusion", "archive `z`: its index
line already says everything". The survey is done when every queue item, every live warning
and every judgment question has a plan line or a decline with its reason.

### The judgment pass

1. **Is verify-on-use happening?** The numbers from step 1.
2. **Still useful?** True is not the same as worth loading. A memory never read across months
   of `mem events stats` is an archive candidate, with the parked-repo caveat: absence of use
   is not proof of uselessness.
3. **Was the router predictive?** For memories used since the last retro: would the
   `description` have made a session open it at the right moment? If not, rewrite it. A
   user's "check your memory, it's in a different area" in this session is direct evidence of
   a miss: the fix is a `consumes:` link or a ROUTER `PULL WHEN` clause.
4. **Is a boundary wrong?** A territory doing two jobs wants splitting; more than about six
   exports means the boundary is misplaced. The fix is a `/memory-restructure` step in the plan.
5. **Standing directives hiding in territories?** The `uv` rule lived in 11 silos because it
   was globally true with nowhere global to live.
6. **Is anything in the always-loaded layer task state?** The more expensive inverse of 5,
   paid in every session. Punch lists, open-item tables, rescan commands and "still to do"
   blocks are work tracking that drifted into an always-loaded file; one grew to 23% of the
   layer and crowded out the gates. **A standing directive states what is always true.** When
   it starts tracking what is open, split it: the rule stays, the state moves to a territory,
   and the directive becomes a pointer.
7. **What did I re-derive?** From direct evidence only: something re-derived that a memory
   should have supplied, or a user correction on something previously established. No
   evidence means `unknown`, a legitimate answer. Never build or run a transcript-mining
   detector over the transcript history (`~/.claude/history.jsonl` or your agent's) for it:
   repeated reads are normal work, so it emits confident nonsense
   (`feedback-no-manufactured-insight`, `feedback_approach`). Anything inferred gets
   `confidence: inferred` and is labeled as your hypothesis.

## 3. Ask once

Show the plan as a numbered checklist grouped by kind (splits, descriptions, merges, archives,
promotions, field fixes, repo fixes), each line one change, with a size: how many changes, how
many need a subagent, and a rough sense of the time. Then ask the user once (with
`AskUserQuestion` in Claude Code, `ask_question` in Antigravity, or plain text if unavailable):

- **Go ahead?** Options: fix all of it (recommended); only the mechanical fixes; not now.
  "Not now" still records the plan in RETRO.md under Pending, so the next run starts from it.

Two kinds of thing ride along in the **same** call, as extra questions, and nowhere else:

- **A gate or standing rule in an auto-loaded file** (`GATES.md`, `standing/`, a territory
  `MEMORY.md` gate). Auto mode refuses these edits unless the user names the file
  (`gate-edits-need-named-go-ahead`), so give it its own question whose option label names the
  file, with the exact replacement text in the preview. If the edit is still refused, give the
  user the text and ask them to type the go-ahead naming the file; do not route around it.
- **A fact only the user knows** that a plan line depends on. Search the store first: on
  2026-11-03 a retro asked whether the Character-Tools work had landed, and `cards/clients`
  already recorded it. A question the store can answer is not a question.

Everything else is your call, and the plan line is the whole of the user's involvement in it.

## 4. Fix it

Work the plan top to bottom. Per line:

1. **Write it.** Edit the file at the path `mem show` prints. A new memory (a split's records,
   say) goes through `mem new`; one that replaces another goes through
   `mem supersede <old> <new>`, never an in-place rewrite of the old. Retiring a memory is
   `mem archive <slug> --why "<your reason>"`, dry run then `--write`, which keeps it in
   `archive/` and in history; nothing is deleted outright.
2. **Rebuild the queue** (`mem refine queue`) after a queue item and check that it dropped. If
   it didn't, the fix missed.
3. **Tick the line** in the checklist as you go, so the user can see progress.

Done means every plan line is ticked, or carries the one-line reason it could not be done.

## Declining

A decline is a decision that something stays as it is, with a reason that holds on its own or
names a condition that will arrive. "Until X is done" is allowed only if X has an end: the
2026-11-03 run declined 253 findings "until the refine queue has been worked", and that queue
could not be. Hard is not a reason. Where it goes:

- **A queue item:** this run's RETRO.md, under **Declined, with reasons**, as
  ``- `refine:<key>` — <reason>``. The backticked key is what suppresses it.
- **A split:** on the file, `mem no-split <slug> -m "<reason>"` (see *Splits* in
  `queue-items.md`).
- **Anything else:** a line under **Declined, with reasons**.

## Finish

    mem refine queue --limit 0          # queue length after
    mem render && mem audit --scan store --refine

No new audit errors. Append a dated section to the store's `RETRO.md` with **Acted** (the
ticked plan), **Declined, with reasons**, **Pending** (only what the user chose to defer, or a
line that could not be done), the queue length before and after, the verify-on-use numbers,
and the answer to question 7. Update `last_retrospective:` in `ROUTER.md`, which silences the
hook's overdue line.

Report to the user in a few lines: what changed, what was declined and why, and anything still
waiting. The store commits itself (in Claude Code at session end, in Antigravity at the end
of each turn); with neither hook, run `mem render && mem commit`.
