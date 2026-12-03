from __future__ import annotations

import re
from pathlib import Path

from conftest import Fixture

from claude_hybrid_memory import links
from claude_hybrid_memory.harness import silo_name
from claude_hybrid_memory.hooks import session_start


def standing(tmp_path: Path, name: str, desc: str, body: str) -> Path:
    p = tmp_path / f"{name}.md"
    p.write_text(f"---\nname: {name}\nkind: standing\ndescription: {desc}\n---\n\n{body}\n")
    return p


def test_directive_text_drops_frontmatter(tmp_path: Path):
    p = standing(tmp_path, "a-b", "The conclusion.", "Why and how.")
    assert session_start.directive_text(p) == "## The conclusion.\n\nWhy and how."
    assert session_start.directive_desc(p) == "## The conclusion."


def test_fit_untouched_when_it_fits(tmp_path: Path):
    s = [standing(tmp_path, "a-b", "A.", "body")]
    text, notes = session_start.fit(["MACHINE", "GATES"], s, "## r\nmap", "")
    assert notes == [] and "body" in text


def test_fit_degrades_biggest_directive_first(tmp_path: Path, monkeypatch):
    small = standing(tmp_path, "small-one", "Small.", "s" * 50)
    big = standing(tmp_path, "big-one", "Big.", "b" * 2000)
    monkeypatch.setattr(session_start, "MAX_CHARS", 1500)
    text, notes = session_start.fit(["MACHINE"], [small, big], "## r\nmap", "")
    assert "s" * 50 in text and "b" * 2000 not in text and "## Big." in text
    assert "`big-one`" in notes[0] and "small-one" not in notes[0]


def test_fit_never_cuts_protected_and_drops_router_tail(tmp_path: Path, monkeypatch):
    s = [standing(tmp_path, "a-b", "A.", "a" * 500)]
    router = "## first\n" + "f" * 400 + "\n## second\n" + "g" * 400 + "\n## third\n" + "h" * 400
    protected = ["MACHINE " + "m" * 300, "GATES " + "x" * 300]
    monkeypatch.setattr(session_start, "MAX_CHARS", 1200)
    text, notes = session_start.fit(protected, s, router, "")
    assert all(p in text for p in protected)
    assert "## first" in text and "## third" not in text
    assert "third" in notes[-1]


def test_territory_for_symlinked_silo(fx: Fixture, monkeypatch):
    monkeypatch.setattr(session_start, "PROJECTS", fx.projects)
    terr, all_t = session_start.territory_for(fx.repo / "src", fx.store)
    assert terr == "console/kit"
    assert all_t == ["console/kit", "home/lab"]
    assert session_start.territory_for(fx.elsewhere, fx.store)[0] is None


def test_retro_overdue():
    assert (session_start.retro_overdue("last_retrospective: 2000-01-01\n") or 0) > 30
    assert session_start.retro_overdue("no date here") is None


def test_territory_for_matches_harness_encoding(fx: Fixture, monkeypatch, tmp_path: Path):
    repo = (tmp_path / "iCloud~md~my vault@x_y").resolve()
    (repo / ".git").mkdir(parents=True)
    # `/a/b` -> `-a-b`; on Windows `C:\a\b` -> `C--a-b`
    silo = fx.projects / re.sub(r"[^A-Za-z0-9]", "-", str(repo))
    silo.mkdir()
    links.link_dir(silo / "memory", fx.store / "territories" / "home" / "lab")
    monkeypatch.setattr(session_start, "PROJECTS", fx.projects)
    assert session_start.territory_for(repo, fx.store)[0] == "home/lab"


def imports(fx: Fixture, tmp_path: Path) -> Path:
    md = tmp_path / "CLAUDE.md"
    md.write_text(f"# Git\n\nrules\n\n{session_start.import_line(fx.store)}\n")
    return md


def test_output_is_status_only_and_the_layer_goes_to_always_md(
    fx: Fixture, tmp_path: Path, monkeypatch
):
    # 2026-10-23: a 24.7 KB injection reached the model as a 2 KB preview. The hook's output
    # now carries none of the layer, and the layer is whole in the file CLAUDE.md imports.
    monkeypatch.setattr(session_start, "PROJECTS", fx.projects)
    md = imports(fx, tmp_path)
    session_start.write_always(fx.store)
    out = session_start.output(fx.store, fx.repo, md)
    assert out.startswith("# MEMORY STATUS") and "console/kit" in out
    assert "READ-ONLY" not in out and len(out) < session_start.HOOK_OUTPUT_LIMIT
    always = (fx.store / "ALWAYS.md").read_text()
    assert always.startswith(session_start.ALWAYS_HEAD)
    assert all(
        s in always
        for s in (
            "# MACHINE",
            "# GATES",
            "READ-ONLY",
            "STANDING DIRECTIVES",
            "Every Python invocation",
            "# MEMORY ROUTER",
        )
    )
    assert "MEMORY STATUS" not in always


