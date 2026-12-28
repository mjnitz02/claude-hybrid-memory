"""`mem install`: stand up or repair this machine's store, behind the plugin.

The scripted form of setup.md steps 1 to 3d. The `hybrid-memory` plugin carries the
hooks and skills (hooks/hooks.json, skills/); this does what a plugin cannot: create the
store, give it its own history, and write the rules file that imports the always-loaded
layer. Every step looks before it changes anything and can be re-run: what is already right
is reported and left alone, and a store file is never overwritten. Then it runs each hook
the way Claude Code will, against a copy of the store, so a broken hook shows up here and
not in every session. `--dry-run` reports what would change, writes nothing, and runs no hook.

Machines set up before the plugin (2026-11-03) carry the old wiring: `mem` hooks merged
into settings.json and one symlink per skill in ~/.claude/skills. With the plugin there too,
both would run twice, so once the plugin is present they are removed (settings.json backed
up first). Without the plugin they are left alone: removing them would leave no hooks.

`--dev` loads a checkout as the plugin by symlinking it into ~/.claude/skills, which Claude
Code loads as `hybrid-memory@skills-dir`, so edits are live. `task install` does that.
`--dev --agent antigravity` symlinks it to where `agy plugin install` would copy it,
~/.gemini/config/plugins/hybrid-memory, which Antigravity loads the same way (checked on agy
1.6.4). `task install-agy` does that. Antigravity does not put the plugin's `bin/` on the
agent's PATH, so it also says whether `mem` is reachable, and how to link it if not.

It writes one file outside the store, ~/.claude/rules/claude-hybrid-memory.md, and only where
Claude Code's config directory exists. Not done here: editing MACHINE.md (only the user
knows what is true of this box) or ~/.claude/CLAUDE.md (theirs; it is read, never written),
territories and silo migration (steps 4 and 5, which change where sessions read memory from).
"""

from __future__ import annotations

import datetime as dt
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from claude_hybrid_memory import storegit
from claude_hybrid_memory.env import CLAUDE_DIR as CLAUDE
from claude_hybrid_memory.env import shown
from claude_hybrid_memory.findings import ERROR, INFO, WARN, Finding
from claude_hybrid_memory.hooks import session_start

REPO = Path(__file__).resolve().parents[2]
PLUGIN = "hybrid-memory"
MEM = REPO / "bin" / "mem"

DIRS = ("standing", "territories", "archive")
TEMPLATES = ("MACHINE.md", "GATES.md", "ROUTER.md", "RETRO.md")
# Skills the repo no longer ships. A pre-plugin link to one points at a directory that is
# gone, so the SKILL.md test below cannot recognise it; its name and target shape do.
RETIRED_SKILLS = ("memory-refine",)  # folded into memory-retro, 2026-12-08

# event -> (matcher, hook name): what hooks/hooks.json declares (tests/test_plugin.py holds
# the two together), and what the pre-plugin settings.json entries ran.
HOOKS = {
    "SessionStart": ("startup|resume|clear|compact", "session-start"),
    "PostToolUse": ("Read|Write|Edit|Bash|PowerShell", "post-tool"),
    "Stop": (None, "stop"),
    "SessionEnd": (None, "session-end"),
}

# event -> (matcher, hook name, timeout): what the root hooks.json declares for Antigravity,
# which runs each with `--agent antigravity` from the plugin directory. The matcher is the one
# Antigravity's own importer writes for Read|Write|Edit|Bash (checked on agy 1.6.4). There is
# no SessionEnd there; Stop commits at the end of each turn instead.
ANTIGRAVITY_HOOKS = {
    "SessionStart": (None, "session-start", 60),
    "PostToolUse": (
        "view_file|read_file|write_to_file|write_file|replace_file_content|edit_file|run_command",
        "post-tool",
        10,
    ),
    "Stop": (None, "stop", 30),
}


