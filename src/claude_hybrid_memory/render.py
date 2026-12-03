"""Rendered territory indexes (direction §6, Phase 4): the MEMORIES section of a territory's
MEMORY.md, generated from the memories themselves.

The harness auto-loads only the first 200 lines of MEMORY.md, and a hand-written index
grows a line per memory until it hits that cap (console/tools sat at 195). Rendering makes
the index a function of the markdown: each memory's `description:` is its line, its
`group:` places it under a heading, and the territory's own `groups:` frontmatter orders
the headings. Everything outside the markers stays hand-written and is never touched.

    <!-- mem:render begin ... -->
    Each name below is `<name>.md` beside this file.
    ### Group
    - slug: description
    - Records: a b
    <!-- mem:render end -->

A line names its memory bare. Every memory sits beside its index, so `[slug](slug.md)` said
the slug twice and spent 3.4 KB of console/tools' 19 KB section doing it; the one header
line says where the files are instead. Readers take both forms (spec.index_entry).

What does not get a line of its own:
  - a superseded memory: dropped, since the memory superseding it is the current word;
  - a `tier: record` or `status: HISTORICAL` memory: one compact line per group, so it
    stays reachable from the index at a fraction of the lines. (direction §6 says records stay
    out "unless hot"; that needs read counts, which wait for Phase 2's events.)

A description longer than 160 bytes is cut at a word boundary with "…" on its index line:
an index directs to its memory, it does not stand in for it. The `description:` itself is
never touched; one that needs cutting is a `description-long` refine item.

Budget: render owns it. The harness loads the first 200 lines / 25,000 bytes, so every
render fits the whole file under BYTE_TARGET / LINE_TARGET (a kilobyte and ten lines of
margin, so one hand-written Write cannot tip the harness's own "rewrite the index" error).
Lines and bytes are separate problems, and only some steps help each: cutting descriptions
saves bytes and no lines. So render walks the line steps, and within each the byte steps,
and keeps the first that fits:
  lines  1. each group's records line merged into one `Records:` line at the end;
         2. that line dropped for a pointer at `mem find`;
         3. groups collapsed to a `Names:` line, from the bottom up (Other first, then
            `groups:` in reverse);
  bytes  descriptions cut to 120, then 80 bytes.
console/tools on 2026-11-01 was over on lines and not bytes: one step 1, no cut.
A session writing memories never sees any of this: the size findings (`index-degraded`,
`description-long`, the caps) are refine-only, shown by `mem render --check`, `mem audit
--refine` and the refine queue, and never by a plain `mem audit` (spec REFINE_CODES). Fixing
the memories so the index stops degrading is a refinement pass's job, not the writer's.

An entry line for one of the territory's own memories BELOW the end marker is taken into
the section: the harness's auto-memory writes a file and then appends a pointer to
MEMORY.md, and through a migrated silo's symlink that append lands after the end marker
(cbz-tagger, 2026-10-23). Left there, the next render would list the memory twice.

ROUTER.md is hand-written except for the `(N)` after a territory's name on its line, which
counts that territory's memory files. Rendering keeps it true; nothing else did, and six
territories had drifted by 2026-10-23.

Adoption (`--adopt`) is the one-off migration of a hand-written index. The dry run lists
every hand-written line whose words the description lacks. That is for information:
the description carries the meaning, and a detail it drops is a read of the memory away.
"""

from __future__ import annotations

import fnmatch
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from claude_hybrid_memory.findings import ERROR, INFO, WARN, Finding
from claude_hybrid_memory.spec import LINK_ENTRY_RE, index_entry
from claude_hybrid_memory.store import load_file, parse_frontmatter

BEGIN = "<!-- mem:render begin"
END = "<!-- mem:render end -->"
BEGIN_LINE = (
    f"{BEGIN}: generated from each memory's description and group; "
    "edit those, then `mem render` -->"
)
LINE_CAP = 200  # the harness loads only the first 200 lines
BYTE_CAP = 25_000  # and at most 25 KB (format-spec.md)
BYTE_WARN = 24_000  # a kilobyte short of it: room for a few more lines, not many
BYTE_TARGET = 24_000  # what every render fits the whole file under
LINE_TARGET = 190
LINE_DESC = 160  # bytes of description per index line; longer is cut at a word, with …
DESC_STEPS = (LINE_DESC, 120, 80)
MEM_WARN = 100  # lines of the MEMORIES section itself: the ideal ceiling
MEM_CAP = 150  # and the hard one; the hand-written head above it is not counted
OTHER = "Other"
RECORDS = "Records"  # a records line: the names of a group's `tier: record` memories
NAMES = "Names"  # a collapsed group: every name, no descriptions
HEADER = "Each name below is `<name>.md` beside this file."

