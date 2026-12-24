"""What Codex and Antigravity users are given names only `mem` commands that exist. Neither
tool is run here: this holds the text to the CLI, no more."""

from __future__ import annotations

import re

from conftest import REPO

from claude_hybrid_memory import cli

BLOCK = REPO / "templates" / "OTHER-AGENTS.md"
IMPORT = REPO / "other-agents" / "skills" / "memory-import" / "SKILL.md"


def test_only_real_commands_are_named():
    documented = set(re.findall(r"\bmem ([a-z][a-z-]*)", cli.__doc__ or "")) | {"hook"}
    for path, needs in ((BLOCK, {"hook", "show", "new", "commit"}), (IMPORT, {"new", "revert"})):
        named = set(re.findall(r"(?:`|^ +)mem ([a-z][a-z-]*)", path.read_text("utf-8"), re.M))
        assert needs <= named <= documented, (path.name, named - documented)


def test_the_import_skill_stays_out_of_the_plugin():
    # skills/ ships to every Claude Code user, who has `mem migrate` instead
    assert IMPORT.is_file() and not (REPO / "skills" / "memory-import").exists()
