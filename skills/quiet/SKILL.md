---
name: quiet
description: Keep this session out of memory. Use when the user says the session is a one-off, off the record, or not for memory.
---

# quiet

1. Run `mem quiet`. It marks this session so the idle memory check never fires in it again.
2. From here to the end of the session, write memory only when the user asks for it directly
   ("update your memory", or `/hybrid-memory:update`). Quiet has no undo, and needs none: a
   direct ask always works.
3. Reply in one line: this session stays out of memory unless they ask.