SECTION_RE = re.compile(r"^## MEMORIES\b.*$", re.M)
ENTRY_RE = LINK_ENTRY_RE  # the link form only; index_entry reads both


@dataclass
class Entry:
    slug: str
    file: str
    description: str
    group: str | None
    compact: bool  # a record or HISTORICAL: one shared line per group


@dataclass
class Territory:
    name: str
    index: Path
    entries: list[Entry]
    groups: list[str]  # the order from MEMORY.md frontmatter
    superseded: list[str] = field(default_factory=list)


def one_line(s) -> str:
    return " ".join(str(s or "").split())


def load(root: Path, name: str, superseded: set[str] | None = None) -> Territory:
    """A territory's memories as the render sees them. `superseded` is store-relative
    paths; computed from the whole store when not given, since a chain can cross
    territories."""
    from claude_hybrid_memory.audit.relations import store_graph

    d = root / "territories" / name
    if superseded is None:
        superseded = store_graph(root).superseded()
    entries, gone = [], []
    for f in sorted(d.glob("*.md")):
        if f.name in ("MEMORY.md", "EXPORTS.md"):
            continue
        m = load_file(f, "store", name)
        if f"territories/{name}/{f.name}" in superseded:
            gone.append(m.slug)
            continue
        tier = one_line(m.meta.get("tier")).lower()
        status = one_line(m.meta.get("status")).upper()
        entries.append(
            Entry(
                m.slug,
                f.name,
                one_line(m.meta.get("description")),
                one_line(m.meta.get("group")) or None,
                tier == "record" or status == "HISTORICAL",
            )
        )
    meta, _, _ = parse_frontmatter((d / "MEMORY.md").read_text(encoding="utf-8", errors="replace"))
    groups = meta.get("groups") or []
    groups = [one_line(g) for g in groups] if isinstance(groups, list) else []
    return Territory(name, d / "MEMORY.md", entries, groups, gone)


def clip(s: str, limit: int = LINE_DESC) -> str:
    """`s` in at most `limit` UTF-8 bytes, cut at a word boundary and ended with "…". An
    index line directs to its memory; it does not stand in for it, so the whole description
    stays in the file and only the line is short."""
    if len(s.encode()) <= limit:
        return s
    room = limit - len("…".encode())
    head = s.encode()[:room].decode(errors="ignore")
    if " " in head and not s[len(head)].isspace():
        head = head.rsplit(" ", 1)[0]
    return head.rstrip(" ,;:—–-(") + "…"


@dataclass(frozen=True)
class Degrade:
    """How far a render stepped down to fit (module docstring, Budget)."""

    desc: int = LINE_DESC
    records: str = "group"  # group | one (line) | none (a pointer)
    names_only: tuple[str | None, ...] = ()  # groups collapsed, None being Other

    @property
    def none(self) -> bool:
        return self == FULL

    def describe(self) -> str:
        bits = []
        if self.desc < LINE_DESC:
            bits.append(f"descriptions cut to {self.desc} bytes")
        if self.records == "one":
            bits.append("records on one line")
        elif self.records == "none":
            bits.append("records not listed")
        if self.names_only:
            bits.append(
                f"{len(self.names_only)} group(s) names only: "
                + ", ".join(g or OTHER for g in self.names_only)
            )
        return "; ".join(bits)


def _order(t: Territory) -> tuple[dict[str | None, list[Entry]], list[str | None], bool]:
    by: dict[str | None, list[Entry]] = {}
    for e in t.entries:
        by.setdefault(e.group, []).append(e)
    named = [g for g in by if g is not None]
    order: list[str | None] = [g for g in t.groups if g in by]
    order += sorted(g for g in named if g not in t.groups)
    if None in by:
        order.append(None)
    return by, order, bool(named)


FULL = Degrade()