def is_ours(hook: dict, name: str) -> bool:
    """A settings.json hook entry that runs `mem hook <name>`, in either the args or the
    one-string form, or the old `tools/session_start.py` it replaced."""
    if not isinstance(hook, dict):
        return False
    line = " ".join([str(hook.get("command", ""))] + [str(a) for a in hook.get("args") or []])
    if name == "session-start" and "tools/session_start.py" in line:
        return True
    words = line.split()
    return bool(words) and Path(words[0].strip('"')).name == "mem" and f"hook {name}" in line


def drop_hooks(settings: dict) -> list[str]:
    """Take every `mem` hook out of `settings["hooks"]` in place; returns what went. A group
    left empty goes with it, and an event left empty too. Any other hook stays, including
    one that shared a group with ours."""
    hooks = settings.get("hooks")
    if not isinstance(hooks, dict):
        return []
    gone = []
    for event, (_, name) in HOOKS.items():
        groups = hooks.get(event)
        if not isinstance(groups, list):
            continue
        n = 0
        for g in groups:
            if isinstance(g, dict) and isinstance(g.get("hooks"), list):
                keep = [h for h in g["hooks"] if not is_ours(h, name)]
                n += len(g["hooks"]) - len(keep)
                g["hooks"] = keep
        if n:
            kept = [g for g in groups if not (isinstance(g, dict) and g.get("hooks") == [])]
            if kept:
                hooks[event] = kept
            else:
                del hooks[event]
            gone.append(f"{event}: removed `mem hook {name}`" + (f" x{n}" if n > 1 else ""))
    if not hooks:
        del settings["hooks"]
    return gone


def plugin_source(claude: Path) -> str | None:
    """Where this machine gets the plugin: a checkout in ~/.claude/skills (`skills-dir`), an
    install from a marketplace (`marketplace`), or nowhere. A session started with
    `--plugin-dir` cannot be seen from here."""
    manifest = claude / "skills" / PLUGIN / ".claude-plugin" / "plugin.json"
    try:
        if json.loads(manifest.read_text(encoding="utf-8")).get("name") == PLUGIN:
            return "skills-dir"
    except (OSError, ValueError, AttributeError):
        pass
    try:
        installed = json.loads(
            (claude / "plugins" / "installed_plugins.json").read_text(encoding="utf-8")
        ).get("plugins", {})
    except (OSError, ValueError, AttributeError):
        return None
    return "marketplace" if any(k.startswith(PLUGIN + "@") for k in installed) else None


def ensure_store(root: Path, repo: Path, dry: bool) -> list[Finding]:
    out = []
    made = [d for d in DIRS if not (root / d).is_dir()]
    if made:
        if not dry:
            for d in made:
                (root / d).mkdir(parents=True, exist_ok=True)
        out.append(
            Finding(
                INFO,
                "install-store",
                str(root),
                ("would create " if dry else "created ") + ", ".join(made),
            )
        )
    for t in TEMPLATES:
        dest = root / t
        if dest.exists():
            continue
        if not dry:
            text = (repo / "templates" / t).read_bytes()
            if t == "MACHINE.md":  # it states where the store is
                text = text.replace(b"~/.claude/memory", shown(root).encode())
            dest.write_bytes(text)
        out.append(
            Finding(
                INFO,
                "install-template",
                str(dest),
                ("would copy " if dry else "copied ") + f"templates/{t}",
            )
        )
        if t == "MACHINE.md":
            out.append(
                Finding(
                    WARN,
                    "install-edit-machine",
                    str(dest),
                    "fill in the machine name and this box's calibration (setup.md step 1)",
                )
            )
    if not out:
        out.append(Finding(INFO, "install-ok", str(root), "store directories and files present"))
    return out


