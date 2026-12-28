"""Stop hook (`mem hook stop`, async with asyncRewake): the idle memory check.

In Antigravity (`--agent antigravity`) it is the end-of-turn commit instead: `turn_end`.

When a session that did real work goes idle, wake it once to ask whether memory needs an
update. Without it the user has to type "can you update your memory?": they did in 27 of the 83
sessions with 15+ tool calls that were on disk on 2026-12-18.

The hook is declared `asyncRewake`, so it runs in the background and the session never waits
on it. Exit 0 does nothing. Exit 2 wakes the model with this hook's **stderr** (stdout does
not reach it) under the `rewakeMessage` prefix, shown to the user as `rewakeSummary`. All of
that was checked in a real capture on 2.1.352, 2026-12-18. The turn that a rewake starts ends
with `stop_hook_active: true`, so a nudge never schedules another nudge.

In order, it exits 0 without a nudge when:

1. the session is headless: `CLAUDE_CODE_SESSION_ATTENDED=0` or an `sdk*` entrypoint (a real
   `claude -p` had `0` and `sdk-cli`), or `CLAUDE_MEMORY_NUDGE=0`;
2. `stop_hook_active` is set;
3. `mem quiet` marked the session (a `quiet` event in the events log);
4. too little work happened since this session's last memory write or last nudge: fewer than
   MIN_TOOL_CALLS tool calls and fewer than MIN_PROMPTS user prompts;
5. anything happened in the transcript within WAIT_S: the user replied, or a background
   task started a turn. File size is no signal for this: the stopped turn's own last entries
   are written after the hook starts. Only user and assistant entries timestamped more than
   GRACE_S after the hook started count.

Otherwise it logs a `nudge` event (the next nudge's work counts from there) and exits 2.

A user prompt is a `user` entry whose `origin.kind` is `human`. Rewakes are `task-notification`,
other sessions' messages are `peer`, skill loads are `isMeta`, and compaction summaries have no
origin. Checked across 773 transcript entries, 2026-12-18.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
import time
from pathlib import Path

from claude_hybrid_memory.env import STORE

WAIT_S = 60
GRACE_S = 5
MIN_TOOL_CALLS = 15
MIN_PROMPTS = 6

NUDGE = (
    "This session has been idle for {wait}s after {tools} tool calls and {prompts} user "
    "prompts since memory was last written. Invoke the `hybrid-memory:update` skill now. "
    "If nothing in that work is worth keeping, say so in one line and stop. This check is "
    "automatic; it is not a message from the user."
)


def main(sleep=time.sleep, agent: str = "claude") -> int:
    if agent == "antigravity":
        return turn_end()
    if headless(os.environ):
        return 0
    try:
        data = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        return 0
    session = data.get("session_id") or ""
    transcript = Path(data.get("transcript_path") or "")
    if data.get("stop_hook_active") or not session or not transcript.is_file():
        return 0
    store = Path(os.path.realpath(STORE))
    if not (store / "territories").is_dir():
        return 0
    state = session_state(store, session)
    if state["quiet"]:
        return 0
    tools, prompts = work_since(transcript, state["since"])
    if tools < MIN_TOOL_CALLS and prompts < MIN_PROMPTS:
        return 0
    start = time.time()
    offset = transcript.stat().st_size
    sleep(WAIT_S)
    if active_since(transcript, offset, start + GRACE_S):
        return 0
    from claude_hybrid_memory import events

    events.append(
        store,
        {
            "event": "nudge",
            "tool": "Stop hook",
            "session": session,
            "cwd": os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd", ""),
            "tools": tools,
            "prompts": prompts,
        },
    )
    print(NUDGE.format(wait=WAIT_S, tools=tools, prompts=prompts), file=sys.stderr)
    return 2


def turn_end() -> int:
    """Antigravity's Stop: re-render and commit, as SessionEnd does in Claude Code.

    Antigravity has no SessionEnd event, and its hooks run in the foreground (no
    `asyncRewake`), so the idle check cannot wait there. Stop fires at the end of every turn,
    so the store is committed per turn instead of per session: about 0.15 s on a 15 MB store,
    and nothing when the turn left the store unchanged. Always answers `{}`, which lets the
    turn end; a "continue" would start another model call."""
    try:
        data = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        data = {}
    try:
        store = Path(os.path.realpath(STORE))
        if (store / "territories").is_dir():
            from claude_hybrid_memory import render, storegit

            try:
                render.render_all(store)
            except Exception:
                pass  # a broken render must not cost the turn its commit
            storegit.commit(store, "turn end (antigravity)", data.get("conversationId") or "")
    finally:
        print("{}")
    return 0


def headless(env) -> bool:
    return (
        env.get("CLAUDE_MEMORY_NUDGE") == "0"
        or env.get("CLAUDE_CODE_SESSION_ATTENDED") == "0"
        or env.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk")
    )


def _ts(value) -> float | None:
    try:
        return dt.datetime.fromisoformat(str(value).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def session_state(store: Path, session: str) -> dict:
    """From this session's events: quiet or not, and when its work last started counting
    (its latest memory write or nudge; None for neither). Reads this month and last."""
    now = dt.datetime.now(dt.UTC)
    last = (now.replace(day=1) - dt.timedelta(days=1)).strftime("%Y-%m")
    since: float | None = None
    quiet = False
    for month in (last, now.strftime("%Y-%m")):
        f = store / "events" / f"{month}.jsonl"
        try:
            fh = f.open(encoding="utf-8", errors="replace")
        except OSError:
            continue
        with fh:
            for line in fh:
                if session not in line:
                    continue
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if e.get("session") != session:
                    continue
                kind = e.get("event")
                if kind == "quiet":
                    quiet = True
                elif kind in ("write", "nudge") and (t := _ts(e.get("ts"))) is not None:
                    since = t if since is None else max(since, t)
    return {"quiet": quiet, "since": since}


def _entries(transcript: Path, offset: int = 0):
    with transcript.open("rb") as fh:
        fh.seek(offset)
        for raw in fh:
            try:
                d = json.loads(raw)
            except ValueError:  # a line still being written
                continue
            if isinstance(d, dict) and not d.get("isSidechain"):
                yield d


def work_since(transcript: Path, since: float | None) -> tuple[int, int]:
    """(tool calls, user prompts) in the transcript after `since` (all of it for None)."""
    tools = prompts = 0
    for d in _entries(transcript):
        kind = d.get("type")
        if kind not in ("user", "assistant"):
            continue
        t = _ts(d.get("timestamp"))
        if since is not None and (t is None or t <= since):
            continue
        content = (d.get("message") or {}).get("content")
        if kind == "assistant" and isinstance(content, list):
            tools += sum(isinstance(c, dict) and c.get("type") == "tool_use" for c in content)
        elif kind == "user" and (d.get("origin") or {}).get("kind") == "human":
            prompts += 1
    return tools, prompts


def active_since(transcript: Path, offset: int, after: float) -> bool:
    """Whether a user or assistant entry past `offset` is timestamped after `after`."""
    for d in _entries(transcript, offset):
        if d.get("type") in ("user", "assistant"):
            t = _ts(d.get("timestamp"))
            if t is not None and t > after:
                return True
    return False
