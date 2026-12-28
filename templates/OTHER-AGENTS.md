<!-- hybrid-memory begin: from templates/OTHER-AGENTS.md in claude-hybrid-memory -->
# Memory

You have a persistent memory: markdown files in one folder, the store, managed by the
`mem` command. `mem env store` prints where it is. It is yours to read and write, whatever the
folder is called.

**At the start of every session, before other work:**

1. Run `mem hook session-start` from the project directory. It prints JSON; read
   `additionalContext`. It names the territory (the topic folder) for this directory.
2. Read all of `ALWAYS.md` in the store. It holds rules that are always in force. If the
   output is cut short, read the rest in parts: it runs through the end of the memory router.
3. If step 1 named a territory, run `mem show <territory>`. Nothing loads it for you here,
   even where the output says it is auto-loaded. Follow any gates it lists.

**While you work:** `mem find <words>` searches and `mem show <slug>` reads one memory. When
the router's "PULL WHEN" line for another territory matches the task, `mem show` that too.

**When you learn something a future session needs** (a decision and its reason, a status that
moved, a lesson learned the hard way), and it is not already in the repo:

1. `mem find` first. If a memory covers it, edit that file at the path `mem show` prints.
2. Otherwise run `mem new <slug> -d "<the conclusion>" -v stable|slow|live`, with the body on
   stdin. Never create a memory file by hand.
3. Run `mem render`, then `mem commit`. No hook does either for you here.

Never run `git` on the store; use `mem log`, `mem diff` and `mem restore`. Where the memory
layer names a Claude Code tool or skill you do not have, do the same thing with your own tools.
<!-- hybrid-memory end -->
