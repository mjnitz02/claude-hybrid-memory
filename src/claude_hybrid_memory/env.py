"""Every location and default a user can override, read from the environment in one place.

Unset means Claude Code's own layout, so most people set nothing. Another agent's user, or
anyone who wants the store elsewhere, sets these instead of editing source (docs/commands.md,
"Settings"). `~` is expanded here because a value from an agent's settings file never passes
through a shell. An empty value counts as unset.

The store's history has no setting: it is always `<store>.git`, beside the store
(storegit.git_dir), so a scratch copy can never commit into the real store's repository.

The hooks import this on every tool call: keep it to `os` and `pathlib`.
"""

from __future__ import annotations

import os
from pathlib import Path


def _path(name: str, default: Path) -> Path:
    value = os.environ.get(name, "").strip()
    return Path(value).expanduser() if value else default


HOME_STORE = Path.home() / ".claude" / "memory"
STORE = _path("CLAUDE_MEMORY_STORE", HOME_STORE)
# Claude Code's variable, not ours: where it keeps settings, rules, skills and projects/.
CLAUDE_DIR = _path("CLAUDE_CONFIG_DIR", Path.home() / ".claude")
# One folder per repo, each holding a `memory` link to its territory. Claude Code reads the
# links; for any other agent they are only how `mem` knows which territory a repo belongs to.
PROJECTS = _path("CLAUDE_PROJECTS_DIR", CLAUDE_DIR / "projects")
PROJECTS_SET = bool(os.environ.get("CLAUDE_PROJECTS_DIR", "").strip())
# The model `mem migrate` summarizes with, unless --model says otherwise.
MODEL = os.environ.get("CLAUDE_MEMORY_MODEL", "").strip() or "sonnet"


def session_id() -> str:
    """The session running this command, for provenance and the events log: Claude Code's
    `CLAUDE_CODE_SESSION_ID`, else the conversation id Antigravity gives every command it
    runs (`ANTIGRAVITY_CONVERSATION_ID`). Empty in a plain terminal."""
    for name in ("CLAUDE_CODE_SESSION_ID", "ANTIGRAVITY_CONVERSATION_ID"):
        if value := os.environ.get(name, "").strip():
            return value
    return ""


def shown(p: Path) -> str:
    """`p` for a message or a generated file: `~/...` when it is under the home directory."""
    try:
        return "~/" + p.relative_to(Path.home()).as_posix()
    except ValueError:
        return str(p)