def move_git(root: Path, dry: bool) -> list[Finding]:
    """A store set up before 2026-12-03 has its `.git` inside it, which makes the store a
    git root that worktrees and any other repo-from-cwd feature pick up (issue #29). Move it
    beside the store. Leftover worktrees or branches block the move, and the user removes
    them: they are listed, never deleted here."""
    new = storegit.git_dir(root)
    if dry:
        left = storegit.stray(root)
        if not left:
            return [Finding(INFO, "install-git-move", str(root / ".git"), f"would move to {new}")]
    else:
        r = storegit.move_out(root)
        if r.status == "moved":
            return [
                Finding(
                    INFO,
                    "install-git-move",
                    str(new),
                    f"moved the store's .git here, out of {root} (HEAD {r.sha}); `git` inside "
                    "the store now finds no repository, by design",
                )
            ]
        left = storegit.stray(root) if (root / ".git").is_dir() and not new.exists() else []
        if not left:
            return [Finding(ERROR, "install-git-move", str(root / ".git"), r.detail)]
    g = f"git -C {root}"
    steps = []
    for item in left:
        kind, rest = item.split(" ", 1)
        name = rest.split(" (", 1)[0]
        if kind == "worktree" and "prunable" in rest:
            steps.append(f"`{g} worktree prune` ({item})")
        elif kind == "worktree":
            force = " -f -f" if "locked" in rest else ""
            steps.append(f"`{g} worktree remove{force} {name}` ({item}; check it is clean first)")
        elif "NOT merged" in rest:
            steps.append(
                f"{item}: its commits are not on the store's branch; "
                f"look before `{g} branch -D {name}`"
            )
        else:
            steps.append(f"`{g} branch -d {name}` ({item})")
    return [
        Finding(
            ERROR,
            "install-git-stray",
            str(root / ".git"),
            f"{'would not' if dry else 'did not'} move the store's .git to {new}: it has "
            "leftovers from worktree agents (issue #29). Remove them, then re-run "
            "`mem install`. This is the one time git is run on the store by hand: "
            + "; ".join(steps),
        )
    ]


def ensure_git(root: Path, dry: bool, today: str) -> list[Finding]:
    out = []
    if (root / ".git").is_dir():
        out = move_git(root, dry)
        if any(f.level == ERROR for f in out):
            return out
    elif (root / ".git").exists():
        return [
            Finding(
                ERROR,
                "install-git",
                str(root / ".git"),
                "a .git file, not a directory, makes the store a git root; left alone. "
                "Remove it once you know where it points",
            )
        ]
    if storegit.is_repo(root):
        # a dry run leaves an unmoved .git where it is
        where = root / ".git" if (root / ".git").is_dir() else storegit.git_dir(root)
        missing = storegit.ignore_missing(root)
        if not missing:
            return out + [Finding(INFO, "install-ok", str(where), "store has its own history")]
        if not dry:
            storegit.ensure_ignore(root)
        return out + [
            Finding(
                INFO,
                "install-gitignore",
                str(root / ".gitignore"),
                ("would add " if dry else "added ") + ", ".join(missing),
            )
        ]
    top = storegit.enclosing(root) if root.is_dir() else None
    if top:
        return [
            Finding(
                ERROR,
                "install-git",
                str(root),
                f"sits inside the checkout {top}; refusing to nest a repository",
            )
        ]
    if dry:
        return [
            Finding(
                INFO,
                "install-git",
                str(root),
                "would `git init` the store and make a baseline commit",
            )
        ]
    r = storegit.init(root, today)
    if r.status == "committed":
        return [Finding(INFO, "install-git", str(root), f"initialized; {r.sha} {r.detail}")]
    return [Finding(ERROR, "install-git", str(root), r.detail)]


def ensure_dev_link(repo: Path, claude: Path, dry: bool) -> list[Finding]:
    """`--dev`: symlink the checkout into ~/.claude/skills as the plugin itself."""
    return link_checkout(
        repo, claude / "skills" / PLUGIN, dry, f"loads as {PLUGIN}@skills-dir", "remove it"
    )


def link_checkout(repo: Path, dest: Path, dry: bool, loads: str, fix: str) -> list[Finding]:
    """Symlink `dest` to the checkout, never replacing a real directory there."""
    if dest.is_symlink() and Path(os.path.realpath(dest)) == repo.resolve():
        return [Finding(INFO, "install-ok", str(dest), f"loads this checkout ({repo})")]
    if dest.exists() and not dest.is_symlink():
        return [
            Finding(
                ERROR,
                "install-dev-link",
                str(dest),
                f"exists and is not a symlink; left alone (wanted -> {repo}). To load the "
                f"checkout instead, {fix} and run this again",
            )
        ]
    if not dry:
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.is_symlink():
            dest.unlink()
        dest.symlink_to(repo.resolve())
    return [
        Finding(
            INFO,
            "install-dev-link",
            str(dest),
            f"{'would link' if dry else 'linked'} -> {repo.resolve()}; {loads} "
            "from the next session",
        )
    ]


