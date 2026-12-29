# Antigravity

Antigravity is supported alongside Claude Code. The plugin carries hooks for both, and the
store and `mem` are the same, so one machine can use both tools on one memory. Everything here
was checked in real `agy` 1.6.4 sessions on 2026-12-28.

| | Claude Code | Antigravity |
|---|---|---|
| Install | `claude plugin install` | `agy plugin install`, plus one link (below) |
| Always-loaded layer (`ALWAYS.md`) | imported by a rules file | added by the session-start hook |
| The current repo's territory index | loaded through the repo's silo link | added by the session-start hook |
| Usage logging of memory reads and writes | yes | yes |
| Notes when a write looks like a duplicate | added to the session | added to the tool's result |
| Re-render and commit the store | at the end of the session | at the end of every turn |
| Idle memory check | yes | no |
| Importing existing memory (`mem migrate`) | yes | no, start fresh |

## Install

Needs `git`, and Python 3.12 or newer or [uv](https://docs.astral.sh/uv/), which can fetch one.

```sh
agy plugin install https://github.com/mjnitz02/claude-hybrid-memory
mkdir -p ~/.local/bin   # or any directory on your PATH
ln -s ~/.gemini/config/plugins/hybrid-memory/bin/mem ~/.local/bin/mem
mem install
```

The link is needed because Antigravity does not put a plugin's `bin/` on the agent's PATH, the
way Claude Code does. The hooks find `mem` on their own.

`mem install` creates the store at `~/.claude/memory`, gives it its own git history beside it,
and checks the hooks. If you use Claude Code too, keep that default so both share one memory.
It writes a rules file in `~/.claude` only when that folder exists, and only Claude Code reads it.

Then fill in `MACHINE.md` in the store and replace the example territories in `ROUTER.md`.

**Want the store somewhere else?** Set `CLAUDE_MEMORY_STORE` and `CLAUDE_PROJECTS_DIR` in your
shell profile before `mem install`. The names say Claude because the project does; nothing
about them needs Claude Code. All the settings are in [`commands.md`](commands.md#settings).
`agy` may reuse a background server started before you set them, and the hooks get that
server's environment, so run `agy server restart` afterwards. Then ask the agent to run
`mem env` and compare it with your terminal's.

## Permissions

The hooks read and write the store outside the agent's sandbox, so loading memory, logging and
committing need no permission. When the agent runs `mem` itself (`mem find`, `mem new`), it is
an ordinary command, and Antigravity may ask first or block writes outside your project. To
allow it, merge this into `~/.gemini/antigravity-cli/settings.json` with your own paths
(`mem env` prints all three):

```json
{
  "permissions": {
    "allow": [
      "command(mem)",
      "write_file(/Users/YOU/.claude/memory)",
      "write_file(/Users/YOU/.claude/memory.git)",
      "write_file(/Users/YOU/.claude/projects)"
    ]
  }
}
```

The format comes from Antigravity's docs. The live checks ran with permissions skipped, so this
block itself is not tested yet.

## Check it

Start a new session in one of your repos and ask: *"Which territory is this repo in, and what
does your memory say about it?"* The answer should come straight from the memory status the
session started with. A repo with no territory yet gets the command to make one.

Then have it save something small and run `mem log` in your terminal. A commit whose body says
`Trigger: turn end (antigravity)` means loading, writing and committing all work.

## Updating

`agy plugin` has no update command. Reinstall:

```sh
agy plugin uninstall hybrid-memory
agy plugin install https://github.com/mjnitz02/claude-hybrid-memory
```

This installs whatever is on `main`; releases are tags marking it (setup.md, "The plugin"). The `mem` link keeps working, since the path does not change.

## Skills

Antigravity loads all six of the plugin's skills (a `skills` list in its `plugin.json` does not
narrow that). `update` (save this session's work), `memory-retro` (the monthly cleanup),
`memory-restructure` and `memory-setup` only use `mem` and the store's files, so they carry
over, though none has been run in Antigravity yet. `quiet` and `memory-migrate` are for Claude
Code only: Antigravity has no idle check to turn off, and no Claude Code memory folders to
migrate.

## Cost on the free plan

The layer is part of every model call, as it is in Claude Code. In the checks, a short turn used
about 1% of the free weekly quota, and one turn of seven tool calls with a 28 KB layer used
about 7%. `agy usage` shows what is left. `mem budget` shows how big the layer is.

## Existing memory

Start fresh: the store fills up as you work. `mem migrate` reads Claude Code's memory folders
and calls `claude -p`, so it does not apply. There is an experimental, untested
`memory-import` skill in `other-agents/skills/` that has the agent copy its own notes in, one
small group at a time ([`other-agents.md`](other-agents.md#6-existing-memory-start-fresh-or-try-the-import-skill)).

## How it works

This section is for changing the integration, not for using it.

**Two plugins in one repo.** Claude Code reads `.claude-plugin/` and `hooks/hooks.json`.
Antigravity reads `.antigravity-plugin/plugin.json` and the root `hooks.json`. Each ignores the
other's files: `agy plugin validate .` warns that `hooks/hooks.json` is never loaded, and
`claude plugin validate .` does not mention the root `hooks.json`. Both run the same
`mem hook <event>` commands. Antigravity's add `--agent antigravity`, and
`src/claude_hybrid_memory/hooks/antigravity.py` translates the payloads and replies.
`install.ANTIGRAVITY_HOOKS` is what `hooks.json` must say, and `tests/test_plugin.py` holds the
two together.

Keep `.antigravity-plugin/`. Without it, `agy plugin install` converts the Claude Code
`hooks/hooks.json` itself. The converted hooks load, but they do nothing: Antigravity rejects
the Claude-shaped reply, and the hooks look for the repo in the wrong directory.

**What differs from Claude Code's hooks.** Real payloads are in `tests/fixtures/antigravity/`,
with paths replaced by placeholders. In short:

- Keys are camelCase. The session id is `conversationId`. `cwd` is the agent's working
  directory. The hook process runs in the plugin directory, so its own working directory is
  never the project.
- A tool call is `toolCall: {id, name, args}`: `run_command` (`CommandLine`), `read_file`
  (`Path`), `write_file` (`Path`, `Content`), `edit_file` (`Path`, `Target`, `Replacement`).
  Antigravity's own importer also maps Claude's tools to `view_file`, `write_to_file` and
  `replace_file_content`, which were not seen, so the adapter goes by the verb in the name and
  takes the first absolute path among the arguments.
- PostToolUse carries `result`, the tool's output, though Antigravity's docs say it does not.
- Replies are parsed as strict protojson: one unknown key and the whole reply is logged and
  dropped. SessionStart answers `injectSteps`, PostToolUse answers `{}` or `overwriteResult`
  (a replacement for the tool's result, so a note is appended to the original), and Stop
  answers `{}`.
- There is no SessionEnd event, and hooks run in the foreground, so the idle check's 60-second
  wait cannot work. Stop fires at the end of each turn. Committing there takes about 0.15 s and
  does nothing when the turn changed nothing.
- `ANTIGRAVITY_CONVERSATION_ID` is set for hooks and for the agent's own shell commands, so
  `mem new` and `mem commit` record the session the same way they do in Claude Code.

**Why the layer goes through the hook.** A rules file is capped at 24,000 bytes, which a
well-used layer passes, and always-on rules share a 20,000-token budget, past which they become
file pointers. A SessionStart system message carried a 28.6 KB layer whole.

**Working on it.** `task install-agy` links your checkout to
`~/.gemini/config/plugins/hybrid-memory` in place of an installed copy, so edits are live from
the next session, the way `task install` works for Claude Code. If you installed the plugin
before, run `agy plugin uninstall hybrid-memory` first: it will not replace a real directory.
It also checks that `mem` on your PATH runs the checkout. `agy` loads a symlinked plugin
(checked with `agy plugin list` on 1.6.4); a `plugins.json` entry pointing at the checkout did
not load.

**Checking a change.** Run `agy plugin validate .`, which should pass with three warnings (no
`version`, `AGENTS.md` and `hooks/hooks.json` not loaded). For a live check that leaves your
own setup alone:

- Make a scratch workspace with `git init`, and copy the plugin into its
  `.agents/plugins/hybrid-memory/`. A workspace `plugins.json` cannot point outside the workspace.
- Point `CLAUDE_MEMORY_STORE` and `CLAUDE_PROJECTS_DIR` at a scratch store.
- Run `agy --no-server --settings '{"trustedWorkspaces":["<workspace>"]}' -p "..."`.
  `--no-server` makes the hooks inherit your environment, and `--settings` trusts the
  workspace for that session only.
- Started from inside Claude Code, `agy` inherits `CLAUDE_CODE_SESSION_ID` and the rest. Unset
  them first, or `mem` records the wrong session.
- A hook that copies its stdin to a file captures new payloads. `agy usage` before and after
  shows what the run cost.

**Not built:** an MCP server for memory reads ([`direction.md`](direction.md)) would also work
in Antigravity, through `mcp_config.json`.
