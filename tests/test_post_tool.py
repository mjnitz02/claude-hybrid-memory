"""The PostToolUse hook, driven the way the harness drives it: JSON on stdin."""

from __future__ import annotations

import json
import os
import subprocess
import time

from conftest import Fixture, hook_cmd, mem_cmd, run

from claude_hybrid_memory import events
from claude_hybrid_memory.harness import silo_name


def post(fx: Fixture, tool: str, path, session="s1") -> tuple[int, str]:
    cmd = hook_cmd()[:-1] + ["post-tool"]
    payload = {
        "session_id": session,
        "cwd": str(fx.repo),
        "hook_event_name": "PostToolUse",
        "tool_name": tool,
        "tool_input": {"file_path": str(path)},
        "tool_response": {},
        "tool_use_id": "t1",
    }
    p = subprocess.run(
        cmd, input=json.dumps(payload), capture_output=True, text=True, env=fx.env(), timeout=30
    )
    return p.returncode, p.stdout


def evs(fx: Fixture) -> list[dict]:
    return list(events.read_all(fx.store))


def test_outside_the_store_is_ignored(fx: Fixture):
    assert post(fx, "Read", fx.repo / "src" / "main.py") == (0, "")
    assert post(fx, "Write", "/tmp/notes.md") == (0, "")
    assert not (fx.store / "events").exists()


def test_read_through_the_silo_symlink_logs_the_store_path(fx: Fixture):
    via_silo = fx.projects / silo_name(str(fx.repo)) / "memory" / "kit-sync-design.md"
    assert post(fx, "Read", via_silo) == (0, "")
    [e] = evs(fx)
    assert e["event"] == "read" and e["path"] == "territories/console/kit/kit-sync-design.md"
    assert e["session"] == "s1" and e["tool"] == "Read" and e["ts"].endswith("Z") and e["ms"] >= 0


def test_non_memory_files_in_the_store_are_ignored(fx: Fixture):
    (fx.store / "events").mkdir()
    assert post(fx, "Read", fx.store / "events" / "2026-10.jsonl") == (0, "")
    assert post(fx, "Read", fx.store / ".cache" / "x.md") == (0, "")
    assert evs(fx) == []


def test_new_lookalike_memory_gets_a_hint_and_an_edit_does_not(fx: Fixture):
    src = fx.store / "territories/home/lab/lab-backup-plan.md"
    new = fx.store / "territories/home/lab/lab-nightly-backups.md"
    new.write_text(
        "---\nname: lab-nightly-backups\nkind: territory\n"
        "description: lab backup plan — nightly backups, verified by hand\n---\n\n"
        "Nightly at 03:00.\n"
    )
    rc, out = post(fx, "Write", new)
    ctx = json.loads(out)["hookSpecificOutput"]
    assert rc == 0 and ctx["hookEventName"] == "PostToolUse"
    note = ctx["additionalContext"]
    assert "lab-backup-plan" in note and "`mem supersede <old> lab-nightly-backups`" in note
    # the same file edited later is not new to the cache: no repeated nagging
    new.write_text(new.read_text() + "\nMore.\n")
    assert post(fx, "Edit", new) == (0, "")
    assert post(fx, "Edit", src) == (0, "")
    assert [e["event"] for e in evs(fx)] == ["write", "write", "write"]


def test_new_unrelated_memory_gets_no_hint(fx: Fixture):
    new = fx.store / "territories/home/lab/lab-zeppelin-hangar.md"
    new.write_text(
        "---\nname: lab-zeppelin-hangar\nkind: territory\n"
        "description: airship mooring logistics for the hangar roof\n---\n\nBody.\n"
    )
    assert post(fx, "Write", new) == (0, "")
    assert [e["path"] for e in evs(fx)] == ["territories/home/lab/lab-zeppelin-hangar.md"]


def test_garbage_on_stdin_never_breaks_the_session(fx: Fixture):
    cmd = hook_cmd()[:-1] + ["post-tool"]
    for stdin in ("", "not json " + str(fx.store), "{}"):
        p = subprocess.run(cmd, input=stdin, capture_output=True, text=True, env=fx.env())
        assert (p.returncode, p.stdout) == (0, "")


