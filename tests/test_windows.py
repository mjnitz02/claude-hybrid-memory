"""The parts of Windows support that run anywhere. `_windows.patch` itself needs Windows."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from conftest import Fixture
from test_plugin import needs_shebang, shim_without_uv

from claude_hybrid_memory._windows import slashes
from claude_hybrid_memory.hooks import post_tool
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


@needs_shebang
def test_the_shim_runs_a_windows_venv_in_utf8(tmp_path: Path):
    f = shim_without_uv(tmp_path)
    root = f.parent.parent.resolve()
    (root / "uv.lock").write_text("")
    venv = tmp_path / "c" / "claude-hybrid-memory" / "venv"
    (venv / "Scripts").mkdir(parents=True)
    exe = venv / "Scripts" / "mem.exe"
    exe.write_text('#!/bin/sh\necho "$PYTHONUTF8 $*"\n')
    exe.chmod(0o755)
    (venv / ".plugin-root").write_text(f"{root}\n")
    env = {"PATH": "/usr/bin:/bin", "HOME": str(tmp_path), "XDG_CACHE_HOME": str(tmp_path / "c")}
    p = subprocess.run(
        [str(f), "audit"], capture_output=True, text=True, env={**env, "OS": "Windows_NT"}
    )
    assert p.stdout == "1 audit\n", p.stderr


def test_a_drive_silo_is_not_found_off_windows(fx: Fixture):
    assert os.name == "nt" or silo_workdir("C--Users-nobody-repo") is None
