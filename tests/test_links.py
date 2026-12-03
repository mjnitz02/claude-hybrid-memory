"""Directory links: a symlink on POSIX, a junction on Windows without symlink rights."""

from __future__ import annotations

import os
from pathlib import Path

from claude_hybrid_memory import links


def test_a_link_reads_through_and_unlinks_without_touching_its_target(tmp_path: Path):
    target = tmp_path / "territories" / "home" / "lab"
    target.mkdir(parents=True)
    (target / "MEMORY.md").write_text("x\n", encoding="utf-8")
    link = tmp_path / "silo" / "memory"
    link.parent.mkdir()
    links.link_dir(link, target)
    assert links.is_link(link) and not links.is_link(target)
    assert (link / "MEMORY.md").read_text(encoding="utf-8") == "x\n"
    assert Path(os.path.realpath(link)) == target.resolve()
    assert Path(links.target(link)) == target
    link.unlink()
    assert not os.path.lexists(link) and (target / "MEMORY.md").is_file()


def test_a_dangling_link_leaves_no_directory_behind(tmp_path: Path):
    # a silo pointing at a territory that was renamed away (`silo-dangling`)
    gone = tmp_path / "territories" / "home" / "gone"
    link = tmp_path / "memory"
    links.link_dir(link, gone)
    assert links.is_link(link) and not link.exists()
    assert not (tmp_path / "territories").exists()