# --- Bash: where most memory traffic actually goes ----------------------------------------


def bash(fx: Fixture, command: str, cwd=None, session="s1", tool="Bash") -> tuple[int, str]:
    cmd = hook_cmd()[:-1] + ["post-tool"]
    payload = {
        "session_id": session,
        "cwd": str(cwd or fx.repo),
        "hook_event_name": "PostToolUse",
        "tool_name": tool,
        "transcript_path": str(fx.projects / "p" / "s1.jsonl"),
        "tool_input": {"command": command},
        "tool_response": {},
        "tool_use_id": "t1",
    }
    p = subprocess.run(
        cmd, input=json.dumps(payload), capture_output=True, text=True, env=fx.env(), timeout=30
    )
    return p.returncode, p.stdout


KIT = "territories/console/kit"


def test_bash_reads_writes_and_searches_are_logged(fx: Fixture):
    assert bash(fx, f"sed -n 1,20p ~/.claude/memory/{KIT}/kit-sync-design.md") == (0, "")
    assert bash(fx, f"cd ~/.claude/memory/{KIT} && rg -n sync kit-sync-v1.md 2>/dev/null") == (
        0,
        "",
    )
    assert bash(
        fx,
        f"cd $HOME/.claude/memory/{KIT} && python3 - <<'EOF'\n"
        "Path('kit-sync-v1.md').write_text('x')\nEOF",
    ) == (0, "")
    assert bash(fx, "rg -n backup ~/.claude/memory/territories | head") == (0, "")
    got = [(e["event"], e["path"], e["tool"]) for e in evs(fx)]
    assert got == [
        ("read", f"{KIT}/kit-sync-design.md", "Bash"),
        ("read", f"{KIT}/kit-sync-v1.md", "Bash"),
        ("write", f"{KIT}/kit-sync-v1.md", "Bash"),
        ("search", "territories", "Bash"),
    ]
    assert all(e["ms"] >= 0 and e["session"] == "s1" for e in evs(fx))


def test_bash_write_needs_the_named_file_itself_to_have_changed(fx: Fixture):
    """The shape of a real command from 2026-12-01, paths swapped for the fixture's: a memory
    read with rg, then a heredoc written to the scratchpad. The `>` is not a write of the
    memory, which had not changed in four weeks, yet the whole command used to count as
    writing every file it named, and the retro's stale-write report listed it."""
    f = fx.store / KIT / "kit-sync-design.md"
    old = time.time() - 30 * 86400
    os.utime(f, (old, old))
    cmd = (
        f'rg -n -i "sync" -A6 ~/.claude/memory/{KIT}/kit-sync-design.md | head -30\n'
        "cat > /private/tmp/scratchpad/check.py <<'EOF'\nimport os\nEOF"
    )
    assert bash(fx, cmd) == (0, "")
    f.write_text(f.read_text() + "\nedited\n")  # the same command, after a real write
    assert bash(fx, cmd) == (0, "")
    assert [(e["event"], e["path"]) for e in evs(fx)] == [
        ("read", f"{KIT}/kit-sync-design.md"),
        ("write", f"{KIT}/kit-sync-design.md"),
    ]


def test_bash_removing_a_memory_is_a_write(fx: Fixture):
    assert bash(fx, f"rm ~/.claude/memory/{KIT}/no-longer-here.md") == (0, "")
    assert [(e["event"], e["path"]) for e in evs(fx)] == [("write", f"{KIT}/no-longer-here.md")]


def test_bash_relative_paths_resolve_against_a_cwd_in_the_store(fx: Fixture):
    assert bash(fx, "cat kit-sync-design.md", cwd=fx.store / KIT) == (0, "")
    assert [e["path"] for e in evs(fx)] == [f"{KIT}/kit-sync-design.md"]