def render_section(t: Territory, d: Degrade = FULL) -> str:
    """The text between the markers."""
    by, order, headed = _order(t)
    lines = []
    for g in order:
        if headed:
            lines.append(f"### {g or OTHER}")
        es = sorted(by[g], key=lambda e: e.slug)
        full = [e for e in es if not e.compact]
        compact = [e for e in es if e.compact] if d.records == "group" else []
        if g in d.names_only:
            lines.append(f"- {NAMES}: " + " ".join(e.slug for e in full + compact))
            continue
        lines += [f"- {e.slug}: {clip(e.description, d.desc)}" for e in full]
        if compact:
            lines.append(f"- {RECORDS}: " + " ".join(e.slug for e in compact))
    records = sorted(
        e.slug
        for e in t.entries
        if e.compact and (e.group not in d.names_only or d.records == "none")
    )
    if d.records == "one" and records:
        lines.append(f"- {RECORDS}: " + " ".join(records))
    elif d.records == "none" and records:
        lines.append(
            f"- ({len(records)} records not listed: `mem find <terms> --territory {t.name}`)"
        )
    return "\n".join([HEADER, *lines]) + "\n" if lines else ""


def ladder(t: Territory):
    """Every Degrade in the order render tries them: the line steps, and within each the
    byte steps, mildest first."""
    _, order, _ = _order(t)
    steps = [("group", ()), ("one", ()), ("none", ())]
    gone: tuple[str | None, ...] = ()
    for g in reversed(order):
        gone += (g,)
        steps.append(("none", gone))
    for records, names_only in steps:
        for desc in DESC_STEPS:
            yield Degrade(desc, records, names_only)


def fits(text: str) -> bool:
    return len(text.encode()) <= BYTE_TARGET and nlines(text) <= LINE_TARGET


def fit(t: Territory, before: str, after: str) -> tuple[str, Degrade]:
    """The mildest section that fits `before + section + after` under the target, or the
    most collapsed one when none does (the hand-written head alone is too big)."""
    for d in ladder(t):
        section = render_section(t, d)
        if fits(before + section + after):
            return section, d
    return section, d


def markers(text: str) -> tuple[int, int] | None:
    """(start, end) offsets of the rendered body: just past the begin line, and the start
    of the end line. None when the file has never been adopted."""
    b = text.find(BEGIN)
    if b == -1:
        return None
    start = text.find("\n", b) + 1
    end = text.find(END, start)
    if start == 0 or end == -1:
        return None
    return start, end


def rendered(root: Path) -> list[str]:
    """Territories whose MEMORY.md carries the markers."""
    tdir = root / "territories"
    if not tdir.is_dir():
        return []
    return [
        p.parent.relative_to(tdir).as_posix()
        for p in sorted(tdir.rglob("MEMORY.md"))
        if markers(p.read_text(encoding="utf-8", errors="replace"))
    ]


def members(index: Path) -> set[str]:
    """The memory files a territory's MEMORY.md is the index of."""
    return {f.name for f in index.parent.glob("*.md") if f.name not in ("MEMORY.md", "EXPORTS.md")}


def hand_entries(text: str, own: set[str]) -> tuple[str, list[str]]:
    """`text` past the end marker without its entry lines for `own` files, and those files.
    The rest of the tail is hand-written and stays as it is."""
    end = text.find(END) + len(END)
    keep, took = [], []
    for ln in text[end:].split("\n"):
        e = index_entry(ln)
        if e and e[0] in own:
            took.append(e[0])
        else:
            keep.append(ln)
    tail = "\n".join(keep)
    return text[:end] + (tail if tail.strip() else "\n"), took


def render(
    root: Path, name: str, write: bool = True, superseded: set[str] | None = None
) -> tuple[str, str]:
    """(current text, rendered text) of an adopted territory's MEMORY.md; writes when
    they differ and `write` is set."""
    text, new, _, _ = render_full(root, name, write, superseded)
    return text, new


def render_full(
    root: Path, name: str, write: bool = True, superseded: set[str] | None = None
) -> tuple[str, str, Degrade, Territory]:
    """`render`, plus how far it had to step down and the territory it read."""
    t = load(root, name, superseded)
    text = t.index.read_text(encoding="utf-8")
    rest, _ = hand_entries(text, members(t.index))
    head, tail = markers(text), markers(rest)
    if head is None or tail is None:
        raise ValueError(f"{t.index} has no mem:render markers; it is not adopted")
    s, e = head[0], tail[1]
    section, d = fit(t, text[:s], rest[e:])
    new = text[:s] + section + rest[e:]
    if write and new != text:
        t.index.write_text(new, encoding="utf-8")
    return text, new, d, t


