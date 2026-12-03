"""Directory links: a silo's `memory` pointing at a territory, and the `--dev` plugin link.

On POSIX these are symlinks. On Windows a symlink needs admin rights or Developer Mode
(WinError 1314 without them), so a directory junction stands in: it needs no privilege, the
harness reads through it like any directory, and `os.path.realpath`, `Path.unlink` and
`Path.rename` treat it as a link. Only creating and recognizing one differ.

Imported by the SessionStart hook, so stdlib only.
"""

from __future__ import annotations

import os
from pathlib import Path


def is_link(p: Path) -> bool:
    """A symlink, or on Windows a junction. False for a plain directory."""
    return p.is_symlink() or (os.name == "nt" and p.is_junction())


def target(p: Path) -> str:
    """Where the link points, as written (minus Windows' `\\\\?\\` prefix), for messages."""
    t = os.readlink(p)
    return t.removeprefix("\\\\?\\")


def link_dir(link: Path, to: Path) -> None:
    """Make `link` a link to the directory `to`. `to` may not exist yet (a dangling link)."""
    try:
        link.symlink_to(to, target_is_directory=True)
        return
    except OSError:
        if os.name != "nt":
            raise
    import _winapi

    to = Path(os.path.abspath(to))
    # CreateJunction refuses a missing target, but a dangling link is sometimes wanted:
    # create what is missing for the moment it takes, then remove exactly that.
    made = [d for d in (to, *to.parents) if not d.exists()]
    for d in reversed(made):
        d.mkdir()
    try:
        _winapi.CreateJunction(str(to), str(link))
    finally:
        for d in made:
            d.rmdir()
