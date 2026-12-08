# Queue item types

What each `mem refine queue` item type takes to drop, and the directive to give a subagent when
judging it means reading a large file. Design: `docs/fast-adoption.md` §8. Nothing in the
queue asks you to verify a memory.

| type | what dropping it takes | subagent directive |
|---|---|---|
| `standing-candidate`, `gate-candidate` | promote it, or link it to the directive that already covers it and supersede it, or decline it as project-specific. Promotion into `standing/` or `GATES.md` is a named-file question (SKILL.md, *Ask once*) | "Is this rule true outside its one project? Quote the line that says so, or say it is project-specific. Name any of these standing directives it duplicates: <list standing/>" |
| `description` | a description that states the conclusion | "Judge this description against this body. If it names a subject rather than stating the conclusion, write one line that does." |
| `split-candidate`, `shape` | see *Splits* below | "Propose a split: one state memory (what is true now) and dated records. List each file's slug, description and which lines go where. Drop nothing." |
| `split-decline-legacy` | run the `mem no-split` command its message gives | none: see *Splits* |
| `possible-duplicate` | merge and supersede, or decline: they say different things | "Do these two say the same thing? If so, which is newer and more complete?" |
| `superseded-still-indexed` | drop that line from the territory index (`mem supersede` does this itself since 2026-11-04, so a hit means the line was added by hand) | none: mechanical |
| `index-only` | archive it, if its index line already says everything | none: read it |
| `frontmatter-not-yaml` | quote the offending value | none: mechanical |
| `low-confidence`, `territory-hint` | a read, then a fix or a decline | none: read it |
| `description-long` | a description under 160 bytes that still states the conclusion | same as `description`, plus: "in at most 160 bytes" |
| `index-degraded` | the full index back: shorten the longest descriptions, split records out of a crowded group, or propose restructuring the territory | none: `mem render --check T` names the steps it took; work the `description-long` items in that territory first |
| `index-over-cap`, `memories-over-cap`, `memories-over-target` | a shorter hand-written head or MEMORIES section, or a restructure step (`/memory-restructure`) in the plan | none: read the index |
| `field-invalid`, `missing-kind`, `harness-frontmatter` | the value from the vocabulary in format-spec (a missing `group:` takes one of the territory's `groups:`); `mem fix --write` flattens harness frontmatter | none: mechanical |
| `budget-high` | the always-loaded layer back under the soft warn: task state moved out (judgment question 6), or other content trimmed (an edit in `standing/` is a named-file question); `mem budget --json` gives the per-file breakdown | none: read the breakdown |
| `budget-always-stale` | `mem render` | none: mechanical |

## The index budget

The index-size items (`index-degraded`, `description-long`, the `*-over-cap` types) are the only
place index size is worked. Render fits every index under the harness's limit by itself,
degrading its own output and never a memory's description, so nothing on other items needs
trimming to make room. An index being full is never the reason to shorten a description:
those items want a better description, not merely a shorter one.

## Splits

`split-candidate` ranks files over 10 KB, weighted by accretion markers and by how often
events show them read; `shape` flags a migrated file that reads as a build diary, dated
snapshot or accretion. For each, decide *why* it is that big and whether it should be
separate memories. You are the one who reads these files, so the call is yours. "It is big" is
not a reason to split and "splitting is fiddly" is not a reason to decline: the test is whether
the parts would ever be read apart.

Already declined? Files with `splittable: no` are one `split-declined` INFO line, not a
question.

- **Split:** often one short state memory plus dated `tier: record` memories, the original
  kept by git (format-spec, *Version chains* and *state vs records*). The plan line names
  the files it will make.
- **Stays whole:** `mem no-split <slug> -m "<reason>"`. That writes
  `splittable: "no until N KB: <reason>"` and the audit stops asking until the file grows past
  N KB.
- **Grew past the ceiling:** the message quotes the old reason. If it still holds, the same
  command raises the ceiling; if not, split it.
- **`split-decline-legacy`:** a split declined in an old RETRO.md as a
  `refine:split-candidate:` key that never reached the file. Its message is the exact
  `mem no-split` command with the reason already in it. Run it, leave the old RETRO.md line
  as history, and report how many you migrated.