ROUTER_COUNT_RE = re.compile(r"^(- (?P<t>[a-z0-9-]+(?:/[a-z0-9-]+)+) )\((?P<n>\d+)\)", re.M)


def router_counts(root: Path, write: bool = True) -> list[tuple[str, int, int]]:
    """(territory, ROUTER.md's count, real count) for every count that is wrong; rewrites
    them when `write` is set. A line with no count, or naming no territory, is left alone."""
    f = root / "ROUTER.md"
    if not f.is_file():
        return []
    text = f.read_text(encoding="utf-8")
    wrong = []

    def fix(m: re.Match) -> str:
        d = root / "territories" / m.group("t")
        if not (d / "MEMORY.md").is_file():
            return m.group(0)
        n = len(members(d / "MEMORY.md"))
        if n == int(m.group("n")):
            return m.group(0)
        wrong.append((m.group("t"), int(m.group("n")), n))
        return f"{m.group(1)}({n})"

    new = ROUTER_COUNT_RE.sub(fix, text)
    if write and new != text:
        f.write_text(new, encoding="utf-8")
    return wrong


def render_all(root: Path) -> list[str]:
    """Re-render ROUTER.md's counts, then ALWAYS.md (which carries ROUTER.md), then every
    adopted territory; the names of those that changed."""
    from claude_hybrid_memory.audit.relations import store_graph
    from claude_hybrid_memory.hooks import session_start

    changed = ["ROUTER.md"] if router_counts(root) else []
    if session_start.write_always(root):
        changed.append(session_start.ALWAYS)
    names = rendered(root)
    if not names:
        return changed
    sup = store_graph(root).superseded()
    for n in names:
        old, new = render(root, n, True, sup)
        if old != new:
            changed.append(n)
    return changed


def check(root: Path, names: list[str] | None = None) -> list[Finding]:
    """Every territory index against the harness cap; every adopted one against its render;
    and, on a whole-store check, ALWAYS.md against the layer it is rendered from."""
    from claude_hybrid_memory.audit.relations import store_graph
    from claude_hybrid_memory.hooks import session_start

    out = []
    always = root / session_start.ALWAYS
    want = session_start.layer(root)
    # a missing ALWAYS.md is `mem budget`'s to report; the hook writes one at session start
    if not names and want and always.is_file() and session_start.read(always) + "\n" != want:
        out.append(
            Finding(
                WARN,
                "render-stale",
                str(always),
                "differs from MACHINE.md + GATES.md + standing/ + ROUTER.md as "
                "they are now, so sessions load an old layer; `mem render` "
                "rewrites it",
            )
        )
    tdir = root / "territories"
    if not tdir.is_dir():
        return out
    if not names:
        out += check_router(root)
    adopted = set(rendered(root))
    sup = store_graph(root).superseded() if adopted else set()
    for p in sorted(tdir.rglob("MEMORY.md")):
        name = p.parent.relative_to(tdir).as_posix()
        if names and name not in names:
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        if name in adopted:
            for f in hand_entries(text, members(p))[1]:
                out.append(
                    Finding(
                        WARN,
                        "index-hand-entry",
                        str(p.parent / f),
                        "listed by hand below the rendered section, as the "
                        "harness's auto-memory appends it; `mem render` takes it "
                        "in from the memory's description",
                    )
                )
            _, new, d, t = render_full(root, name, False, sup)
            if new != text:
                out.append(
                    Finding(
                        WARN,
                        "render-stale",
                        str(p),
                        "the rendered MEMORIES section differs from what the "
                        "memories say now (a description or group changed, or "
                        "the section was hand-edited); `mem render` rewrites it",
                    )
                )
            if not d.none:
                out.append(
                    Finding(
                        INFO,
                        "index-degraded",
                        str(p),
                        f"rendered {d.describe()} to fit {BYTE_TARGET:,} bytes / "
                        f"{LINE_TARGET} lines; shorten descriptions, split records "
                        "out, or restructure the territory to get the full index "
                        "back",
                    )
                )
            out += long_descriptions(t)
            if t.groups:
                out += [
                    Finding(
                        INFO,
                        "field-invalid",
                        str(p.parent / e.file),
                        f"no `group:`, so it is listed under {OTHER}; give it one of "
                        f"{name}'s groups",
                    )
                    for e in t.entries
                    if e.group is None
                ]
            text = new
        elif names:
            # Named and silent before (eval 2026-11-04), while a plain render of the same
            # territory refused it. A hand-written index is where `mem new` cannot honour
            # --group. Only when named: a whole-store check stays about rendered indexes.
            out.append(
                Finding(
                    INFO,
                    "index-not-rendered",
                    str(p),
                    f"hand-written: `mem new -g` cannot file into it; "
                    f"`mem render {name} --adopt` previews the migration",
                )
            )
        out += budget(p, text)
    return out


