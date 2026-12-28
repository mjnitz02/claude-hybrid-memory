#!/usr/bin/env bash
# Use the plugin for real, through bin/mem, in a throwaway home: CI runs this where the unit
# tests cannot reach (Git Bash on Windows, and a machine with a Python but no uv).
#
#     bash tests/smoke.sh NEW_EMPTY_DIR
set -euo pipefail

mem=$(cd "$(dirname "$0")/.." && pwd)/bin/mem
native() { if command -v cygpath > /dev/null; then cygpath -w "$1"; else printf '%s\n' "$1"; fi; }

mkdir -p "$1/home/repo"
cd "$1/home/repo"
git init -q
HOME=$(cd .. && pwd)
USERPROFILE=$(native "$HOME")
CLAUDE_PROJECT_DIR=$(native "$PWD")
export HOME USERPROFILE CLAUDE_PROJECT_DIR
export GIT_AUTHOR_NAME=ci GIT_AUTHOR_EMAIL=ci@example.invalid
export GIT_COMMITTER_NAME=ci GIT_COMMITTER_EMAIL=ci@example.invalid
unset XDG_CACHE_HOME CLAUDE_MEMORY_STORE CLAUDE_PROJECTS_DIR
note=$HOME/.claude/memory/territories/ci/smoke/smoke-note.md

echo "--- install, which runs the hooks"
"$mem" install
echo "--- the Python it found: $(cat "$HOME"/.cache/claude-hybrid-memory/python-*)"
echo "--- link this repo to a territory, and write through it"
"$mem" new-territory ci/smoke --new-area -d 'Smoke test' -p 'never' --link
echo 'Body.' | "$mem" new smoke-note -d 'A café · note' -v stable
test -f "$note"
ls "$HOME"/.claude/projects/*/memory/smoke-note.md
"$mem" show smoke-note | grep -F 'A café · note'
"$mem" hook session-start < /dev/null | grep -F 'ci/smoke'
echo "--- a read is logged however the path is written"
jq -n --arg p "$(native "$note")" '{tool_name: "Read", session_id: "s-read", tool_input: {file_path: $p}}' |
  "$mem" hook post-tool
jq -n --arg c "cat $note" '{tool_name: "Bash", session_id: "s-bash", tool_input: {command: $c}}' |
  "$mem" hook post-tool
for s in s-read s-bash; do
  grep -F "$s" "$HOME"/.claude/memory/events/*.jsonl |
    grep -F 'territories/ci/smoke/smoke-note.md'
done
echo "--- ok"
