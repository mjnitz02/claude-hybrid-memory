---
name: quiet
description: Turn off the idle memory check (the automatic "Memory check" prompts or nudges), for this session or for good. Use when the user says the session is a one-off, off the record, or not for memory, or asks to stop, disable or re-enable automatic memory prompts.
---

# quiet

Pick by what the user asked for:

- **The skill run on its own (`/quiet`, no other words), or a session called a one-off or off
  the record:** this session only. Do not ask, however far along the session is.
- **"For good", "always", "globally", "every session", or turning it back on:** always.
- **A request to stop the prompts that does not say for how long:** ask which.

## This session only

1. Run `mem quiet`. It marks this session so the idle memory check never fires in it again.
2. From here to the end of the session, write memory only when the user asks for it directly
   ("update your memory", or `/hybrid-memory:update`). Quiet has no undo, and needs none: a
   direct ask always works.
3. Reply in one line: this session stays out of memory unless they ask, and they can say
   "always" to turn the idle check off everywhere.

## Always, in every session

The switch is one environment variable, set in the user's `~/.claude/settings.json`:

    "env": { "CLAUDE_MEMORY_NUDGE": "0" }

1. Read the file and merge the key into the `env` object it already has, or add one. Keep
   everything else as it is. If the edit is refused, give the user the line to add.
2. Run `mem quiet` too, so this session stops whether or not it has picked up the new setting.
3. Tell them what changed: the file, the line, and that `"1"` turns the check back on. This
   session stays quiet either way. (Deleting the line works too, but only from the next
   launch.)

That line is the whole fix. Do not edit the plugin's files or its `hooks.json` (an update
overwrites them), do not set `disableAllHooks` or disable the plugin (both stop the memory
layer loading too), and do not write a memory or a `CLAUDE.md` rule about it: the check is a
hook, so an instruction cannot stop it.

The switch stops only the idle check. Claude can still save a memory while it works. If the
user wants that stopped as well, say that this switch does not cover it.
