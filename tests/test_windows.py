"""The parts of Windows support that run anywhere. `_windows.patch` itself needs Windows."""

from __future__ import annotations

import json
import os
from pathlib import Path

from conftest import Fixture
from test_plugin import Box, posix_only, script

from claude_hybrid_memory._windows import slashes
from claude_hybrid_memory.hooks import post_tool, session_start
from claude_hybrid_memory.silos import silo_workdir


def said(tool_input: dict) -> dict:
    return json.loads(slashes(json.dumps({"tool_input": tool_input})))["tool_input"]


def test_a_payload_names_paths_one_way():
    want = "C:/Users/a/.claude/memory/x.md"
    assert said({"file_path": r"C:\Users\a\.claude\memory\x.md"})["file_path"] == want
    assert said({"command": "cat /c/Users/a/.claude/memory/x.md"})["command"] == f"cat {want}"
    # not a drive: a one-letter directory, a URL, a sed expression
    for cmd in ("cat ~/a/x.md", "ls src/c/x", "curl http://h/a/b", "sed s/a/b/ f", 'echo "q"\n'):
        assert said({"command": cmd})["command"] == cmd


def test_the_prefilter_sees_a_backslashed_store_path():
    raw = json.dumps({"tool_input": {"file_path": r"C:\Users\a\.claude\memory\x.md"}})
    assert not post_tool._maybe_memory(raw)
    assert post_tool._maybe_memory(slashes(raw))


@posix_only
def test_the_shim_turns_on_utf8_on_windows(tmp_path: Path):
    box = Box(tmp_path)
    script(box.saved, f"{script(tmp_path / 'py', '#!/bin/sh' + chr(10) + 'echo $PYTHONUTF8')}\n")
    box.env["OS"] = "Windows_NT"
    p = box.mem("audit")
    assert p.stdout == "1\n", p.stderr


def test_a_drive_silo_is_not_found_off_windows(fx: Fixture):
    assert os.name == "nt" or silo_workdir("C--Users-nobody-repo") is None


def test_only_a_windows_session_is_told_which_shell_runs_mem(fx: Fixture):
    out = session_start.output(fx.store, fx.repo, fx.home / "CLAUDE.md", write=False)
    assert ("not PowerShell" in out) == (os.name == "nt")
