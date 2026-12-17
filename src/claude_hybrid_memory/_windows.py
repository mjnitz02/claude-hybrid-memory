"""Windows, handled at the edge: every other module is written for POSIX and stays that way.

`patch()` runs from the package's __init__, on Windows only. It changes this process's
pathlib where the two differ for `mem`: a path prints with `/` (every Windows API takes it,
and store paths are compared, logged and indexed as `home/lab`), and a link to a directory
is a junction, which needs no admin rights or Developer Mode. UTF-8 is bin/mem's job.
"""

from __future__ import annotations

import os
import re
import sys
from typing import Any


def patch() -> None:
    if sys.platform != "win32":
        return
    import _winapi
    from pathlib import WindowsPath

    to_str, is_symlink = WindowsPath.__str__, WindowsPath.is_symlink

    def symlink_to(self, target, target_is_directory=False):
        _winapi.CreateJunction(os.path.abspath(target), os.path.abspath(self))

    def posix(self) -> str:
        return to_str(self).replace("\\", "/")

    WindowsPath.__str__ = WindowsPath.__fspath__ = posix
    # pathlib compares, hashes and sorts by this, cached: left native, so a path made before
    # the patch (pytest's, say) still equals one made after it
    private: Any = WindowsPath
    private._str_normcase = property(lambda self: to_str(self).replace("/", "\\").lower())
    WindowsPath.is_symlink = lambda self: is_symlink(self) or self.is_junction()
    WindowsPath.symlink_to = symlink_to


def slashes(raw: str) -> str:
    """A hook's raw JSON with its paths as `patch` prints them: an escaped backslash becomes
    `/`, and Git Bash's `/c/Users` becomes `C:/Users`."""
    raw = raw.replace("\\\\", "/")
    return re.sub(r"(?<![\w.~:/$}-])/([A-Za-z])/", lambda m: f"{m[1].upper()}:/", raw)
