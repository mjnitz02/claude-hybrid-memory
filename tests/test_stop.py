"""The idle memory check (`mem hook stop`) and `mem quiet`.

Synthetic content, real shapes. Every payload, env and transcript entry below copies the shape
of a real capture from 2026-12-18 (Claude Code 2.1.352):
- the Stop payload's keys, from an interactive session and a `claude -p` run;
- the env: interactive `CLAUDE_CODE_SESSION_ATTENDED=1` and `CLAUDE_CODE_ENTRYPOINT=cli`;
  headless `0` and `sdk-cli`;
- transcript `user` entries carrying `origin.kind` (`human`, `task-notification`, `peer`), skill
  loads as `isMeta`, compaction summaries as `isCompactSummary` with no origin, and tool
  results as user entries whose content is all `tool_result` blocks;
- the stopped turn's own entries, written to the transcript after the hook started, with
  timestamps from the moment the turn ended.
"""

from __future__ import annotations

import datetime as dt
import io
import json
from pathlib import Path

import pytest
from conftest import Fixture

from claude_hybrid_memory import cli, events
from claude_hybrid_memory.hooks import stop

SESSION = "0026c087-c1a0-4e59-b6c9-d6b248e1e755"
ATTENDED = {"CLAUDE_CODE_SESSION_ATTENDED": "1", "CLAUDE_CODE_ENTRYPOINT": "cli"}


def iso(t: float) -> str:
    d = dt.datetime.fromtimestamp(t, dt.UTC)
    return d.strftime("%Y-%m-%dT%H:%M:%S.") + f"{d.microsecond // 1000:03d}Z"


def tool_call(t: float) -> dict:
    return {
        "type": "assistant",
        "isSidechain": False,
        "timestamp": iso(t),
        "message": {"role": "assistant", "content": [{"type": "tool_use", "name": "Bash"}]},
    }


def tool_result(t: float) -> dict:
    return {
        "type": "user",
        "isSidechain": False,
        "timestamp": iso(t),
        "message": {"role": "user", "content": [{"type": "tool_result", "content": ""}]},
    }


def prompt(t: float, kind: str = "human", text: str = "go on") -> dict:
    return {
        "type": "user",
        "isSidechain": False,
        "timestamp": iso(t),
        "origin": {"kind": kind},
        "message": {"role": "user", "content": text},
    }


def reply(t: float) -> dict:
    return {
        "type": "assistant",
        "isSidechain": False,
        "timestamp": iso(t),
        "message": {"role": "assistant", "content": [{"type": "text", "text": "Done."}]},
    }


def write(path: Path, entries: list[dict]) -> None:
    with path.open("a", encoding="utf-8") as f:
        for e in entries:
            f.write(json.dumps(e, separators=(",", ":")) + "\n")


def event(store: Path, kind: str, t: float, session: str = SESSION) -> None:
    f = store / "events" / f"{dt.datetime.fromtimestamp(t, dt.UTC):%Y-%m}.jsonl"
    f.parent.mkdir(exist_ok=True)
    with f.open("a", encoding="utf-8") as fh:
        rec = {"ts": iso(t), "event": kind, "path": "", "tool": "x", "session": session}
        fh.write(json.dumps(rec) + "\n")


class Run:
    """One Stop: the payload on stdin, the env, and a sleep that can append to the transcript
    while the hook waits."""

    def __init__(self, fx: Fixture, tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
        self.store = fx.store
        self.transcript = tmp_path / f"{SESSION}.jsonl"
        self.transcript.touch()
        self.monkeypatch = monkeypatch
        self.slept = False
        self.during: list[dict] = []
        monkeypatch.setattr(stop, "STORE", fx.store)
        for k in ("CLAUDE_MEMORY_NUDGE", "CLAUDE_CODE_SESSION_ATTENDED", "CLAUDE_CODE_ENTRYPOINT"):
            monkeypatch.delenv(k, raising=False)
        for k, v in ATTENDED.items():
            monkeypatch.setenv(k, v)

    def sleep(self, _seconds: float) -> None:
        self.slept = True
        write(self.transcript, self.during)

    def __call__(self, **payload) -> tuple[int, str]:
        data = {
            "session_id": SESSION,
            "transcript_path": str(self.transcript),
            "cwd": "/work/repo",
            "permission_mode": "auto",
            "hook_event_name": "Stop",
            "stop_hook_active": False,
            "last_assistant_message": "Done.",
            "background_tasks": [],
            **payload,
        }
        self.monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(data)))
        err = io.StringIO()
        self.monkeypatch.setattr("sys.stderr", err)
        rc = stop.main(sleep=self.sleep)
        return rc, err.getvalue()

    def nudges(self) -> list[dict]:
        return [e for e in events.read_all(self.store) if e.get("event") == "nudge"]