# Where `agy plugin install` puts this plugin, and so where a dev link goes (antigravity.md).
AGY_PLUGIN = Path.home() / ".gemini" / "config" / "plugins" / PLUGIN


def ensure_agy_dev_link(repo: Path, agy: Path, dry: bool) -> list[Finding]:
    """`--dev --agent antigravity`: the checkout as Antigravity's plugin, and `mem` on PATH."""
    out = link_checkout(
        repo,
        agy,
        dry,
        "Antigravity loads it",
        f"`agy plugin uninstall {PLUGIN}` (an installed copy lives there)",
    )
    on_path = shutil.which("mem")
    if on_path and Path(os.path.realpath(on_path)) == (repo / "bin" / "mem").resolve():
        out.append(Finding(INFO, "install-ok", on_path, "`mem` on PATH runs this checkout"))
    else:
        found = f"`mem` on PATH is {on_path}" if on_path else "no `mem` on PATH"
        out.append(
            Finding(
                WARN,
                "install-mem-path",
                str(repo / "bin" / "mem"),
                f"{found}, and Antigravity does not add the plugin's bin/ for the agent. "
                f'Link it: ln -sf "{repo.resolve() / "bin" / "mem"}" ~/.local/bin/mem',
            )
        )
    return out


def ensure_plugin(
    repo: Path,
    claude: Path,
    dry: bool,
    stamp: str,
    source: str | None = None,
    agy: Path = AGY_PLUGIN,
    agy_planned: bool = False,
) -> list[Finding]:
    """The plugin must be there; once it is, the pre-plugin wiring must not be.
    `agy_planned`: a dry run that would link the checkout for Antigravity."""
    source = source or plugin_source(claude)
    if not source and (agy_planned or (agy / ".antigravity-plugin" / "plugin.json").is_file()):
        # Antigravity's install carries its own hooks and skills. Claude Code's pre-plugin
        # wiring stays put: removing it would leave Claude Code with no hooks at all.
        return [
            Finding(
                INFO,
                "install-ok",
                str(agy),
                "plugin present (antigravity); not installed for Claude Code",
            )
        ]
    if not source:
        return [
            Finding(
                WARN,
                "install-no-plugin",
                str(claude),
                f"the {PLUGIN} plugin is not installed, so no hook runs and no skill "
                "loads; see README (or `task install` for a dev checkout). Any "
                "pre-plugin hooks and skill links are left in place until it is",
            )
        ]
    out = [Finding(INFO, "install-ok", str(claude), f"plugin present ({source})")]
    # Pre-plugin links were only ever made for the memory-* skills. Later skills have
    # generic names (`update`, `quiet`), and a link by that name is someone else's skill.
    names = {
        p.parent.name
        for p in (repo / "skills").glob("*/SKILL.md")
        if p.parent.name.startswith("memory-")
    }
    skills = claude / "skills"
    for name in sorted(names | set(RETIRED_SKILLS)):
        link = skills / name
        target = Path(os.path.realpath(link))
        ours = (target / "SKILL.md").exists() or (
            name in RETIRED_SKILLS and target.name == name and not target.exists()
        )
        if link.is_symlink() and target.parent.name == "skills" and ours:
            if not dry:
                link.unlink()
            out.append(
                Finding(
                    INFO,
                    "install-legacy-skill",
                    str(link),
                    f"{'would remove' if dry else 'removed'} pre-plugin link -> "
                    f"{target}; "
                    + (
                        "the skill was retired"
                        if name in RETIRED_SKILLS
                        else "the plugin ships this skill"
                    ),
                )
            )
    path = claude / "settings.json"
    try:
        settings = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except (OSError, ValueError) as e:
        return out + [
            Finding(ERROR, "install-settings", str(path), f"not readable JSON, untouched: {e}")
        ]
    if not isinstance(settings, dict):
        return out + [Finding(ERROR, "install-settings", str(path), "unexpected shape, untouched")]
    gone = drop_hooks(settings)
    if gone and not dry:
        backup = path.with_name(f"{path.name}.bak-{stamp}")
        backup.write_bytes(path.read_bytes())
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, path)
        gone.append(f"backup at {backup.name}")
    return out + [
        Finding(
            INFO,
            "install-legacy-hook",
            str(path),
            ("would: " if dry else "")
            + g
            + ("" if g.startswith("backup") else "; the plugin runs it now"),
        )
        for g in gone
    ]


