"""`mem new-territory`: stand up an empty territory the way the store expects one.

Before this command, every path into the store assumed the territory already existed: `mem
new` refused "no territory", `mem link` said "create the territory first", and the only recipe
a session could find was setup.md's `mkdir` + template copy. So a session starting new work
built one by hand, every time. On the work Mac, six independent sessions did that in one day
(2026-12-11). The parts already existed for migration (`apply.new_index`, `apply.router_line`)
and linking (`silos.do_link`). This module wires them together.

Choosing the area is the session's judgment call, so an unknown area is refused with the list
of known ones, the same way `mem new -g` refuses an unknown group: an area name is chosen
once and then routes every later session. `--new-area` starts one on purpose.

Creation only, and no commit: the session-end hook commits the whole session, as it does for
`mem new`.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from pathlib import Path

from claude_hybrid_memory.findings import Finding

SEG = r"[a-z0-9]+(?:-[a-z0-9]+)*"
NAME_RE = re.compile(rf"^{SEG}/{SEG}$")


class Refused(ValueError):
    pass


@dataclass
class Made:
    territory: str
    index: Path
    router: str | None  # what ROUTER.md gained, or None
    linked: list[Finding] = field(default_factory=list)


def areas(root: Path) -> list[str]:
    tdir = root / "territories"
    return sorted(p.name for p in tdir.iterdir() if p.is_dir()) if tdir.is_dir() else []


def index_text(territory: str, subject: str, today: str) -> str:
    """A MEMORY.md rendered from birth, so `mem new` files into groups from the first write."""
    from claude_hybrid_memory.render import BEGIN_LINE, END

    return (
        "---\n"
        f"territory: {territory}\nconsumes: none\nconsumed_by: none\nmembers: {{}}\n"
        "---\n"
        f"# {territory}\n\n{subject}.\n\n"
        f"Created {today} by `mem new-territory`.\n\n"
        "## MEMORIES\n" + BEGIN_LINE + "\n" + END + "\n"
    )


def make(
    root: Path,
    territory: str,
    subject: str,
    *,
    pull_when: str = "",
    new_area: bool = False,
) -> Made:
    """Create the territory and route it. Raises Refused, writing nothing, when it can't."""
    from claude_hybrid_memory.migrate.apply import router_line

    subject = " ".join(subject.split()).rstrip(".")
    pull_when = " ".join(pull_when.split())
    if not NAME_RE.match(territory):
        raise Refused(f"{territory!r} is not AREA/NAME in kebab-case (e.g. solo/flight-tracker)")
    if not subject:
        raise Refused("--description is empty; it is the territory's line in ROUTER.md")
    tdir = root / "territories" / territory
    if (tdir / "MEMORY.md").exists():
        raise Refused(f"{territory} already exists; `mem new -t {territory}` writes into it")
    area = territory.split("/", 1)[0]
    known = areas(root)
    if known and area not in known and not new_area:
        listing = "\n".join(f"  {a}" for a in known)
        raise Refused(
            f"no area {area!r}. ROUTER.md describes what each one holds. The areas are:\n"
            f"{listing}\nPut it under one of them"
            + (" (`solo` is for a standalone repo)" if "solo" in known else "")
            + ", or add --new-area to start a new one"
        )
    tdir.mkdir(parents=True, exist_ok=True)
    (tdir / "MEMORY.md").write_text(
        index_text(territory, subject, dt.date.today().isoformat()), encoding="utf-8"
    )
    did = router_line(root, territory, subject, pull_when=pull_when)
    from claude_hybrid_memory.hooks import session_start

    session_start.write_always(root)  # ALWAYS.md carries the router; keep it in step
    return Made(territory, tdir / "MEMORY.md", did)


def main(argv: list[str]) -> int:
    import argparse
    import sys

    from claude_hybrid_memory.store import LEGACY, STORE

    ap = argparse.ArgumentParser(
        prog="mem new-territory",
        description="Create an empty territory: its MEMORY.md and its ROUTER.md line, and "
        "with --link, point this repo at it.",
        epilog="example, from inside a new repo:\n"
        "  mem new-territory solo/flight-tracker -d 'Fare watcher for the 2027 cruise "
        "flights' \\\n      --pull-when 'trip fares come up' --link\n\n"
        "Then write into it with `mem new`. Pick the area from ROUTER.md: `solo` for a "
        "standalone repo, or the area whose territories it works alongside.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("territory", help="AREA/NAME, e.g. solo/flight-tracker")
    ap.add_argument(
        "--description",
        "-d",
        required=True,
        help="what it covers, one line: its ROUTER.md entry and its MEMORY.md intro",
    )
    ap.add_argument(
        "--pull-when",
        "-p",
        default="",
        help="when a session outside its repos should read it (the ROUTER.md PULL WHEN)",
    )
    ap.add_argument("--new-area", action="store_true", help="AREA is new on purpose; start it")
    ap.add_argument(
        "--link",
        action="store_true",
        help="also point this repo (or --dir) at it, as `mem link --write` does",
    )
    ap.add_argument("--dir", type=Path, default=None, help="the checkout for --link (default: cwd)")
    ap.add_argument("--root", type=Path, default=STORE)
    ap.add_argument("--legacy", type=Path, default=LEGACY, help="legacy projects dir")
    a = ap.parse_args(argv)

    if a.link and a.root.resolve() != STORE.resolve() and a.legacy.resolve() == LEGACY.resolve():
        # The same guard as `mem link`: a scratch store must not symlink a real silo.
        print(
            f"mem new-territory: --root is {a.root} but --legacy is the real {LEGACY}; "
            "pass --legacy too",
            file=sys.stderr,
        )
        return 2
    try:
        made = make(a.root, a.territory, a.description, pull_when=a.pull_when, new_area=a.new_area)
    except Refused as e:
        print(f"mem new-territory: {e}", file=sys.stderr)
        return 2
    rel = f"territories/{made.territory}/MEMORY.md"
    print(f"created {rel}; the store commits it at session end")
    if made.router:
        print(made.router)
    if not a.pull_when:
        print(
            f"No --pull-when was given, so ROUTER.md's line for {made.territory} has no "
            "PULL WHEN and sessions outside its repos have no reason to open it. Add one."
        )
    rc = 0
    if a.link:
        from claude_hybrid_memory.findings import ERROR
        from claude_hybrid_memory.silos import do_link

        found = do_link(a.root, a.legacy, made.territory, a.dir or Path.cwd(), True)
        for f in found:
            print(f"{f.level}: {f.code}: {f.message}")
        if any(f.level == ERROR for f in found):
            rc = 1
    else:
        print(
            f"Nothing links to it yet. From its repo: `mem link -t {made.territory} --write`. "
            "A territory with no repo of its own needs no link; ROUTER.md routes to it."
        )
    print(f"Write into it with `mem new <slug> -t {made.territory} ...`.")
    return rc
