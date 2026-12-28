"""PostToolUse hook (`mem hook post-tool`, matcher Read|Write|Edit|Bash|PowerShell): usage events.

In Antigravity (`--agent antigravity`) the same work runs on its file and shell tools, after
hooks/antigravity.py translates the payload; a note rides on the tool's result there.

This fires on every Read, Write, Edit and Bash call in every session, store or not, because
matchers select tools, not paths. So the hot path is the rejection: stdin is checked for the
store's own path strings before it is even parsed, and nothing heavier than `json` is
imported until the path is known to be a memory file (tests/test_import_discipline.py holds
that). Every payload carries a `transcript_path` under projects/, so projects/ alone is not
a match: a silo is reached through `projects/<p>/memory/`.

Bash matters because most memory traffic goes through it (`cat`, `sed -n`, `rg`, a python
edit), and from Read|Write|Edit alone the log saw 3 events in a day of heavy use. For a Bash
call, every store path the command names becomes an event: a file is a `write` when the
command looks like it writes (`sed -i`, a redirect, `write_text`, `mv`, ...) AND that file
was modified within WRITE_WINDOW_S or is gone, else a `read`; a store directory searched
with `rg`/`grep`/`find`/`ls` and no file named is a `search`. The mtime gate is per file:
the write pattern only says the command wrote *something*, which once made a memory read
with `rg` beside a heredoc to the scratchpad count as written (retro 2026-12-02). Still a
heuristic: a file another session wrote inside the window can read as this one's write, and
a backgrounded command's later writes are missed. Writes are also counted exactly from the
store's git history (`mem events stats`). A command that runs
`mem` is skipped, since `mem` logs its own reads and writes. PowerShell, the primary shell on
Windows, is read the same way.

For a memory file it appends a `read` or `write` event. A write also refreshes the cache
and may hand the session one advisory note: for a file NEW to the cache, the existing
memories it closely resembles; for an existing file carrying accretion markers, the first
time this session writes it, that it is due a split into state plus records (direction §15 Phase
3: split "when next touched", never in a bulk pass). It never blocks.

A Write or Edit of a store file that Claude Code stamped is flattened back in place. The
harness stamps any file written through `projects/*/memory/` that has no `originSessionId`,
folding every key but name/description under `metadata:`; a file that has one only gets its
`modified` line dated. So flattening with the receipt kept (fix.flatten_harness) is stable, and
this is the one frontmatter rewrite the hook makes. (Until 2026-12-02 the flatten dropped the
receipt, which is what made the harness re-nest a repaired file on its next write.)

A Write or Edit into a rendered territory (a memory, or its MEMORY.md) then re-renders that
territory's index. That is the backstop for a session that followed the harness's auto-memory
recipe instead of `mem new`: the new memory gets its index line from its description, and a
pointer hand-added inside the rendered block is replaced rather than left for the next render
to erase. Bash writes are only logged, since a command's write is a guess and a rewrite or
render run on a guess could land mid-edit. The one thing said about a Bash write is when it leaves
a territory file with no frontmatter (`_stub`): that is what appending to a moved memory's old
path does, and until 2026-12-17 only a later `mem audit` noticed.
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

from claude_hybrid_memory.env import PROJECTS, STORE, shown

TOOLS = {"Read": "read", "Write": "write", "Edit": "write"}
SKIP = {"events", ".cache", ".git"}
MAX_BASH_EVENTS = 40  # a sweep over a whole territory is one call, not a flood
# The hook fires when the command ends, and a foreground command runs at most 10 minutes, so
# a file it wrote was modified at most this long ago. A minute of slack.
WRITE_WINDOW_S = 660


def _maybe_memory(raw: str) -> bool:
    # A command may spell the store `~/...` or `$HOME/...`, so match what follows the home too.
    near = shown(STORE).removeprefix("~/")
    return str(STORE) in raw or near in raw or (str(PROJECTS) in raw and "/memory" in raw)


def main(t0: float | None = None, agent: str = "claude") -> int:
    t0 = time.perf_counter() if t0 is None else t0
    raw = sys.stdin.read()
    if sys.platform == "win32":
        from claude_hybrid_memory._windows import slashes

        raw = slashes(raw)
    # Memory is reached either directly or through a silo symlink under projects/.
    note = _handle(raw, t0, agent) if _maybe_memory(raw) else ""
    if agent == "antigravity":
        import json

        from claude_hybrid_memory.hooks import antigravity

        try:
            original = json.loads(raw)
        except ValueError:
            original = {}
        print(antigravity.post_tool(note, original))
    elif note:
        _say(note)
    return 0


def _handle(raw: str, t0: float, agent: str) -> str:
    """Log the call if it touched memory; the advisory note for the session, if any."""
    import json

    data = json.loads(raw)
    if agent == "antigravity":
        from claude_hybrid_memory.hooks import antigravity

        data = antigravity.to_claude(data)
    if data.get("tool_name") in ("Bash", "PowerShell"):
        return _bash(data, t0)
    event = TOOLS.get(data.get("tool_name", ""))
    path = (data.get("tool_input") or {}).get("file_path") or ""
    if not event or not path.endswith(".md"):
        return ""
    store = Path(os.path.realpath(STORE))
    real = Path(os.path.realpath(path))
    if store not in real.parents:
        return _stray(Path(path), real) if event == "write" else ""
    rel = real.relative_to(store)
    if rel.parts[0] in SKIP:
        return ""

    from claude_hybrid_memory import events

    hint = ""
    if event == "write":
        _flatten(real)
        hint = _after_write(store, str(rel), data.get("session_id", ""))
        _rerender(store, rel)
    events.append(
        store,
        {
            "event": event,
            "path": str(rel),
            "tool": data.get("agent_tool") or data["tool_name"],
            "session": data.get("session_id", ""),
            "cwd": data.get("cwd", ""),
            "ms": round((time.perf_counter() - t0) * 1000, 1),
        },
    )
    return hint


def _say(note: str) -> None:
    import json

    print(
        json.dumps(
            {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": note}}
        )
    )


def _stray(path: Path, real: Path) -> str:
    """The note for a memory written into a silo no territory backs: the harness recipe, run
    in a repo with no territory yet ("can you stick that in your memory?" in a fresh clone).
    It lands where the store never looks, and `mem link` later refuses the silo as occupied.
    Said at the write, because nothing else would ever say it."""
    projects = Path(os.path.realpath(PROJECTS))
    if real.name == "MEMORY.md" or real.parent.name != "memory":
        return ""
    if real.parent.parent.parent != projects:
        return ""
    return (
        f"**That memory went into an unrouted silo** ({path}), which the memory store never "
        "reads, and it blocks `mem link` for this repo later. This repo has no territory "
        "yet. Fix it now, in this order: delete the file you just wrote (and its MEMORY.md "
        "line); if a territory in ROUTER.md covers this work, `mem link -t <territory> "
        "--write`, else `mem new-territory <area>/<name> -d <what it covers> -p <when to "
        "read it> --link`; then write the memory again with `mem new`."
    )


def _bash(data: dict, t0: float) -> str:
    from claude_hybrid_memory import events

    store = Path(os.path.realpath(STORE))
    cmd = (data.get("tool_input") or {}).get("command") or ""
    tool = data.get("agent_tool") or data["tool_name"]
    found = bash_events(cmd, data.get("cwd", ""), store)
    for event, rel in found[:MAX_BASH_EVENTS]:
        events.append(
            store,
            {
                "event": event,
                "path": rel,
                "tool": tool,
                "session": data.get("session_id", ""),
                "cwd": data.get("cwd", ""),
                "ms": round((time.perf_counter() - t0) * 1000, 1),
            },
        )
    notes = [n for event, rel in found if event == "write" and (n := _stub(store, rel))]
    return "\n\n".join(notes)


def _stub(store: Path, rel: str) -> str:
    """The note for a territory file a Bash write left without frontmatter. Nothing indexes or
    routes to such a file, and one at a moved memory's old path also makes its slug ambiguous."""
    f = store / rel
    if not rel.startswith("territories/") or f.name in ("MEMORY.md", "EXPORTS.md"):
        return ""
    try:
        if f.read_text(encoding="utf-8", errors="replace").startswith("---"):
            return ""
    except OSError:  # an `rm`, or the source of a `mv`
        return ""
    said = f"**`{rel}` has no frontmatter**, so it is a stray file, not a memory. "
    twins = sorted(p for p in (store / "territories").rglob(f.name) if p != f)
    if twins:
        where = ", ".join(f"`{p}`" for p in twins)
        return said + (
            f"`{f.stem}` already lives at {where}; it was probably moved there after you last "
            "saw this path. Put what you wrote in that file with Edit, then delete this one."
        )
    return said + (
        "If it is a new memory, delete it and write it with `mem new`; if you meant an "
        f"existing one, `mem find {f.stem.replace('-', ' ')}` finds where it lives."
    )