def ensure_rules(claude_md: Path, root: Path, dry: bool) -> list[Finding]:
    """Write the rules file that imports ALWAYS.md (setup.md step 3d). That import is the
    only way the layer reaches a session, since the hook's output is capped at 10,000 chars.
    `mem` owns the file, so a drifted one is rewritten. A CLAUDE.md that also imports the
    layer loads it twice; that is reported, and CLAUDE.md is never written. With no config
    directory there is no Claude Code to read the file, so none is made."""
    config = claude_md.parent
    if not config.is_dir() and config not in root.parents:
        why = "no such directory, so no Claude Code here: rules file not written"
        return [Finding(INFO, "install-rules-skipped", str(config), why)]
    rules = session_start.rules_path(claude_md)
    want = session_start.rules_text(root)
    out = []
    if session_start.read(rules) + "\n" == want:
        out.append(Finding(INFO, "install-ok", str(rules), "imports the always-loaded layer"))
    else:
        verb = "rewrite" if rules.exists() else "write"
        if not dry:
            rules.parent.mkdir(parents=True, exist_ok=True)
            tmp = rules.with_name(rules.name + ".tmp")
            tmp.write_text(want, encoding="utf-8")
            os.replace(tmp, rules)
        out.append(
            Finding(
                INFO,
                "install-rules",
                str(rules),
                (f"would {verb}" if dry else f"{verb[:-1]}ten")
                + ": imports the always-loaded layer",
            )
        )
    if session_start.imports(root, claude_md):
        out.append(
            Finding(
                WARN,
                "install-imported-twice",
                str(claude_md),
                f"also imports the layer, so it loads twice; delete the "
                f"`{session_start.import_line(root)}` line (and its `# Memory` "
                "block) from it",
            )
        )
    return out


CHECK_SESSION = "mem-install-check"


def _hook(mem: str, name: str, payload: dict, env: dict) -> tuple[int, str, float]:
    # Windows cannot exec a #!/bin/sh file; bin/mem started us from Git Bash, so `sh` is on PATH
    sh = [shutil.which("sh") or "sh"] if os.name == "nt" else []
    t0 = time.perf_counter()
    try:
        p = subprocess.run(
            [*sh, mem, "hook", name],
            input=json.dumps(payload),
            capture_output=True,
            text=True,
            env=env,
            timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired) as e:
        return -1, str(e), (time.perf_counter() - t0) * 1000
    return p.returncode, p.stdout, (time.perf_counter() - t0) * 1000


