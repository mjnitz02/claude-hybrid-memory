"""Antigravity's hook contract, translated to and from the Claude Code one the hooks are written in.

Antigravity reads the plugin's root `hooks.json` (Claude Code reads `hooks/hooks.json`, and
each ignores the other's), which runs the same `mem hook <event>` commands with
`--agent antigravity`. Each hook turns the payload into the Claude Code shape with
`to_claude`, does its usual work, and answers in Antigravity's shape. Nothing here runs for
Claude Code, so the Claude path's imports are unchanged (tests/test_import_discipline.py).

Checked against real payloads from agy 1.6.4 on 2026-12-28 (tests/fixtures/antigravity/):

- Keys are camelCase. The session is `conversationId`. `cwd` is the agent's working directory;
  the hook process itself runs in the plugin directory, so `os.getcwd()` is never the project.
- A tool call is `toolCall: {id, name, args}`. Seen: `run_command` (`CommandLine`), `read_file`
  (`Path`), `write_file` (`Path`, `Content`), `edit_file` (`Path`, `Target`, `Replacement`).
  Antigravity's own importer maps Claude's Read|Write|Edit to `view_file|read_file`,
  `write_to_file|write_file` and `replace_file_content|edit_file`, and the other names were
  not seen, so a name is classified by its verb and the file is the first absolute path among
  the arguments, not a fixed key.
- PostToolUse carries `result`, the tool's output (its docs say it does not).

Replies are parsed as strict protojson: one unknown key voids the whole reply, which is logged
and ignored. So every reply is exactly one of these, and `{}` when there is nothing to say:

- SessionStart: `{"injectSteps": [{"systemMessage": {"systemMessage": text}}]}`
- PostToolUse: `{"overwriteResult": text}` replaces the tool's result. There is no side channel
  for a note, so a note is appended to the result the payload carried, and dropped when it
  carried none (replacing a result with only the note would lose the tool's output).
- Stop: `{}` lets the turn end.
"""

from __future__ import annotations

import json
import os

READ_VERBS = ("read", "view")
WRITE_VERBS = ("write", "edit", "replace")


def tool_kind(name: str) -> str:
    """`Read`, `Write` or `Bash` for an Antigravity tool name, else empty."""
    if name == "run_command":
        return "Bash"
    if any(v in name for v in WRITE_VERBS):
        return "Write"
    if any(v in name for v in READ_VERBS):
        return "Read"
    return ""


def file_arg(args: dict) -> str:
    """The file a file tool acted on: its first absolute-path argument."""
    for value in args.values():
        if isinstance(value, str) and "\n" not in value and os.path.isabs(value):
            return value
    return ""


def to_claude(data: dict) -> dict:
    """An Antigravity payload in the shape the Claude Code hooks read. `tool_name` is the
    kind (`Read`, `Write`, `Bash`), which picks the code path; `agent_tool` keeps the real
    name for the events log."""
    call = data.get("toolCall") or {}
    name = call.get("name") or ""
    args = call.get("args") or {}
    kind = tool_kind(name)
    out = {
        "session_id": data.get("conversationId") or "",
        "cwd": data.get("cwd") or "",
        "transcript_path": data.get("transcriptPath") or "",
        "agent_tool": name,
    }
    if kind == "Bash":
        out.update(tool_name="Bash", tool_input={"command": args.get("CommandLine") or ""})
    elif kind:
        out.update(tool_name=kind, tool_input={"file_path": file_arg(args)})
    return out


def cwd(data: dict) -> str:
    """The agent's working directory: `cwd`, else the first workspace path."""
    return data.get("cwd") or next(iter(data.get("workspacePaths") or []), "")


def session_start(text: str) -> str:
    return json.dumps({"injectSteps": [{"systemMessage": {"systemMessage": text}}]} if text else {})


def post_tool(note: str, data: dict) -> str:
    result = data.get("result")
    if not note or not isinstance(result, str):
        return "{}"
    return json.dumps({"overwriteResult": f"{result}\n\n[hybrid-memory] {note}"})