def test_a_missing_import_is_said_first(fx: Fixture, tmp_path: Path):
    md = tmp_path / "CLAUDE.md"
    md.write_text("# Git\n\nmention of @~/.claude/memory/ALWAYS.md inline is not an import\n")
    out = session_start.output(fx.store, fx.elsewhere, md)
    first = out.split("\n- ", 2)[1]
    assert "NOT in context" in first and str(fx.store / "ALWAYS.md") in first


def test_a_stale_always_md_is_rewritten_and_announced(fx: Fixture, tmp_path: Path):
    md = imports(fx, tmp_path)
    session_start.write_always(fx.store)
    assert "re-rendered" not in session_start.output(fx.store, fx.elsewhere, md)
    gates = fx.store / "GATES.md"
    gates.write_text(gates.read_text() + "- **A new gate.**\n")
    assert "re-rendered" in session_start.output(fx.store, fx.elsewhere, md)
    assert "A new gate." in (fx.store / "ALWAYS.md").read_text()


def test_a_silo_pointing_at_a_gone_territory_is_said(fx: Fixture, tmp_path: Path, monkeypatch):
    link = fx.projects / silo_name(str(fx.repo)) / "memory"
    link.unlink()
    links.link_dir(link, fx.store / "territories" / "console" / "renamed-away")
    monkeypatch.setattr(session_start, "PROJECTS", fx.projects)
    out = session_start.output(fx.store, fx.repo, imports(fx, tmp_path))
    assert "points at console/renamed-away, which no longer exists" in out
    assert "Territory for this directory" not in out


def test_the_rules_file_alone_delivers_the_layer(fx: Fixture, tmp_path: Path):
    # 2026-11-03: `mem install` writes the import into a rules file it owns, so no one's
    # CLAUDE.md has to be edited. A CLAUDE.md with no import is then fine.
    md = tmp_path / "CLAUDE.md"
    md.write_text("# Git\n\nOnly touch git when asked.\n")
    rules = session_start.rules_path(md)
    rules.parent.mkdir()
    rules.write_text(session_start.rules_text(fx.store))
    assert session_start.importers(fx.store, md) == [rules]
    assert "NOT in context" not in session_start.output(fx.store, fx.elsewhere, md)
    md.write_text(f"{session_start.import_line(fx.store)}\n")
    assert session_start.importers(fx.store, md) == [rules, md]


def test_always_md_says_store_history_is_not_git_use(fx: Fixture):
    # replaced the CLAUDE.md git exception (direction §16.1, amended 2026-11-03)
    session_start.write_always(fx.store)
    always = (fx.store / "ALWAYS.md").read_text()
    assert session_start.STORE_GIT in always.split("# MACHINE", 1)[0]


def test_setup_gaps_point_at_memory_setup(fx: Fixture, tmp_path: Path):
    md = imports(fx, tmp_path)
    out = session_start.output(tmp_path / "no-store", fx.elsewhere, md)
    assert "not set up" in out and "`memory-setup` skill" in out
    assert len(out) < session_start.HOOK_OUTPUT_LIMIT
    gd = session_start.store_git_dir(fx.store)
    gd.mkdir()
    assert "no history" not in session_start.output(fx.store, fx.elsewhere, md)
    gd.rmdir()
    out = session_start.output(fx.store, fx.elsewhere, md)
    assert "no history" in out and "`memory-setup` skill" in out


def test_a_git_dir_inside_the_store_asks_for_mem_install(fx: Fixture, tmp_path: Path):
    """Issue #29: a store that is a git root hands worktree agents worktrees of itself."""
    md = imports(fx, tmp_path)
    (fx.store / ".git").mkdir()
    out = session_start.output(fx.store, fx.elsewhere, md)
    assert "still inside it" in out and "`mem install`" in out and "no history" not in out


def test_a_parent_of_member_checkouts_offers_no_link(fx: Fixture, tmp_path: Path, monkeypatch):
    """~/workspaces holds every checkout, so its name is in every territory's paths and a text
    guess picks whichever mentions it most (retro 2026-11-12). Say what it is instead."""
    monkeypatch.setattr(session_start, "PROJECTS", fx.projects)
    parent = fx.repo.parent
    assert session_start.member_checkouts(parent, fx.store / "territories") == [fx.repo.name]
    out = session_start.output(fx.store, parent, imports(fx, tmp_path))
    assert "parent of 1 member checkouts" in out
    assert "NO territory" not in out and "mem link" not in out
    # an unrelated directory with no linked children still gets the normal hint
    out = session_start.output(fx.store, fx.elsewhere, imports(fx, tmp_path))
    assert "NO territory" in out


def test_the_hook_names_the_same_repository_as_storegit(fx: Fixture):
    from claude_hybrid_memory import storegit

    assert session_start.store_git_dir(fx.store) == storegit.git_dir(fx.store)