def long_descriptions(t: Territory) -> list[Finding]:
    """A description render has to cut even at full size: a refine item, since the cut line
    loses whatever the end of the description said."""
    d = t.index.parent
    return [
        Finding(
            INFO,
            "description-long",
            str(d / e.file),
            f"description is {len(e.description.encode())} bytes; its index line is "
            f"cut at {LINE_DESC}. Say the conclusion in fewer words",
        )
        for e in t.entries
        if not e.compact and len(e.description.encode()) > LINE_DESC
    ]


_TNAME = r"[A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+)+"
ROUTER_ENTRY_RE = re.compile(rf"^- (?P<names>{_TNAME}(?:,\s*{_TNAME})*)(?: \(\d+\))? :")
# A router entry for a territory with no MEMORY.md yet says this, so it reads as a plan
# rather than a line left behind by a rename or an archive.
PLANNED = "NOT YET WRITTEN"


def router_entries(text: str) -> dict[str, str]:
    """Territory name -> its whole ROUTER.md entry, continuation lines included."""
    out: dict[str, str] = {}
    lines = text.splitlines()
    for i, line in enumerate(lines):
        m = ROUTER_ENTRY_RE.match(line)
        if not m:
            continue
        entry = [line]
        for nxt in lines[i + 1 :]:
            if not nxt.startswith((" ", "\t")):
                break
            entry.append(nxt)
        for name in re.split(r",\s*", m.group("names")):
            out[name] = "\n".join(entry)
    return out


def check_router(root: Path) -> list[Finding]:
    """Every territory is on the map, the map names only territories that exist (or says
    they are planned), and the map's counts are true. A territory's `consumes:` and
    `consumed_by:` are held to the same rule, since a rename strands them silently."""
    f = root / "ROUTER.md"
    if not f.is_file():
        return []
    text = f.read_text(encoding="utf-8")
    tdir = root / "territories"
    out = []
    for p in sorted(tdir.rglob("MEMORY.md")):
        name = p.parent.relative_to(tdir).as_posix()
        if not re.search(rf"(?<![\w/-]){re.escape(name)}(?![\w/-])", text):
            out.append(
                Finding(
                    ERROR,
                    "router-missing-territory",
                    str(p),
                    f"{name} is not in ROUTER.md, so no session outside its own "
                    "repos can find it; add a line under its area",
                )
            )
    entries = router_entries(text)
    planned = set()
    for name, entry in sorted(entries.items()):
        if (tdir / name / "MEMORY.md").is_file():
            continue
        if PLANNED in entry:
            planned.add(name)
            out.append(
                Finding(
                    INFO, "router-planned-territory", str(f), f"{name} is on the map as {PLANNED}"
                )
            )
        else:
            out.append(
                Finding(
                    ERROR,
                    "router-unknown-territory",
                    str(f),
                    f"{name} has no territories/{name}/MEMORY.md; fix the line "
                    f"if it moved or was archived, or say {PLANNED} if it is "
                    "planned",
                )
            )
    indexes = sorted(tdir.rglob("MEMORY.md"))
    names = [p.parent.relative_to(tdir).as_posix() for p in indexes]
    for p in indexes:
        meta, _, _ = parse_frontmatter(p.read_text(encoding="utf-8", errors="replace"))
        for key in ("consumes", "consumed_by"):
            v = meta.get(key)
            refs = v if isinstance(v, list) else re.split(r",\s*", str(v or ""))
            for ref in (str(r).strip() for r in refs):
                if not ref or ref == "none" or fnmatch.filter(names, ref):
                    continue
                if ref in planned:
                    out.append(
                        Finding(
                            INFO,
                            "territory-ref-planned",
                            str(p),
                            f"{key}: {ref}, which the router marks {PLANNED}",
                        )
                    )
                else:
                    out.append(
                        Finding(
                            ERROR,
                            "territory-ref-unknown",
                            str(p),
                            f"{key}: {ref}, which is not a territory; it moved, "
                            "was archived, or needs a router entry",
                        )
                    )
    for t, was, n in router_counts(root, write=False):
        out.append(
            Finding(
                WARN,
                "router-count",
                str(f),
                f"{t} says ({was}), has {n} memories; `mem render` corrects it",
            )
        )
    return out


