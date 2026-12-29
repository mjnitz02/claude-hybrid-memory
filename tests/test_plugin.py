"""The plugin's own files agree with the code: manifest names, hooks, the `bin/mem` shim.

`claude plugin validate` is not run here, so CI needs no Claude CLI; it is run by hand when
these files change (setup.md, "The plugin").
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import venv
from dataclasses import dataclass
from pathlib import Path

import pytest
from conftest import REPO, SRC, run

from claude_hybrid_memory import install

MANIFEST = REPO / ".claude-plugin"


def load(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


def test_plugin_and_marketplace_name_the_same_plugin():
    plugin = load(MANIFEST / "plugin.json")
    market = load(MANIFEST / "marketplace.json")
    assert plugin["name"] == install.PLUGIN == market["name"]
    [entry] = market["plugins"]
    assert entry["name"] == install.PLUGIN and entry["source"] == "./"
    assert entry["description"] == plugin["description"]
    # No version: a version pins users to it until it changes, so without one Claude Code
    # versions the plugin by commit sha and every commit on main reaches users. Releases
    # are tags cut by .github/workflows/release.yml, not a manifest field (setup.md).
    assert "version" not in plugin and "version" not in entry


def test_hooks_json_runs_each_mem_hook_through_the_shim():
    hooks = load(REPO / "hooks" / "hooks.json")["hooks"]
    assert set(hooks) == set(install.HOOKS)
    for event, (matcher, name) in install.HOOKS.items():
        [group] = hooks[event]
        assert group.get("matcher") == matcher, event
        [hook] = group["hooks"]
        assert hook["command"] == f'"${{CLAUDE_PLUGIN_ROOT}}/bin/mem" hook {name}'
        assert install.is_ours(hook, name)  # so `mem install` would know it for its own
        if event == "Stop":
            # waits stop.WAIT_S in the background, then wakes the model by exit 2
            assert hook["asyncRewake"] is True and hook["timeout"] == 120
            assert hook["rewakeSummary"] == "Memory check"
            continue
        # session start may have uv download a Python; the others fire constantly
        assert hook["timeout"] == (60 if event == "SessionStart" else 10)


def test_antigravity_manifest_names_the_same_plugin():
    claude = load(MANIFEST / "plugin.json")
    ag = load(REPO / ".antigravity-plugin" / "plugin.json")
    assert ag["name"] == install.PLUGIN
    assert {k: ag[k] for k in ("author", "homepage", "repository")} == {
        k: claude[k] for k in ("author", "homepage", "repository")
    }
    assert "version" not in ag  # same as Claude Code's: main is what users get
    assert (REPO / ag["logo"]).is_file()


def test_antigravity_hooks_json_runs_each_mem_hook_with_the_agent_flag():
    """`agy plugin validate` is not run here either; it is run by hand (antigravity.md)."""
    [(group, hooks)] = load(REPO / "hooks.json").items()
    assert group == install.PLUGIN and set(hooks) == set(install.ANTIGRAVITY_HOOKS)
    for event, (matcher, name, timeout) in install.ANTIGRAVITY_HOOKS.items():
        if matcher:  # tool events wrap their handlers in a matcher group
            [g] = hooks[event]
            assert g["matcher"] == matcher
            [hook] = g["hooks"]
        else:  # the others are flat: Antigravity reads a matcher wrapper as a bad handler
            [hook] = hooks[event]
            assert "hooks" not in hook
        # hooks run in the plugin directory, and ${...} is not substituted there
        assert hook == {
            "type": "command",
            "command": f"./bin/mem hook {name} --agent antigravity",
            "timeout": timeout,
        }


def test_no_directory_a_plugin_would_misread():
    # agents/ loads as subagents; mem's claude -p prompts live in prompts/
    assert not (REPO / "agents").exists() and (REPO / "prompts").is_dir()
    # Antigravity loads a plugin's rules/ into every session
    assert not (REPO / "rules").exists()
    assert os.access(REPO / "bin" / "mem", os.X_OK)


# Windows cannot exec a #!/bin/sh file; Claude Code runs bin/mem through Git Bash there.
SH = [shutil.which("sh") or "sh"] if os.name == "nt" else []
posix_only = pytest.mark.skipif(os.name == "nt", reason="fake interpreters are sh scripts")


def script(f: Path, text: str) -> Path:
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text, newline="\n")  # sh chokes on the CRLF Windows would write
    f.chmod(0o755)
    return f


@dataclass
class Box:
    """A machine with only what a test puts on it: a copy of the shim that looks in no real
    directory, and a PATH holding just the tools the shim itself calls."""

    tmp: Path

    def __post_init__(self):
        text = (REPO / "bin" / "mem").read_text(encoding="utf-8")
        assert text.count(" /opt/homebrew/bin") == 2 and text.count(" /usr/local/bin") == 2
        text = text.replace(" /opt/homebrew/bin", " /nonexistent")
        text = text.replace(" /usr/local/bin", " /nonexistent")
        self.shim = script(self.tmp / "plugin" / "bin" / "mem", text)
        self.bin = self.tmp / "path"
        self.bin.mkdir()
        self.home_bin = self.tmp / ".local" / "bin"
        self.saved = self.tmp / "c" / "claude-hybrid-memory" / "python-3.12"
        self.env = {
            "PATH": str(self.bin),
            "HOME": str(self.tmp),
            "XDG_CACHE_HOME": str(self.tmp / "c"),
        }
        if os.name != "nt":
            for tool in ("mkdir", "mv", "readlink"):
                (self.bin / tool).symlink_to(shutil.which(tool) or tool)

    def python(self, f: Path, probe: str = 'printf %s "$0"') -> Path:
        """A fake interpreter: `probe` answers the shim's version check, and running `mem`
        prints who ran it, with what, and the stdin that reached it."""
        return script(
            f,
            f'#!/bin/sh\nif [ "$2" = -c ]; then /bin/cat > /dev/null; {probe}; exit; fi\n'
            'shift 2\necho "$0 $*"\n/bin/cat\n',
        )

    def uv(self, find: str, install: str = "exit 1") -> Path:
        """A fake uv, logging each call."""
        return script(
            self.bin / "uv",
            f'#!/bin/sh\necho "$*" >> "{self.tmp}/uv.log"\n'
            f'case "$2" in find) {find} ;; install) {install} ;; esac\n',
        )

    def uv_calls(self) -> list[str]:
        log = self.tmp / "uv.log"
        return log.read_text().splitlines() if log.exists() else []

    def mem(self, *args: str, stdin: str = "") -> subprocess.CompletedProcess:
        return subprocess.run(
            [*SH, str(self.shim), *args], capture_output=True, text=True, env=self.env, input=stdin
        )


@pytest.fixture
def box(tmp_path: Path) -> Box:
    return Box(tmp_path)


TOO_OLD, BROKEN = "exit 1", "echo 'pyenv: command not found' >&2; exit 127"


@posix_only
def test_shim_without_a_python_fails_open_and_says_why(box: Box):
    box.python(box.bin / "python3", TOO_OLD)
    p = box.mem("hook", "session-start")
    ctx = json.loads(p.stdout)["hookSpecificOutput"]["additionalContext"]
    assert p.returncode == 0 and "needs Python 3.12 or newer" in ctx
    p = box.mem("hook", "post-tool")
    assert p.returncode == 0 and p.stdout == ""
    p = box.mem("audit")
    assert p.returncode == 127 and "needs Python 3.12 or newer" in p.stderr
    assert not box.saved.exists()


@posix_only
def test_shim_needs_no_uv_and_passes_the_payload_through(box: Box):
    # the search must not eat the hook's stdin, and skips what does not run
    box.python(box.bin / "python3.14", BROKEN)
    box.python(box.bin / "python3.13", TOO_OLD)
    good = box.python(box.bin / "python3")
    p = box.mem("hook", "post-tool", stdin='{"a": 1}')
    assert p.stdout == f'{good} hook post-tool\n{{"a": 1}}', p.stderr
    assert box.saved.read_text() == f"{good}\n"


@posix_only
def test_shim_prefers_the_python_uv_names(box: Box):
    box.python(box.bin / "python3.15")
    managed = box.python(box.tmp / "uv-python")
    box.uv(f'echo "{managed}"')
    assert box.mem("audit").stdout == f"{managed} audit\n"
    # --system: without it uv answers with the .venv of the repo the session is in
    assert box.uv_calls() == ["python find --system --no-project >=3.12"]


@posix_only
def test_shim_carries_on_when_uv_fails(box: Box):
    good = box.python(box.bin / "python3")
    box.uv("exit 2")
    assert box.mem("audit").stdout == f"{good} audit\n"
    assert len(box.uv_calls()) == 1  # a Python was there, so nothing was downloaded


@posix_only
def test_shim_finds_a_python_that_is_not_on_path(box: Box):
    good = box.python(box.home_bin / "python3.13")
    assert box.mem("audit").stdout == f"{good} audit\n"


@posix_only
def test_shim_downloads_through_uv_only_where_there_is_time(box: Box):
    managed = box.tmp / "managed"
    box.python(box.tmp / "staged")
    box.uv(
        f'[ -x "{managed}" ] && echo "{managed}"',
        f'/bin/cp "{box.tmp}/staged" "{managed}"',
    )
    for hook in ("post-tool", "stop", "session-end"):  # 10 s, or not worth it
        assert box.mem("hook", hook).stdout == ""
    assert not any("install" in c for c in box.uv_calls())
    assert box.mem("hook", "session-start").stdout == f"{managed} hook session-start\n"


@posix_only
def test_shim_saves_its_answer_and_searches_again_when_it_goes(box: Box):
    first = box.python(box.tmp / "first")
    box.uv(f'echo "{first}"')
    for _ in range(3):
        assert box.mem("audit").stdout == f"{first} audit\n"
    assert len(box.uv_calls()) == 1
    first.unlink()  # an upgrade removed it
    second = box.python(box.bin / "python3")
    assert box.mem("audit").stdout == f"{second} audit\n"
    assert box.saved.read_text() == f"{second}\n"


@posix_only
def test_shim_runs_when_it_cannot_save(box: Box):
    good = box.python(box.bin / "python3")
    (box.tmp / "c").write_text("a file where the cache directory goes")
    p = box.mem("audit")
    assert (p.stdout, p.stderr) == (f"{good} audit\n", "")


@posix_only
def test_shim_runs_through_a_symlink(box: Box):
    # how a terminal gets `mem` without uv; the root has to come from the real file
    py = box.python(box.bin / "python3")
    script(py, py.read_text().replace("shift 2", "shift"))  # so it prints the script too
    box.home_bin.mkdir(parents=True)
    (box.home_bin / "hop").symlink_to(box.shim)
    (box.home_bin / "mem").symlink_to("hop")  # relative, and two deep
    box.shim = box.home_bin / "mem"
    root = (box.tmp / "plugin").resolve()
    assert box.mem("audit").stdout == f"{py} {root}/src/mem.py audit\n"


@posix_only
def test_shim_saves_the_interpreter_behind_a_virtualenv(box: Box):
    # an activated project venv must not become what every hook runs on
    venv.create(box.tmp / "project", symlinks=True, with_pip=False)
    box.env["PATH"] = f"{box.tmp / 'project' / 'bin'}:{box.bin}"
    shutil.copytree(REPO / "src", box.tmp / "plugin" / "src")
    p = box.mem("--help")
    assert p.returncode == 0 and "Claude memory store" in p.stdout, p.stderr
    saved = Path(box.saved.read_text().strip())
    assert saved.is_file() and not saved.is_relative_to(box.tmp)


@pytest.mark.parametrize("extra", [{}, {"PYTHONSAFEPATH": "1"}])
def test_the_entry_script_runs_from_src_alone(tmp_path: Path, extra: dict):
    env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"} | extra
    rc, out, err = run([sys.executable, "-S", str(SRC / "mem.py"), "--help"], env, tmp_path)
    assert rc == 0 and "Claude memory store" in out, err