def test_bash_outside_the_store_and_mem_itself_are_ignored(fx: Fixture):
    assert bash(fx, "git status && cat README.md") == (0, "")
    assert bash(fx, "ls ~/.claude/memory/events/ && cat ~/.claude/memory/.cache/x.md") == (0, "")
    # `mem` logs its own reads, so the hook does not count them twice
    assert bash(fx, f"mem show ~/.claude/memory/{KIT}/kit-sync-design.md") == (0, "")
    assert bash(fx, f"cat ~/.claude/memory/{KIT}/*.md") == (0, "")
    assert evs(fx) == []


def test_mem_show_and_find_log_their_own_reads(fx: Fixture):
    env = {**fx.env(), "CLAUDE_CODE_SESSION_ID": "s9"}
    assert run(mem_cmd("show", "kit-sync-design"), env)[0] == 0
    assert run(mem_cmd("find", "sync"), env)[0] == 0
    show, find = evs(fx)
    assert (show["event"], show["path"], show["tool"], show["session"]) == (
        "read",
        f"{KIT}/kit-sync-design.md",
        "mem show",
        "s9",
    )
    assert (find["event"], find["tool"], find["query"]) == ("search", "mem find", ["sync"])
    assert f"{KIT}/kit-sync-design.md" in find["hits"]


def test_a_harness_write_into_a_rendered_territory_re_renders_it(fx: Fixture):
    """The console_tools miss of 2026-10-31, replayed: the harness recipe writes a memory
    through the silo symlink with its own nested frontmatter, then hand-adds a pointer line
    inside the rendered block. The hook gives the memory its line from its description. The
    memory file stays exactly as written: its description is not valid YAML (": " inside a
    plain scalar), and a flatten that would not read back is refused."""
    from claude_hybrid_memory import render

    rc, _, err = run(mem_cmd("render", "console/kit", "--adopt", "--write"), fx.env())
    assert rc == 0, err
    silo = fx.projects / silo_name(str(fx.repo)) / "memory"
    mem = silo / "kit-miyoo-card.md"
    raw = (
        "---\nname: kit-miyoo-card\ndescription: The kid's handheld: what's on it.\n"
        "metadata:\n  node_type: memory\n  type: project\n  modified: 2026-10-31\n"
        "  originSessionId: 00000000-0000-0000-0000-000000000000\n---\n\nBody.\n"
    )
    mem.write_text(raw)
    assert post(fx, "Write", mem)[0] == 0
    idx = fx.store / "territories/console/kit/MEMORY.md"
    text = idx.read_text()
    assert (span := render.markers(text))
    s, e = span
    assert "- kit-miyoo-card: The kid's handheld: what's on it." in text[s:e]
    assert mem.read_text() == raw
    # the recipe's second step: a pointer hand-added inside the block
    idx.write_text(text[:e] + "- [Miyoo](kit-miyoo-card.md) — hand line\n" + text[e:])
    assert post(fx, "Edit", silo / "MEMORY.md")[0] == 0
    text = idx.read_text()
    assert "hand line" not in text and text.count("kit-miyoo-card") == 1


def test_a_harness_stamped_write_is_flattened_with_its_receipt(fx: Fixture):
    """Claude Code 2.1.334's stamp, captured 2026-12-02, written through the silo path. The
    hook folds it flat and keeps originSessionId, so the harness only dates it from then on;
    the index line still comes from its description."""
    from test_silos_fix import HARNESS_STAMPED

    rc, _, err = run(mem_cmd("render", "console/kit", "--adopt", "--write"), fx.env())
    assert rc == 0, err
    mem = fx.projects / silo_name(str(fx.repo)) / "memory" / "zz-probe-link.md"
    mem.write_text(HARNESS_STAMPED)
    assert post(fx, "Write", mem)[0] == 0
    assert mem.read_text() == (
        '---\nname: zz-probe-link\ndescription: "PROBE: throwaway, delete me"\n'
        "kind: territory\nrole: reference\nvolatility: live\nlast_verified: 2026-12-02\n"
        "originSessionId: 608104a9-5652-4d90-bfdf-189b6aa6cac6\n"
        "modified: 2026-12-02T14:10:15.921Z\n---\n\nProbe body.\n"
    )
    idx = (fx.store / "territories/console/kit/MEMORY.md").read_text()
    assert "- zz-probe-link: PROBE: throwaway, delete me" in idx


