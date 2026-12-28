---
name: update
description: Bring memory up to date with this session's work. Use when the user asks to update, save or refresh memory, or when the idle memory check asks for it.
---

# update

Write down what a future session needs from this one, then say what changed.

1. **Gather.** Go back over the session since memory was last written: the whole session
   on a direct ask, the work the idle check counted when it asked. Collect each:
   - **decision**, with the reason behind it;
   - **status** that moved (built, merged, shipped, blocked, dropped), including news the
     user brought in from outside the session;
   - **lesson** learned the hard way: a gotcha, a real payload or file shape, a cause proven
     with evidence;
   - **open thread**: work left unfinished, and exactly where it stopped.

   Keep only what a future session could not get from the repo, its git history or its
   instruction files (`CLAUDE.md`, `AGENTS.md`, `GEMINI.md`). Done when every item is listed.
2. **Write.** For each item, `mem find` first. Edit the memory that already covers it,
   `mem supersede` one it overturns, and `mem new` only what no memory holds yet. Done when
   every listed item is in a memory, or you have decided it is not worth keeping.
3. **Report.** One line per memory written or edited: its slug and what changed. If nothing
   was worth keeping, reply with one line: `Nothing new for memory.`
4. **Hand back.** If your last message before this asked the user something, end by
   repeating that question, so it is the last thing on their screen.

A quiet session (`mem quiet`) still runs this when the user asks: quiet only stops the idle
check. If the user wants the idle check gone, for this session or for good, use the `quiet`
skill; it has the switch.
