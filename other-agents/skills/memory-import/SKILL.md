---
name: memory-import
description: Experimental and untested. Copy what this coding agent (Codex, Antigravity or another, not Claude Code) already remembers into the `mem` memory store. Use only when the user asks to import or migrate existing memory into the store.
---

# memory-import

**Nobody has tested this.** The author knows Claude Code's memory in detail and yours not at
all, so this skill sets the rules for the store's side and leaves your side to you. Tell the
user that before you start. Starting with an empty store and letting it fill up as you work is
the normal path, and a fine answer.

In Claude Code, stop: use the `memory-migrate` skill or `mem migrate` there instead.

## Rules

- **Copy, never move.** Do not edit, delete or switch off anything in the source.
- **Report only what you find.** If you cannot tell where your memories are kept, or cannot
  read the format, say so and stop. Do not reconstruct memories from what you think you know.
- **Write only through `mem`,** so each file gets the format the store expects.
- **No credentials.** Leave out any memory holding a password, key or token, and tell the user
  which one it was.

## Steps

1. **Find the source.** Work out where you keep memory between sessions: check your own
   documentation, then look on disk. Open some real files before deciding what the format is.
   Instruction files the user wrote (`AGENTS.md`, `GEMINI.md`, rules) already load on their
   own; leave them out unless the user asks.
2. **Propose, then wait.** Show the user the paths you found, how many memories are in them,
   which territory each group would go to, and what you would skip and why. Reuse territories
   from the store's `ROUTER.md` (`mem env store` prints the folder) where they fit. Write nothing until the user agrees.
3. **Mark the starting point.** `mem commit -m "before memory-import"`.
4. **Try one small group.** Create a missing territory with `mem new-territory <area>/<name>
   -d "<what it covers>" -p "<when to read it>"`. For each memory, `mem find` first so you do
   not write a duplicate, then:

       mem new <slug> -t <territory> -d "<the conclusion, in one line>" -v stable|slow|live

   with the body on stdin. Keep one fact per memory, keep the original wording where it
   matters, and end the body with the source path and the date it was written, if you know it.
   You have not checked these claims, so do not run `mem verified` on them.
5. **Check it with the user.** `mem render`, `mem audit -t <territory>`, then
   `mem commit -m "memory-import: <group>"`. Show the user two or three results beside their
   sources. Carry on with the other groups only once they are happy, one commit per group.
6. **Report** what was imported, what was skipped and why, and how to undo it: `mem log` lists
   the commits, and `mem revert <sha>` undoes one.
