# Other agents: Codex and Antigravity

**Best effort, not supported.** This project is built and tested on Claude Code. People have
reported it working in Codex and Antigravity, but the maintainer has no account for either and
has not run the steps below in them. The `mem` commands were checked with no Claude Code
present, and with the store outside `~/.claude`; the Codex and Antigravity paths and settings
come from their own docs, read 2026-12-22 and 2026-12-27. If a step is wrong, please open an issue saying what you did instead.

The store is markdown and `mem` is an ordinary command, so any agent that can run a shell and
read files can use both. What does not carry over is the automatic part: in Claude Code, hooks
load the memory and commit it. Here, a block of instructions asks the agent to do that itself.

| | Claude Code | Codex, Antigravity |
|---|---|---|
| Reading, searching and writing memory | yes | yes, the same commands |
| Always-loaded rules and router | loaded by the harness | the agent is told to read them |
| Territory for the current repo | loaded by the harness | the agent is told to read it |
| Re-render and commit | at session end | the agent is told to run them |
| Idle memory check, usage logging of file reads | yes | no |
| Importing the memory you already have | yes, `mem migrate` | start fresh, or try an untested skill (step 6) |

**The short way:** clone this repo, then ask your agent to "read `docs/other-agents.md` and set
this up for yourself". The steps are written so it can.

## 1. Install `mem` and create the store

Needs `git` and Python 3.12 or newer, or [uv](https://docs.astral.sh/uv/), which can fetch one.
Keep the clone: `mem` runs from it.

**Choose where the store goes first.** The default is `~/.claude/memory`. Keep it if you use
Claude Code too, so both share one memory. Otherwise put it anywhere you like by adding two
lines to your shell profile (`~/.zshrc`, `~/.bashrc`; on Windows, user environment variables)
and opening a new terminal. `~/.agents` is only an example, chosen because both tools already
read skills from there:

```sh
export CLAUDE_MEMORY_STORE="$HOME/.agents/memory"
export CLAUDE_PROJECTS_DIR="$HOME/.agents/projects"
```

The first is the memory itself, with its history beside it in `memory.git`. The second is
where `mem link` records which repo belongs to which territory. The names say Claude because
the project does; nothing about them needs Claude Code. All the settings are in
[`commands.md`](commands.md#settings).

```sh
git clone https://github.com/mjnitz02/claude-hybrid-memory
cd claude-hybrid-memory
mkdir -p ~/.local/bin && ln -s "$PWD/bin/mem" ~/.local/bin/mem   # any directory on your PATH
mem install
```

On Windows, use `uv tool install -e .` instead of the link: `ln -s` in Git Bash makes a copy,
which cannot find the clone.

`mem install` warns `install-no-plugin`. That is expected here. If there is a `~/.claude`
folder it also writes a rules file in it, which only Claude Code reads.

`mem env` shows where everything ended up. In the store, fill in `MACHINE.md` and replace the
example territories in `ROUTER.md`.

**The agent has to see the same variables**, or it will quietly use a second store at the
default path. Started from a terminal, it should inherit them. To be sure, or for a desktop
app, Codex can set them itself in `~/.codex/config.toml`:

```toml
[shell_environment_policy.set]
CLAUDE_MEMORY_STORE = "/Users/YOU/.agents/memory"
CLAUDE_PROJECTS_DIR = "/Users/YOU/.agents/projects"
```

We found no such setting in Antigravity's docs. In either tool, ask the agent to run `mem env`
and compare it with your terminal's.

**Updating:** `git pull` in the clone, then compare your copy of the block below with the new one.

## 2. Add the instructions

The block is [`templates/OTHER-AGENTS.md`](../templates/OTHER-AGENTS.md).

**Codex:** append it to `~/.codex/AGENTS.md` (or `$CODEX_HOME/AGENTS.md`). If you have an
`AGENTS.override.md` there, put it in that instead: Codex reads only one of the two.

```sh
mkdir -p ~/.codex
cat templates/OTHER-AGENTS.md >> ~/.codex/AGENTS.md
```

**Antigravity:** give it a rules file of its own. The `trigger` line is required; without it the
file is silently ignored.

```sh
mkdir -p ~/.gemini/config/rules
{ printf -- '---\ntrigger: always_on\n---\n\n'; cat templates/OTHER-AGENTS.md; } \
  > ~/.gemini/config/rules/hybrid-memory.md
```

The block points at `ALWAYS.md` rather than including it. Codex documents no file imports, and
Antigravity's stop at 24,000 bytes a file, which a well-used store passes.

## 3. Let the agent write to the store

The store is outside your project, so a sandbox may block it or ask each time. Three
directories matter, and `mem env` prints all of them: `store`, `history` and `projects`. The
examples show the defaults. Use absolute paths; neither tool documents `~` here.

**Codex**, in `~/.codex/config.toml` (for `workspace-write` mode; if the table is already
there, add to it):

```toml
[sandbox_workspace_write]
writable_roots = [
  "/Users/YOU/.claude/memory",
  "/Users/YOU/.claude/memory.git",
  "/Users/YOU/.claude/projects",
]
```

**Antigravity CLI**, merged into `~/.gemini/antigravity-cli/settings.json` (`write_file` also
grants reading). In the app, permissions are under **Settings > Permissions**.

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

## 4. Skills (optional)

Both tools read skills from `~/.agents/skills`. Two are worth having: `update` saves the
session's work to memory, and `memory-retro` is the monthly cleanup.

```sh
mkdir -p ~/.agents/skills
ln -s "$PWD/skills/update" "$PWD/skills/memory-retro" ~/.agents/skills/
```

Codex documents following symlinks. Antigravity's docs do not say; if the skills do not show
up, copy the folders instead. Skip `quiet`, `memory-setup` and `memory-migrate`, which are about
Claude Code itself.

## 5. Check it

Start a new session in one of your repos and ask: *"What does your memory say about this
repo, and which territory is it in?"* The agent should have run `mem hook session-start` and
read `ALWAYS.md` before answering. A repo with no territory yet gets the command to make one.

Then have it save something small, and run `mem log` in your terminal. A new commit means
reading, writing and permissions all work.

## 6. Existing memory: start fresh, or try the import skill

**Starting fresh is the recommended path.** The store fills up as you work, and nothing about
your agent's own memory has to change.

`mem migrate` will not help here: it was written against Claude Code's memory folders and calls
`claude -p`. There is no equivalent for Codex or Antigravity, because the maintainer does not
know how either one stores memory, and guessing at that would be worse than not offering it.

If you want to try anyway, there is an **experimental, untested** skill that hands the
question to your agent. The agent finds and reads its own memory; the skill only sets the rules
for writing it here: copy and never move, ask before writing, one small group first, a commit
per group so each can be undone.

```sh
ln -s "$PWD/other-agents/skills/memory-import" ~/.agents/skills/
```

Then ask your agent to use the `memory-import` skill. Read what it proposes before you agree.

## Do not load the Claude Code plugin into these tools

Codex can read this plugin's hook format, and `agy plugin import claude` converts Claude Code
plugins, so it is tempting. Leave the hooks out. The `Stop` hook waits 60 seconds in the
background and then wakes the session, using a Claude Code feature (`asyncRewake`) that neither
tool documents. Run in the foreground, it could hold up the end of a turn for that long. It also
reads Claude Code's transcript format.

A session-start hook looks feasible in both, since each can add context at that point. None
ships here because nobody has tested one. A working config from someone who uses either tool
would be a welcome contribution.
