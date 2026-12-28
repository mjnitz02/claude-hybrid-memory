"""The hooks in Antigravity (`--agent antigravity`), driven with payloads captured from agy 1.6.4.

tests/fixtures/antigravity/ holds real payloads from a live session on 2026-12-28, with paths
replaced by `{home}`, `{store}` and `{ws}` and the prompt and a `$PATH` dump left out. Only
those placeholders and the paths a test points a tool at are changed here; keys, nesting and
tool argument names are as Antigravity sent them.

Its replies are parsed as strict protojson, where one unknown key voids the whole reply, so
these tests check the exact key set of everything printed, not only that the text is there.
"""

from __future__ import annotations

import json
import subprocess
import time
from pathlib import Path

from conftest import REPO, Fixture, mem_cmd

from claude_hybrid_memory import events, storegit

FIXTURES = REPO / "tests" / "fixtures" / "antigravity"


def payload(fx: Fixture, name: str, **tool_args) -> dict:
    text = (FIXTURES / f"{name}.json").read_text(encoding="utf-8")
    for k, v in {"{store}": fx.store, "{ws}": fx.repo, "{home}": fx.home}.items():
        text = text.replace(k, str(v).replace("\\", "\\\\"))
    data = json.loads(text)
    if tool_args:
        data["toolCall"]["args"].update({k: str(v) for k, v in tool_args.items()})
    return data


def hook(fx: Fixture, event: str, data: dict | str) -> tuple[str, float]:
    """Run `mem hook <event> --agent antigravity` the way Antigravity does: from the plugin
    directory, with no CLAUDE_PROJECT_DIR worth trusting (it points elsewhere here)."""
    raw = data if isinstance(data, str) else json.dumps(data)
    t = time.perf_counter()
    p = subprocess.run(
        mem_cmd("hook", event, "--agent", "antigravity"),
        input=raw,
        capture_output=True,
        text=True,
        env=fx.env(cwd=fx.elsewhere),
        cwd=REPO,
        timeout=30,
    )
    assert p.returncode == 0, p.stderr
    return p.stdout, time.perf_counter() - t


def injected(out: str) -> str:
    reply = json.loads(out)
    assert set(reply) == {"injectSteps"}
    [step] = reply["injectSteps"]
    assert set(step) == {"systemMessage"} and set(step["systemMessage"]) == {"systemMessage"}
    return step["systemMessage"]["systemMessage"]


def evs(fx: Fixture) -> list[dict]:
    return list(events.read_all(fx.store))


def test_session_start_injects_the_layer_and_the_territory_for_the_payloads_cwd(fx: Fixture):
    out, _ = hook(fx, "session-start", payload(fx, "session_start"))
    text = injected(out)
    assert text.startswith("# MEMORY STATUS")
    assert "Territory for this directory: **console/kit**. Its MEMORY.md is below" in text
    assert "NOT in context" not in text  # nothing to import here: the layer is in the reply
    always = (fx.store / "ALWAYS.md").read_text(encoding="utf-8").strip()
    index = (fx.store / "territories/console/kit/MEMORY.md").read_text(encoding="utf-8").strip()
    assert text.index(always) < text.index(index)


def test_session_start_with_no_store_still_answers_in_shape(fx: Fixture, tmp_path: Path):
    env = fx.env() | {"CLAUDE_MEMORY_STORE": str(tmp_path / "none")}
    p = subprocess.run(
        mem_cmd("hook", "session-start", "--agent", "antigravity"),
        input=json.dumps(payload(fx, "session_start")),
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )
    assert "Memory is not set up" in injected(p.stdout)


def test_read_file_logs_a_read_under_the_conversation(fx: Fixture):
    target = fx.store / "territories/console/kit/kit-sync-design.md"
    data = payload(fx, "post_read_file", Path=target)
    assert hook(fx, "post-tool", data)[0].strip() == "{}"
    [e] = evs(fx)
    assert (e["event"], e["path"]) == ("read", "territories/console/kit/kit-sync-design.md")
    assert e["tool"] == "read_file" and e["session"] == data["conversationId"]
    assert e["cwd"] == str(fx.repo)


def test_edit_file_counts_as_a_write(fx: Fixture):
    target = fx.store / "territories/console/kit/kit-sync-design.md"
    hook(fx, "post-tool", payload(fx, "post_edit_file", Path=target))
    assert [(e["event"], e["tool"]) for e in evs(fx)] == [("write", "edit_file")]