def test_a_write_into_a_hand_written_territory_leaves_its_index_alone(fx: Fixture):
    idx = fx.store / "territories/console/kit/MEMORY.md"
    before = idx.read_text()
    mem = fx.store / "territories/console/kit/kit-new.md"
    mem.write_text("---\nname: kit-new\ndescription: New.\n---\n\nBody.\n")
    assert post(fx, "Write", mem)[0] == 0
    assert idx.read_text() == before


def test_a_harness_write_into_an_unrouted_silo_says_how_to_fix_it(fx: Fixture):
    """A fresh clone with no territory, and "stick that in your memory": the harness recipe
    writes into a bare silo the store never reads. The note is the only thing that says so."""
    silo = fx.projects / silo_name(str(fx.elsewhere)) / "memory"
    silo.mkdir(parents=True)
    stray = silo / "new-thing.md"
    stray.write_text("---\nname: new-thing\n---\nx\n")
    rc, out = post(fx, "Write", stray)
    note = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert rc == 0 and "unrouted silo" in note and "mem new-territory" in note
    # its own index, a linked silo and anything outside a silo stay quiet
    assert post(fx, "Write", silo / "MEMORY.md") == (0, "")
    assert post(fx, "Write", fx.projects / "x" / "notes.md") == (0, "")
    assert not (fx.store / "events").exists()


def test_powershell_commands_are_logged_like_bash_ones(fx: Fixture):
    at = f"$env:USERPROFILE/.claude/memory/{KIT}"
    for cmd in (
        f"Get-Content {at}/kit-sync-design.md",
        f"Set-Content -Path {at}/kit-sync-v1.md -Value x",
        "Select-String -Pattern backup -Path ~/.claude/memory/territories",
    ):
        assert bash(fx, cmd, tool="PowerShell") == (0, "")
    assert [(e["event"], e["path"], e["tool"]) for e in evs(fx)] == [
        ("read", f"{KIT}/kit-sync-design.md", "PowerShell"),
        ("write", f"{KIT}/kit-sync-v1.md", "PowerShell"),
        ("search", "territories", "PowerShell"),
    ]


def test_a_bash_append_to_a_moved_memorys_old_path_says_where_it_went(fx: Fixture):
    """Real on the work Mac, 2026-12-10: a session remembered the path from before a `mem mv`
    and appended to it, leaving a one-line file only a later audit noticed."""
    old = fx.store / KIT / "kit-sync-design.md"
    old.rename(fx.store / "territories/home/lab/kit-sync-design.md")
    old.write_text("text\n")
    cmd = f"echo text >> ~/.claude/memory/{KIT}/kit-sync-design.md"
    rc, out = bash(fx, cmd)
    note = json.loads(out)["hookSpecificOutput"]["additionalContext"]
    assert rc == 0 and f"`{KIT}/kit-sync-design.md` has no frontmatter" in note
    assert str(fx.store / "territories/home/lab/kit-sync-design.md") in note

    # no file of that name elsewhere: nothing to point at, so it names the two ways out
    (fx.store / KIT / "brand-new.md").write_text("text\n")
    _, out = bash(fx, f"echo text > ~/.claude/memory/{KIT}/brand-new.md")
    assert "`mem new`" in out and "`mem find brand new`" in out


def test_a_bash_write_that_leaves_a_memory_whole_stays_silent(fx: Fixture):
    f = fx.store / KIT / "kit-sync-design.md"
    f.write_text(f.read_text() + "\nmore\n")
    assert bash(fx, f"echo more >> ~/.claude/memory/{KIT}/kit-sync-design.md") == (0, "")
    index = fx.store / KIT / "MEMORY.md"  # an index needs no frontmatter to be one
    index.write_text("# console/kit\n")
    assert bash(fx, f"echo x > ~/.claude/memory/{KIT}/MEMORY.md") == (0, "")