def bash_events(cmd: str, cwd: str, store: Path) -> list[tuple[str, str]]:
    """(event, store-relative path) for each store path `cmd` names, deduplicated."""
    import re

    if re.match(r"\s*(?:\S*/)?mem\s", cmd):
        return []
    home = str(Path.home())
    files, dirs = [], []
    rel_md = []
    for tok in re.findall(r"""[^\s'"`;|&()<>=,]+""", cmd):
        if any(c in tok for c in "*?["):
            continue
        t = re.sub(r"^(?:~|\$HOME|\$\{HOME\}|(?i:\$env:USERPROFILE))(?=/)", home, tok)
        if not os.path.isabs(t):
            if t.endswith(".md"):
                rel_md.append(t)
            continue
        real = Path(os.path.realpath(t))
        if real != store and store not in real.parents:
            continue
        if real.is_dir():
            dirs.append(real)
        elif real.suffix == ".md":
            files.append(real)
    bases = list(dirs)
    here = Path(os.path.realpath(cwd)) if cwd else None
    if here and (here == store or store in here.parents):
        bases.append(here)
    for r in rel_md:
        for b in bases:
            f = Path(os.path.realpath(b / r))
            if f.is_file() and store in f.parents:
                files.append(f)
                break
    quiet = re.sub(r"\d?>&?\s*/dev/null|\d?>&\d", "", cmd)
    writes = re.search(
        r"\bsed\s+(?:-\w+\s+)*-i|>|\bwrite_text\b|\bwrite_bytes\b|\btee\b|"
        r"\bmv\b|\brm\b|\bcp\b|\btouch\b|open\([^)]*['\"][wa]|"
        r"(?i:\b(?:Set|Add)-Content\b|\bOut-File\b|\b(?:Move|Copy|Remove)-Item\b)",
        quiet,
    )
    out: dict[str, str] = {}
    now = time.time()
    for f in files:
        rel = f.relative_to(store)
        if rel.parts and rel.parts[0] not in SKIP:
            out.setdefault(str(rel), "write" if writes and _changed(f, now) else "read")
    if not out and re.search(r"\b(?:rg|grep|find|ls|bfs|Select-String|Get-ChildItem)\b", cmd):
        for d in dirs:
            rel = d.relative_to(store)
            if not rel.parts or rel.parts[0] not in SKIP:
                out.setdefault(str(rel), "search")
    return [(e, p) for p, e in out.items()]


