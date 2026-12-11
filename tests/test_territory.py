"""`mem new-territory`: a new territory without the hand-built `mkdir` + template copy."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from conftest import Fixture, hook_cmd, mem_cmd, run

from claude_hybrid_memory import render
from claude_hybrid_memory.silos import silo_name
from claude_hybrid_memory.store import parse_frontmatter


def nt(fx: Fixture, *args: str, cwd: Path | None = None) -> tuple[int, str, str]:
    return run(mem_cmd("new-territory", *args), fx.env(cwd), cwd=cwd or fx.elsewhere)


def test_creates_a_rendered_routed_territory(fx: Fixture):
    rc, out, err = nt(fx, "home/attic", "-d", "The attic NAS.", "-p", "the attic box")
    assert rc == 0, err
    assert "created territories/home/attic/MEMORY.md" in out
    text = (fx.store / "territories/home/attic/MEMORY.md").read_text()
    meta, _, problems = parse_frontmatter(text)
    assert not problems
    assert meta["territory"] == "home/attic" and meta["consumes"] == "none"
    assert render.markers(text)  # rendered from birth, so -g works on the first write
    assert "The attic NAS.\n" in text and "NAS.." not in text
    router = (fx.store / "ROUTER.md").read_text()
    home, console = router.index("## home"), router.index("## console")
    line = router.index("- home/attic (0) : The attic NAS.\n  PULL WHEN: the attic box")
    assert home < line < console  # under its own area, not appended at the end
    # ALWAYS.md carries the router, so it is refreshed in the same step
    assert "home/attic" in (fx.store / "ALWAYS.md").read_text()
    rc, out, _ = run(mem_cmd("audit", "--scan", "store", "--json"), fx.env())
    codes = {(f["code"], f["path"]) for f in json.loads(out)}
    assert not any("home/attic" in p for c, p in codes if c.startswith("router-"))


def test_then_mem_new_writes_into_it_by_group(fx: Fixture):
    assert nt(fx, "home/attic", "-d", "The attic NAS", "-p", "x")[0] == 0
    p = subprocess.run(
        mem_cmd(
            "new",
            "attic-disks",
            "-t",
            "home/attic",
            "-d",
            "Two disks.",
            "-v",
            "slow",
            "-g",
            "Hardware",
        ),
        input="Body.\n",
        capture_output=True,
        text=True,
        env=fx.env(),
        timeout=60,
    )
    assert p.returncode == 0, p.stderr
    assert "indexed it in home/attic/MEMORY.md" in p.stdout


def test_link_points_this_directory_at_it(fx: Fixture):
    rc, out, err = nt(fx, "home/attic-tool", "-d", "A tool", "-p", "x", "--link")
    assert rc == 0, err + out
    silo = fx.projects / silo_name(str(fx.elsewhere)) / "memory"
    assert silo.is_symlink()
    assert os.path.realpath(silo) == os.path.realpath(fx.store / "territories/home/attic-tool")
    meta, _, _ = parse_frontmatter((fx.store / "territories/home/attic-tool/MEMORY.md").read_text())
    assert "elsewhere" in meta["members"]
    # and a session there now loads it
    rc, out, _ = run(hook_cmd(), fx.env(fx.elsewhere), cwd=fx.elsewhere)
    assert "Territory for this directory: **home/attic-tool**" in out


def test_an_unknown_area_is_refused_with_the_list(fx: Fixture):
    rc, _, err = nt(fx, "solo/attic-tool", "-d", "A tool")
    assert rc == 2
    assert "no area 'solo'" in err and "  console\n  home" in err and "--new-area" in err
    assert "standalone repo" not in err  # this store has no solo area to recommend
    assert not (fx.store / "territories/solo").exists()
    assert "solo/attic-tool" not in (fx.store / "ROUTER.md").read_text()


def test_new_area_starts_a_router_section(fx: Fixture):
    rc, out, err = nt(fx, "solo/attic-tool", "-d", "A tool", "--new-area")
    assert rc == 0, err
    assert "## solo\n- solo/attic-tool (0) : A tool." in (fx.store / "ROUTER.md").read_text()
    assert "no PULL WHEN" in out  # it says what is missing rather than staying quiet


def test_refuses_an_existing_territory_or_a_bad_name(fx: Fixture):
    rc, _, err = nt(fx, "console/kit", "-d", "x")
    assert rc == 2 and "already exists" in err and "mem new -t console/kit" in err
    for bad in ("attic", "home/Attic", "home/attic/deep", "home/attic_tool"):
        rc, _, err = nt(fx, bad, "-d", "x")
        assert rc == 2 and "AREA/NAME" in err, bad


def test_the_dead_ends_name_the_command(fx: Fixture):
    """Where a session used to be told only "create the territory first"."""
    p = subprocess.run(
        mem_cmd("new", "x-note", "-t", "home/attic", "-d", "x", "-v", "live"),
        input="b\n",
        capture_output=True,
        text=True,
        env=fx.env(),
        timeout=60,
    )
    assert p.returncode == 2 and "mem new-territory home/attic" in p.stderr
    rc, out, _ = run(mem_cmd("link", "-t", "home/attic", "--dir", str(fx.elsewhere)), fx.env())
    assert "mem new-territory home/attic" in out
    rc, out, _ = run(hook_cmd(), fx.env(fx.elsewhere), cwd=fx.elsewhere)
    assert "maps to NO territory" in out and "mem new-territory" in out


def test_a_fresh_clone_goes_from_no_territory_to_mem_new_without_t(fx: Fixture):
    def write(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            mem_cmd("new", *args),
            input="Body.\n",
            capture_output=True,
            text=True,
            env=fx.env(fx.elsewhere),
            cwd=fx.elsewhere,
            timeout=60,
        )

    p = write("first-note", "-d", "First.", "-v", "slow")
    assert p.returncode == 2 and "mem new-territory" in p.stderr and "-t <territory>" in p.stderr
    assert nt(fx, "home/elsewhere", "-d", "Elsewhere", "-p", "x", "--link")[0] == 0
    p = write("first-note", "-d", "First.", "-v", "slow")
    assert p.returncode == 0, p.stderr
    assert "wrote territories/home/elsewhere/first-note.md" in p.stdout