def nlines(text: str) -> int:
    return text.count("\n") + (bool(text) and not text.endswith("\n"))


def memory_lines(text: str) -> int:
    """Lines of the `## MEMORIES` section, up to the next `## ` heading. The gates and
    contract above it are the territory's own business and are not budgeted here."""
    m = SECTION_RE.search(text)
    if not m:
        return 0
    nxt = re.search(r"^## ", text[m.end() :], re.M)
    return nlines(text[m.start() : m.end() + nxt.start() if nxt else len(text)])


def budget(p: Path, text: str) -> list[Finding]:
    """Size findings for one index. All refine-only (spec.REFINE_CODES): a session writing
    memories is never asked to make room, and never errors for it."""
    lines, size = nlines(text), len(text.encode())
    out = []
    if lines > LINE_CAP or size > BYTE_CAP:
        out.append(
            Finding(
                WARN,
                "index-over-cap",
                str(p),
                f"{lines} lines, {size:,} bytes: the harness loads only the first "
                f"{LINE_CAP} lines / {BYTE_CAP:,} bytes, so the tail is never seen",
            )
        )
    if not out and size > BYTE_WARN:
        out.append(
            Finding(INFO, "index-near-cap", str(p), f"{size:,} of the harness's {BYTE_CAP:,} bytes")
        )
    mem = memory_lines(text)
    if mem > MEM_CAP:
        out.append(
            Finding(
                WARN,
                "memories-over-cap",
                str(p),
                f"the MEMORIES section is {mem} lines, over the {MEM_CAP}-line cap",
            )
        )
    elif mem > MEM_WARN:
        out.append(
            Finding(
                INFO,
                "memories-over-target",
                str(p),
                f"the MEMORIES section is {mem} lines, over the {MEM_WARN}-line target",
            )
        )
    return out


# --- adoption --------------------------------------------------------------------------

STOP = set(
    """a an and the of to in on at by for from with without into onto is are was
were be been it its this that these those as or not no but so if then than via per all any
every one only just also still now here there what which who how why when where do does
did can never""".split()
)
WORD_RE = re.compile(r"[a-z0-9][a-z0-9._/-]*[a-z0-9]|[a-z0-9]")


def words(s: str) -> list[str]:
    out = []
    for w in WORD_RE.findall(s.lower().replace("`", " ").replace("*", " ")):
        if w in STOP or len(w) < 2 or len(w) < 3 and not w.isdigit():
            continue
        out.append(w)
    return list(dict.fromkeys(out))


def _stem(w: str) -> str:
    return w[:-1] if len(w) > 3 and w.endswith("s") else w


def uncovered(index: str, description: str) -> list[str]:
    """Words of the index line the description lacks. A hyphenated word counts as present
    whole ("keep-list") or by all of its parts ("keep list"), and the other way round."""
    have = set()
    for w in words(description):
        have.add(_stem(w))
        have.update(_stem(x) for x in w.split("-") if x)
    return [
        w
        for w in words(index)
        if _stem(w) not in have and not all(_stem(x) in have for x in w.split("-") if x)
    ]


@dataclass
class Line:
    group: str | None
    title: str
    file: str
    gloss: str
    slug: str = ""
    description: str = ""
    missing: list[str] = field(default_factory=list)


@dataclass
class Adoption:
    territory: str
    groups: list[str]
    lines: list[Line]
    prose: list[str]  # non-entry lines in the section, which a render drops
    ghosts: list[str]  # index links to files that do not exist
    unlisted: list[str]  # memories with no index line: they land under Other
    superseded: list[str]
    before: int
    after: str  # the whole MEMORY.md as --write would leave it
    compact: list[str]

    @property
    def after_lines(self) -> int:
        return self.after.count("\n")