def check_hooks(root: Path, mem: str, repo: Path, claude: Path = CLAUDE) -> list[Finding]:
    """Run the three hooks as Claude Code will (setup.md, the checks under 3 to 3c),
    against a throwaway copy of the store, so nothing real is logged or committed.

    Every hook fails open, so an exit code alone proves little: each check looks for the
    effect instead. session-start hands over a non-empty context under the harness's
    persist threshold and renders ALWAYS.md; post-tool logs a read of
    a memory and stays silent; session-end commits a probe file left in the copy."""
    if not Path(mem).is_file():
        return [Finding(WARN, "install-check-skipped", mem, "no binary here; hooks not run")]
    out = []

    def bad(name: str, why: str) -> None:
        out.append(Finding(ERROR, f"install-check-{name}", mem, why))

    with tempfile.TemporaryDirectory(prefix="mem-install-check-") as tmp:
        copy = Path(tmp) / "memory"
        shutil.copytree(root, copy, symlinks=True, ignore=shutil.ignore_patterns(".cache"))
        if storegit.git_dir(root).is_dir():
            shutil.copytree(storegit.git_dir(root), storegit.git_dir(copy), symlinks=True)
        env = {
            **os.environ,
            "CLAUDE_MEMORY_STORE": str(copy),
            "CLAUDE_PROJECT_DIR": str(repo),
            "CLAUDE_CONFIG_DIR": str(claude),
        }

        rc, so, ms = _hook(mem, "session-start", {"source": "startup"}, env)
        try:
            ctx = json.loads(so)["hookSpecificOutput"]["additionalContext"] if rc == 0 else ""
        except (ValueError, KeyError, TypeError):
            ctx = ""
        limit = session_start.HOOK_OUTPUT_LIMIT
        if ctx and len(ctx) > limit:
            bad(
                "session-start",
                f"{len(ctx):,} chars of context, past the harness's "
                f"{limit:,}; sessions would see only a 2 KB preview of it",
            )
        elif ctx and (copy / session_start.ALWAYS).is_file():
            out.append(
                Finding(
                    INFO,
                    "install-check-session-start",
                    mem,
                    f"ok, {len(ctx):,} chars of context, ALWAYS.md rendered, {ms:.0f} ms",
                )
            )
        elif ctx:
            bad("session-start", "no ALWAYS.md rendered; the rules file would import nothing")
        else:
            bad(
                "session-start",
                f"exit {rc}, no context; every session would start without "
                "the router. Try `mem hook session-start` by hand",
            )

        target = next(iter(sorted((copy / "standing").glob("*.md"))), copy / "ROUTER.md")
        read = {
            "tool_name": "Read",
            "tool_input": {"file_path": str(target)},
            "session_id": CHECK_SESSION,
            "cwd": str(repo),
        }
        rc, so, ms = _hook(mem, "post-tool", read, env)
        logged = any(
            CHECK_SESSION in f.read_text(encoding="utf-8")
            for f in (copy / "events").glob("*.jsonl")
        )
        if rc == 0 and not so and logged:
            out.append(
                Finding(
                    INFO, "install-check-post-tool", mem, f"ok, a memory read logged, {ms:.0f} ms"
                )
            )
        else:
            bad("post-tool", f"exit {rc}, output {so[:80]!r}, read logged: {logged}")

        # a change for the hook to commit, so "clean afterwards" means it committed something
        (copy / f"{CHECK_SESSION}.md").write_text("probe\n", encoding="utf-8")
        rc, so, ms = _hook(
            mem, "session-end", {"reason": "other", "session_id": CHECK_SESSION}, env
        )
        left = storegit.pending(copy) if storegit.is_repo(copy) else ["(no repository)"]
        if rc == 0 and not left:
            out.append(
                Finding(
                    INFO, "install-check-session-end", mem, f"ok, a change committed, {ms:.0f} ms"
                )
            )
        else:
            bad("session-end", f"exit {rc}, still uncommitted: {', '.join(left[:5])}")
    return out


def run(
    root: Path,
    repo: Path = REPO,
    claude: Path = CLAUDE,
    mem: Path = MEM,
    dry: bool = False,
    dev: bool = False,
    agent: str = "claude",
    agy: Path = AGY_PLUGIN,
) -> list[Finding]:
    now = dt.datetime.now()
    claude_dev = dev and agent == "claude"
    link = ensure_dev_link(repo, claude, dry) if claude_dev else []
    if dev and agent == "antigravity":
        link = ensure_agy_dev_link(repo, agy, dry)
    # a dry run that would link the checkout counts it as present
    source = "skills-dir" if claude_dev and dry else None
    agy_planned = dev and dry and agent == "antigravity"
    stamp = now.strftime("%Y%m%d-%H%M%S")
    out = (
        ensure_store(root, repo, dry)
        + ensure_git(root, dry, now.date().isoformat())
        + link
        + ensure_plugin(repo, claude, dry, stamp, source, agy, agy_planned)
        + ensure_rules(claude / "CLAUDE.md", root, dry)
    )
    if dry or any(f.level == ERROR for f in out):
        return out
    return out + check_hooks(root, str(mem), repo, claude)
