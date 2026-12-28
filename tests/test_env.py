"""The settings in env.py, and a store kept outside ~/.claude from install to link."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

VARS = (
    "CLAUDE_MEMORY_STORE",
    "CLAUDE_PROJECTS_DIR",
    "CLAUDE_CONFIG_DIR",
    "CLAUDE_MEMORY_MODEL",
    "CLAUDE_PROJECT_DIR",
    "CLAUDE_CODE_SESSION_ID",
)


def mem(home: Path, *args: str, env: dict | None = None, cwd: Path | None = None, body: str = ""):
    clean = {k: v for k, v in os.environ.items() if k not in VARS}
    for k in ("AUTHOR", "COMMITTER"):
        clean |= {f"GIT_{k}_NAME": "Fixture", f"GIT_{k}_EMAIL": "fixture@example.invalid"}
    return subprocess.run(
        [sys.executable, "-m", "claude_hybrid_memory", *args],
        env={**clean, "HOME": str(home), "USERPROFILE": str(home), **(env or {})},
        cwd=cwd or home,
        input=body,
        capture_output=True,
        text=True,
    )


def settings(home: Path, **env: str) -> dict:
    return json.loads(mem(home, "env", "--json", env=env).stdout)


@pytest.fixture
def home(tmp_path: Path) -> Path:
    h = tmp_path / "home"
    h.mkdir()
    return h


def test_nothing_set_is_claude_codes_layout(home: Path):
    want = {
        "store": home / ".claude/memory",
        "history": home / ".claude/memory.git",
        "projects": home / ".claude/projects",
        "claude": home / ".claude",
        "model": "sonnet",
    }
    assert settings(home) == {k: str(v) for k, v in want.items()}
    # an empty value is unset, not the current directory
    assert settings(home, CLAUDE_MEMORY_STORE="", CLAUDE_MEMORY_MODEL="") == settings(home)


def test_each_setting_is_read_and_a_tilde_expanded(home: Path):
    got = settings(
        home,
        CLAUDE_MEMORY_STORE="~/.agents/memory",
        CLAUDE_CONFIG_DIR="~/cc",
        CLAUDE_MEMORY_MODEL="opus",
    )
    assert got == {
        "store": str(home / ".agents/memory"),
        "history": str(home / ".agents/memory.git"),
        "projects": str(home / "cc/projects"),  # follows the config dir, as Claude Code does
        "claude": str(home / "cc"),
        "model": "opus",
    }
    one = mem(home, "env", "store", env={"CLAUDE_MEMORY_STORE": "~/.agents/memory"})
    assert one.stdout == f"{home / '.agents/memory'}\n"


def test_the_model_reaches_mem_migrate():
    code = "from claude_hybrid_memory.migrate import summarize; print(summarize.MODEL)"
    env = {**os.environ, "CLAUDE_MEMORY_MODEL": "opus"}
    p = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True)
    assert p.stdout.strip() == "opus"


def test_a_store_elsewhere_works_and_leaves_no_claude_folder(home: Path, tmp_path: Path):
    env = {"CLAUDE_MEMORY_STORE": "~/.agents/memory", "CLAUDE_PROJECTS_DIR": "~/.agents/projects"}
    store = home / ".agents" / "memory"
    p = mem(home, "install", env=env)
    assert p.returncode == 0 and "install-rules-skipped" in p.stdout, p.stdout + p.stderr
    assert "store: ~/.agents/memory" in (store / "MACHINE.md").read_text()
    assert (home / ".agents/memory.git").is_dir()

    repo = tmp_path / "proj"
    (repo / ".git").mkdir(parents=True)
    args = ("new-territory", "solo/proj", "-d", "A test", "-p", "testing", "--link")
    p = mem(home, *args, cwd=repo, env=env)
    assert p.returncode == 0, p.stdout + p.stderr
    args = ("new", "a-fact", "-d", "It works", "-v", "slow")
    p = mem(home, *args, cwd=repo, env=env, body="It does.\n")
    assert p.returncode == 0, p.stdout + p.stderr
    assert (store / "territories/solo/proj/a-fact.md").is_file()

    out = mem(home, "hook", "session-start", cwd=repo, env=env).stdout
    ctx = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert "**solo/proj**" in ctx and f"Read `{store / 'ALWAYS.md'}` now" in ctx
    assert "memory-setup" not in ctx  # nothing to repair: no Claude Code here
    assert ".claude/memory" not in (store / "ALWAYS.md").read_text()
    assert not (home / ".claude").exists() and not (repo / "~").exists()


def test_a_moved_store_behind_a_link_needs_no_settings(home: Path, tmp_path: Path):
    # commands.md, "Moving a store you already have"
    assert mem(home, "install").returncode == 0
    new = home / "notes" / "memory"
    new.parent.mkdir()
    (home / ".claude/memory").rename(new)
    (home / ".claude/memory.git").rename(home / "notes/memory.git")
    (home / ".claude/memory").symlink_to(new)
    (new / "standing" / "x.md").write_text("---\nname: x\ndescription: X.\n---\n\nX.\n")
    p = mem(home, "commit", "-m", "after the move")
    assert p.returncode == 0, p.stdout + p.stderr
    assert "after the move" in mem(home, "log").stdout
    ctx = mem(home, "hook", "session-start").stdout
    assert "no history" not in ctx and "NOT in context" not in ctx


def test_a_bash_read_of_a_moved_store_is_noticed(home: Path):
    code = (
        "from claude_hybrid_memory.hooks import post_tool as p; "
        "print([p._maybe_memory(c) for c in ('cat ~/.agents/memory/x.md', 'git status')])"
    )
    env = {**os.environ, "HOME": str(home), "USERPROFILE": str(home)}
    env["CLAUDE_MEMORY_STORE"] = "~/.agents/memory"
    p = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True)
    assert p.stdout.strip() == "[True, False]", p.stderr


def test_only_env_py_reads_the_locations():
    # a path hardcoded anywhere else is one a user cannot move
    src = Path(__file__).resolve().parents[1] / "src" / "claude_hybrid_memory"
    for f in src.rglob("*.py"):
        text = f.read_text(encoding="utf-8")
        assert f.name == "env.py" or '/ ".claude"' not in text, f


def test_session_id_prefers_claude_code_then_antigravity(monkeypatch):
    from claude_hybrid_memory.env import session_id

    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    monkeypatch.delenv("ANTIGRAVITY_CONVERSATION_ID", raising=False)
    assert session_id() == ""
    monkeypatch.setenv("ANTIGRAVITY_CONVERSATION_ID", "agy")
    assert session_id() == "agy"
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", " ")
    assert session_id() == "agy"  # blank counts as unset
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "cc")
    assert session_id() == "cc"