def parse_section(text: str) -> tuple[int, int, list[Line], list[str]] | None:
    """The hand-written `## MEMORIES` section: its span, entries and leftover prose."""
    m = SECTION_RE.search(text)
    if not m:
        return None
    nxt = re.compile(r"^## ", re.M).search(text, m.end())
    end = nxt.start() if nxt else len(text)
    group, lines, prose = None, [], []
    for ln in text[m.end() : end].splitlines():
        if ln.startswith("### "):
            group = ln[4:].strip()
        elif e := index_entry(ln):
            lines.append(Line(group, e[1], e[0], e[2]))
        elif ln.strip():
            prose.append(ln)
    return m.start(), end, lines, prose


def adopt(root: Path, name: str) -> Adoption:
    """What `--adopt --write` would do, without doing it."""
    from claude_hybrid_memory.audit.relations import store_graph

    t = load(root, name, store_graph(root).superseded())
    text = t.index.read_text(encoding="utf-8")
    if markers(text):
        raise ValueError(f"{name} is already rendered; `mem render {name}` re-renders it")
    parsed = parse_section(text)
    if parsed is None:
        raise ValueError(f"{t.index} has no `## MEMORIES` section to adopt")
    start, end, lines, prose = parsed
    by_file = {e.file: e for e in t.entries}
    sup_files = {f"{s}.md" for s in t.superseded}
    ghosts, seen = [], set()
    for ln in lines:
        e = by_file.get(ln.file)
        if e is None:
            if ln.file not in sup_files:
                ghosts.append(ln.file)
            continue
        if ln.file in seen:
            continue  # listed twice: the first heading wins
        seen.add(ln.file)
        ln.slug, ln.description = e.slug, e.description
        ln.missing = uncovered(f"{ln.title} {ln.gloss}", f"{e.description} {e.slug}")
        e.group = ln.group
    groups = list(dict.fromkeys(ln.group for ln in lines if ln.group))
    t.groups = groups
    unlisted = [e.slug for e in t.entries if e.file not in seen]
    section = "## MEMORIES\n" + BEGIN_LINE + "\n" + render_section(t) + END + "\n"
    after = text[:start] + section + ("\n" + text[end:].lstrip("\n") if text[end:].strip() else "")
    after = with_groups(after, groups)
    return Adoption(
        name,
        groups,
        [ln for ln in lines if ln.slug],
        prose,
        ghosts,
        unlisted,
        t.superseded,
        text.count("\n"),
        after,
        [e.slug for e in t.entries if e.compact],
    )


def write_adoption(root: Path, a: Adoption) -> int:
    """Apply an adoption: `group:` into each listed memory, then the rendered index."""
    d = root / "territories" / a.territory
    n = 0
    for ln in a.lines:
        if not ln.group:
            continue
        p = d / ln.file
        text = p.read_text(encoding="utf-8")
        new = set_field(text, "group", json.dumps(ln.group, ensure_ascii=False))
        if new != text:
            p.write_text(new, encoding="utf-8")
            n += 1
    (d / "MEMORY.md").write_text(a.after, encoding="utf-8")
    return n


def set_field(text: str, key: str, value: str) -> str:
    """`text` with top-level `key: value` in its frontmatter, replacing any old scalar, and
    every other byte left as it was."""
    end = text.find("\n---", 3)
    if not text.startswith("---") or end == -1:
        raise ValueError("no frontmatter")
    head = [ln for ln in text[:end].split("\n") if not re.match(rf"{key}\s*:", ln)]
    return "\n".join(head + [f"{key}: {value}"]) + text[end:]


def with_groups(text: str, groups: list[str]) -> str:
    """MEMORY.md with its frontmatter `groups:` set: a one-line flow list, because every
    line here counts against the same 200."""
    if not groups:
        return text
    end = text.find("\n---", 3)
    if not text.startswith("---") or end == -1:
        return text
    out, skip = [], False
    for ln in text[:end].split("\n"):
        if skip and ln[:1] in (" ", "\t", "-") and ln.strip():
            continue
        skip = bool(re.match(r"groups\s*:", ln))
        if not skip:
            out.append(ln)
    out.append("groups: [" + ", ".join(json.dumps(g, ensure_ascii=False) for g in groups) + "]")
    return "\n".join(out) + text[end:]