@pytest.fixture
def run(fx: Fixture, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Run:
    return Run(fx, tmp_path, monkeypatch)


def busy(run: Run, n: int = stop.MIN_TOOL_CALLS, t0: float | None = None) -> float:
    t = t0 if t0 is not None else dt.datetime.now(dt.UTC).timestamp() - 600
    entries = [prompt(t)]
    for i in range(n):
        entries += [tool_call(t + 1 + i), tool_result(t + 1.5 + i)]
    write(run.transcript, entries)
    return t + n + 2


def test_real_work_then_idle_wakes_the_model_once(run: Run):
    busy(run)
    rc, err = run()
    assert rc == 2 and run.slept
    assert "hybrid-memory:update" in err and f"{stop.MIN_TOOL_CALLS} tool calls" in err
    [n] = run.nudges()
    assert n["session"] == SESSION and n["tools"] == stop.MIN_TOOL_CALLS


def test_too_little_work_never_waits(run: Run):
    busy(run, n=stop.MIN_TOOL_CALLS - 1)
    assert run() == (0, "") and not run.slept and not run.nudges()


@pytest.mark.parametrize(
    "env",
    [
        {"CLAUDE_CODE_SESSION_ATTENDED": "0", "CLAUDE_CODE_ENTRYPOINT": "sdk-cli"},
        {"CLAUDE_CODE_ENTRYPOINT": "sdk-py"},
        {"CLAUDE_MEMORY_NUDGE": "0"},
    ],
)
def test_headless_or_switched_off_is_never_nudged(run: Run, monkeypatch, env):
    busy(run)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    assert run() == (0, "") and not run.slept


def test_the_turn_a_nudge_started_does_not_nudge_again(run: Run):
    busy(run)
    assert run(stop_hook_active=True) == (0, "") and not run.slept


def test_a_quiet_session_is_never_nudged(run: Run):
    busy(run)
    event(run.store, "quiet", dt.datetime.now(dt.UTC).timestamp() - 1)
    assert run() == (0, "") and not run.slept


def test_another_sessions_quiet_does_not_count(run: Run):
    busy(run)
    event(run.store, "quiet", dt.datetime.now(dt.UTC).timestamp() - 1, session="other")
    assert run()[0] == 2


def test_only_human_prompts_count(run: Run):
    t = dt.datetime.now(dt.UTC).timestamp() - 600
    not_prompts = [
        prompt(t, "task-notification", "<task-notification>"),
        prompt(t, "peer", "a message from another session"),
        {**prompt(t, text="<system-reminder>"), "isMeta": True, "origin": None},
        {
            **prompt(t, text="This session is being continued"),
            "isCompactSummary": True,
            "origin": None,
        },
        tool_result(t),
    ]
    humans = [prompt(t + 1 + i) for i in range(stop.MIN_PROMPTS - 1)]
    write(run.transcript, not_prompts * 3 + humans)
    assert run() == (0, "")
    write(run.transcript, [prompt(t + 50)])
    rc, err = run()
    assert rc == 2 and f"{stop.MIN_PROMPTS} user prompts" in err


def test_work_before_the_last_memory_write_does_not_count(run: Run):
    end = busy(run)
    event(run.store, "write", end + 1)
    assert run() == (0, "") and not run.slept
    busy(run, t0=end + 2)
    assert run()[0] == 2


def test_a_nudge_resets_the_count(run: Run):
    busy(run)
    assert run()[0] == 2
    assert run() == (0, "")  # nothing new since that nudge
    busy(run, t0=dt.datetime.now(dt.UTC).timestamp() + 1)
    assert run()[0] == 2 and len(run.nudges()) == 2


def test_a_reply_while_waiting_cancels_the_nudge(run: Run):
    busy(run)
    run.during = [prompt(dt.datetime.now(dt.UTC).timestamp() + 30)]
    assert run() == (0, "") and run.slept and not run.nudges()


def test_a_background_task_turn_while_waiting_cancels_the_nudge(run: Run):
    busy(run)
    now = dt.datetime.now(dt.UTC).timestamp()
    run.during = [prompt(now + 20, "task-notification", "<task-notification>"), reply(now + 21)]
    assert run() == (0, "")


def test_the_stopped_turns_own_late_entries_are_not_activity(run: Run):
    # In the capture these landed after the hook started, timestamped when the turn ended.
    busy(run)
    run.during = [reply(dt.datetime.now(dt.UTC).timestamp())]
    assert run()[0] == 2


def test_through_the_cli_exit_2_reaches_claude_code(run: Run, monkeypatch):
    busy(run)
    monkeypatch.setattr(stop, "WAIT_S", 0)
    payload = {"session_id": SESSION, "transcript_path": str(run.transcript)}
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    assert cli.main(["hook", "stop"]) == 2


def test_a_missing_or_garbled_payload_fails_open(run: Run, monkeypatch):
    for raw in ("", "not json", json.dumps({"session_id": SESSION})):
        monkeypatch.setattr("sys.stdin", io.StringIO(raw))
        assert cli.main(["hook", "stop"]) == 0


def test_mem_quiet_marks_the_session(run: Run, fx: Fixture, monkeypatch, capsys):
    monkeypatch.delenv("CLAUDE_CODE_SESSION_ID", raising=False)
    assert cli.main(["quiet", "--root", str(fx.store)]) == 2
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", SESSION)
    assert cli.main(["quiet", "--root", str(fx.store)]) == 0
    assert "quiet" in capsys.readouterr().out
    busy(run)
    assert run() == (0, "")


def test_nudge_outcomes_count_writes_before_the_next_nudge():
    evs = [
        {"ts": "2026-12-18T10:00:00.000Z", "event": "nudge", "session": "a"},
        {"ts": "2026-12-18T10:01:00.000Z", "event": "write", "session": "a"},
        {"ts": "2026-12-18T11:00:00.000Z", "event": "nudge", "session": "a"},
        {"ts": "2026-12-18T11:00:00.000Z", "event": "nudge", "session": "b"},
        {"ts": "2026-12-18T11:05:00.000Z", "event": "write", "session": "c"},
        {"ts": "2026-12-18T11:06:00.000Z", "event": "quiet", "session": "d"},
    ]
    assert events.nudge_outcomes(evs) == {"sent": 3, "followed_by_write": 1, "quiet_sessions": 1}
