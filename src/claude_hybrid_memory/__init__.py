"""Tooling for the Claude memory store. See docs/direction.md.

Import-light by design: `mem hook ...` runs on every session start, so nothing here may
import the audit modules, argparse, or any third-party package at module level.
"""

import sys

if sys.platform == "win32":
    from claude_hybrid_memory import _windows

    _windows.patch()