def _changed(f: Path, now: float) -> bool:
    """Whether `f` changed within the window, or is gone (an `rm`, or a `mv` source). A read
    leaves mtime alone, so a file a writing command only names, such as one read with `rg`
    before a heredoc goes to the scratchpad, stays a read. A `mv` destination keeps its old
    mtime and reads as a read; its source is the write."""
    try:
        return now - f.stat().st_mtime <= WRITE_WINDOW_S
    except OSError:
        return True


def _after_write(store: Path, rel: str, session: str) -> str:
    """Refresh the cache; for a memory new to it, name its nearest existing neighbours."""
    from claude_hybrid_memory import cache

    conn = cache.connect(store)
    try:
        known = conn.execute("SELECT 1 FROM files WHERE path=?", (rel,)).fetchone()
        cache.refresh(conn, store)
        if known:
            return _accretion_hint(store, rel, session)
        near = cache.near_duplicates(conn, rel)
    finally:
        conn.close()
    if not near:
        return ""
    lines = [f"`{rel}` is new and closely resembles existing memory:"]
    for n in near:
        lines.append(f"- `{n.slug}` ({n.container}, similarity {n.ratio:.2f}): {n.description}")
    new = rel.rsplit("/", 1)[-1].removesuffix(".md")
    lines.append(
        f"If it replaces one of these, `mem supersede <old> {new}` (it relinks every "
        "[[old]] and drops the old index line; a hand-written `supersedes:` does "
        "neither); if it overlaps, consider merging instead. Advisory only."
    )
    return "\n".join(lines)


