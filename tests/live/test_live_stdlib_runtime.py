"""docs/stdlib-runtime.md step 1, checked against the REAL store on this machine. Read-only.

    uv run pytest -m live tests/live/test_live_stdlib_runtime.py

The repo is public, so real memory content never goes into a committed fixture. This is
the only place the stdlib frontmatter reader and the TOML plan meet real data: both are
compared with pyyaml, the dev-only reference, in place.
"""

from __future__ import annotations

import tomllib
import warnings
from pathlib import Path

import pytest
import yaml
import yaml_oracle

from claude_hybrid_memory.env import PROJECTS as LEGACY
from claude_hybrid_memory.env import STORE
from claude_hybrid_memory.migrate import plan as P
from claude_hybrid_memory.migrate import queue
from claude_hybrid_memory.store import parse_frontmatter

pytestmark = pytest.mark.live

PLAN_YAML = STORE / "migrate" / "plan.yaml"

if not STORE.is_dir():
    pytest.skip("no store on this machine", allow_module_level=True)


def _blocks() -> list[tuple[Path, str]]:
    """Every file with frontmatter: the store, archive included, and the legacy silos
    (`mem audit --scan legacy` reads those through the same parser)."""
    files = [
        p
        for p in sorted(STORE.rglob("*.md"))
        if not {".cache", "events", ".git"} & set(p.relative_to(STORE).parts)
    ]
    files += sorted(LEGACY.glob("*/memory/*.md"))
    out = []
    for p in files:
        text = p.read_text(encoding="utf-8", errors="replace")
        if text.startswith("---") and text.find("\n---", 3) != -1:
            out.append((p, text))
    return out


def test_every_real_block_reads_as_the_pyyaml_reader_read_it():
    differ, missed, extra = [], [], []
    blocks = _blocks()
    assert blocks
    for p, text in blocks:
        old, new = yaml_oracle.parse_frontmatter(text), parse_frontmatter(text)
        block = text[3 : text.find("\n---", 3)].lstrip("\n")
        refused = any("not valid YAML" in x for x in new[2])
        try:
            yaml_oracle.load(block)
        except yaml.YAMLError:
            if not refused:
                missed.append(str(p))  # looser than YAML: the bug this check exists for
            elif new[0] != old[0]:
                differ.append(str(p))
            continue
        if refused:
            extra.append(f"{p}: {new[2][0]}")  # stricter than YAML: allowed, but listed
        elif new != old:
            differ.append(str(p))
    assert missed == [], "accepted blocks pyyaml rejects"
    assert differ == [], "read differently from the pyyaml reader"
    if extra:
        warnings.warn(
            f"{len(extra)} of {len(blocks)} real blocks refused by the strict reader that "
            "pyyaml accepted (stricter by design; quote the value to clear it):\n"
            + "\n".join(extra),
            stacklevel=1,
        )


def _without_none(x):
    if isinstance(x, dict):
        return {k: _without_none(v) for k, v in x.items() if v is not None}
    if isinstance(x, list):
        return [_without_none(v) for v in x if v is not None]
    return x


@pytest.fixture
def yaml_plan() -> dict:
    if not PLAN_YAML.is_file():
        pytest.skip("no plan.yaml on this store: nothing was converted from YAML")
    return yaml.safe_load(PLAN_YAML.read_text(encoding="utf-8"))


def test_the_real_plan_converts_with_its_approval_intact(yaml_plan: dict):
    back = tomllib.loads(P.HEADER + "\n" + P.emit(yaml_plan))
    assert back == _without_none(yaml_plan)
    assert P.decisions(back) == P.decisions(yaml_plan)
    assert P.is_approved(back) == P.is_approved(yaml_plan)
    if P.path(STORE).is_file():  # already converted: the TOML still says what the YAML says
        assert P.load(STORE) == back


def test_the_retro_queue_is_the_same_from_either_plan(yaml_plan: dict, monkeypatch):
    from claude_hybrid_memory import audit

    toml_plan = tomllib.loads(P.emit(yaml_plan))
    # The stages the plan drives, before declines filter them: on 2026-12-11 every summary
    # item was declined, so the finished queue alone would compare two lists with none.
    superseded = {queue._rel(STORE, p) for p in audit.superseded_paths(STORE)}
    for stage in (
        lambda plan: [(x.id, x.territory, x.rel, x.base) for x in queue.landed(STORE, plan)],
        lambda plan: queue._summary_items(STORE, plan, superseded),
    ):
        assert stage(yaml_plan) == stage(toml_plan)

    def items(plan: dict) -> list[dict]:
        monkeypatch.setattr(P, "load", lambda root: plan)
        return queue.build(STORE, LEGACY)["items"]

    before = items(yaml_plan)
    assert before == items(toml_plan)
    monkeypatch.undo()
    if P.path(STORE).is_file():
        assert before == queue.build(STORE, LEGACY)["items"]