def test_a_note_rides_on_the_tool_result(fx: Fixture):
    new = fx.store / "territories/home/lab/lab-nightly-backups.md"
    new.write_text(
        "---\nname: lab-nightly-backups\nkind: territory\n"
        "description: lab backup plan — nightly backups, verified by hand\n---\n\n"
        "Nightly at 03:00.\n",
        encoding="utf-8",
    )
    data = payload(fx, "post_write_file", Path=new)
    reply = json.loads(hook(fx, "post-tool", data)[0])
    assert set(reply) == {"overwriteResult"}
    result = reply["overwriteResult"]
    assert result.startswith(data["result"] + "\n\n[hybrid-memory] ")
    assert "`lab-backup-plan`" in result and "mem supersede <old> lab-nightly-backups" in result


def test_a_note_is_dropped_rather_than_replace_a_missing_result(fx: Fixture):
    new = fx.store / "territories/home/lab/lab-nightly-backups.md"
    new.write_text(
        "---\nname: lab-nightly-backups\nkind: territory\n"
        "description: lab backup plan — nightly backups, verified by hand\n---\n\nBody.\n",
        encoding="utf-8",
    )
    data = payload(fx, "post_write_file", Path=new)
    del data["result"]
    assert hook(fx, "post-tool", data)[0].strip() == "{}"
    assert [e["event"] for e in evs(fx)] == ["write"]  # still logged


def test_a_shell_command_naming_a_memory_logs_it(fx: Fixture):
    target = fx.store / "territories/console/kit/kit-sync-design.md"
    data = payload(fx, "post_run_command", CommandLine=f"cat {target}")
    assert hook(fx, "post-tool", data)[0].strip() == "{}"
    [e] = evs(fx)
    assert (e["event"], e["tool"]) == ("read", "run_command")


def test_mem_itself_is_not_double_counted(fx: Fixture):
    # the captured command is a real `mem new`, which logs its own write
    data = payload(fx, "post_run_command")
    assert data["toolCall"]["args"]["CommandLine"].split("|")[-1].strip().startswith("mem new")
    data["result"] = data["result"].replace("territories/", f"{fx.store}/territories/")
    assert hook(fx, "post-tool", data)[0].strip() == "{}"
    assert evs(fx) == []


def test_anything_else_answers_empty_json(fx: Fixture):
    for data in (payload(fx, "post_edit_file"), "not json", ""):
        assert hook(fx, "post-tool", data)[0].strip() == "{}"
    assert evs(fx) == []


def test_stop_commits_the_turn_and_never_waits(fx: Fixture):
    git = [*storegit.git_command(fx.store)]
    for args in (
        ["init", "-q"],
        ["config", "user.email", "fixture@example.invalid"],
        ["config", "user.name", "Fixture"],
    ):
        subprocess.run(git + args, check=True)
    (fx.store / ".gitignore").write_text(".cache/\nALWAYS.md\n", encoding="utf-8")
    subprocess.run(git + ["add", "-A"], check=True)
    subprocess.run(git + ["commit", "-q", "-m", "Baseline"], check=True)
    (fx.store / "territories/console/kit/kit-sync-design.md").write_text(
        "---\nname: kit-sync-design\nkind: territory\ndescription: Edited.\n---\n\nNew.\n",
        encoding="utf-8",
    )
    data = payload(fx, "stop")
    out, took = hook(fx, "stop", data)
    assert out.strip() == "{}" and took < 10  # the Claude Code Stop hook waits 60 s
    body = subprocess.run(git + ["log", "-1", "--format=%B"], capture_output=True, text=True)
    assert f"Trigger: turn end (antigravity) · session {data['conversationId']}" in body.stdout
    out, _ = hook(fx, "stop", data)  # nothing changed since: no empty commit
    log = subprocess.run(git + ["log", "--format=%s"], capture_output=True, text=True).stdout
    assert out.strip() == "{}" and len(log.splitlines()) == 2


def test_an_unknown_agent_does_nothing(fx: Fixture):
    p = subprocess.run(
        mem_cmd("hook", "session-start", "--agent", "codex"),
        input="{}",
        capture_output=True,
        text=True,
        env=fx.env(),
        timeout=30,
    )
    assert p.returncode == 0 and p.stdout == "" and "unknown agent" in p.stderr