def _flatten(path: Path) -> None:
    """Fold a harness `metadata:` block back into flat frontmatter, receipt kept. A text
    check first, so a write with no block never imports the fixer."""
    try:
        text = path.read_text(encoding="utf-8")
        end = text.find("\n---", 3)
        if not text.startswith("---\n") or end == -1 or "\nmetadata:" not in text[3:end]:
            return
        from claude_hybrid_memory.fix import flatten_harness

        if flat := flatten_harness(text):
            path.write_text(flat[0], encoding="utf-8")
    except Exception:  # a hook never breaks a session
        pass


def _rerender(store: Path, rel: Path) -> None:
    """Re-render the territory `rel` is in, when its index is rendered. Silent either way:
    whatever the render had to do to fit is the refine pass's business, not this session's."""
    if len(rel.parts) < 3 or rel.parts[0] != "territories":
        return
    territory = "/".join(rel.parts[1:-1])
    try:
        from claude_hybrid_memory import render

        index = store / "territories" / territory / "MEMORY.md"
        if render.markers(index.read_text(encoding="utf-8", errors="replace")):
            render.render(store, territory)
    except Exception:  # a hook never breaks a session
        pass


def _accretion_hint(store: Path, rel: str, session: str) -> str:
    """Once per session per file: this memory is acting as a log, so split it now."""
    from claude_hybrid_memory.spec import ACCRETION_RE

    try:
        text = (store / rel).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    markers = len(ACCRETION_RE.findall(text))
    if not markers or _written_this_session(store, rel, session):
        return ""
    return (
        f"`{rel}` carries {markers} accretion marker(s) (read bottom-up, history below, "
        "CORRECTION, SUPERSEDED): it is acting as a log. Since it is being edited anyway, "
        "consider splitting it: rewrite it as the current STATE only, and move the dated "
        "history into new `tier: record` memories that are written once and never edited. "
        "Git keeps the original. Advisory only; skip it if this edit is not the moment."
    )


def _written_this_session(store: Path, rel: str, session: str) -> bool:
    """Whether this month's log already has a write of `rel` from `session`. Reads one
    file, newest month only: a session spanning a month boundary hears the hint twice."""
    if not session:
        return False
    import datetime as dt
    import json

    f = store / "events" / f"{dt.datetime.now(dt.UTC):%Y-%m}.jsonl"
    try:
        with f.open(encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if rel in line and session in line:
                    try:
                        e = json.loads(line)
                    except ValueError:
                        continue
                    if (e.get("event"), e.get("path"), e.get("session")) == ("write", rel, session):
                        return True
    except OSError:
        pass
    return False
