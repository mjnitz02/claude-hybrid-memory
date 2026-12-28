# /// script
# requires-python = ">=3.12"
# dependencies = ["pyyaml>=6.0.3"]
# ///
"""Convert a store's migration plan from YAML to TOML, once (docs/stdlib-runtime.md).

    uv run scripts/plan-yaml-to-toml.py [STORE]     # STORE defaults to `mem env store`

`mem` reads `migrate/plan.toml` and no longer has a YAML reader, so a store migrated before
2026-12-11 converts its `plan.yaml` (and `plan.prev.yaml`, if there is one) with this. It
writes nothing unless, for every file, the TOML reads back equal to the YAML with its nulls
dropped and `decisions()` hashes the same, so an approved plan stays approved. It leaves the
`.yaml` files where they are, to delete by hand, and never overwrites a `.toml` that says
something different.

pyyaml comes from the metadata above, never from the package: this script is the only
place the runtime's YAML reader still lives.
"""

from __future__ import annotations

import sys
import tomllib
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from claude_hybrid_memory.env import STORE  # noqa: E402
from claude_hybrid_memory.migrate import plan as P  # noqa: E402


def without_none(x):
    if isinstance(x, dict):
        return {k: without_none(v) for k, v in x.items() if v is not None}
    if isinstance(x, list):
        return [without_none(v) for v in x if v is not None]
    return x


def convert(src: Path) -> tuple[str, dict]:
    """The TOML text for one YAML plan, after checking it, and the plan as read."""
    plan = yaml.safe_load(src.read_text(encoding="utf-8"))
    if not isinstance(plan, dict):
        raise ValueError(f"{src}: not a plan (a YAML mapping)")
    text = P.HEADER + "\n" + P.emit(plan)
    back = tomllib.loads(text)
    if back != without_none(plan):
        raise ValueError(f"{src}: the TOML does not read back equal to the YAML")
    if P.decisions(back) != P.decisions(plan):
        raise ValueError(f"{src}: decisions() hashes differently after conversion")
    if P.is_approved(back) != P.is_approved(plan):
        raise ValueError(f"{src}: conversion would change whether the plan is approved")
    return text, plan


def main(argv: list[str]) -> int:
    store = Path(argv[0]).expanduser() if argv else STORE
    mig = store / "migrate"
    todo = [mig / f"{n}.yaml" for n in ("plan", "plan.prev") if (mig / f"{n}.yaml").is_file()]
    if not todo:
        print(f"nothing to convert: no plan.yaml or plan.prev.yaml in {mig}")
        return 0
    writes: list[tuple[Path, str]] = []
    for src in todo:
        try:
            text, plan = convert(src)
        except (ValueError, TypeError, yaml.YAMLError) as e:
            print(f"refused, nothing written: {e}", file=sys.stderr)
            return 1
        dst = src.with_suffix(".toml")
        state = "approved" if P.is_approved(plan) else "not approved"
        n = len(plan.get("silos") or [])
        if dst.is_file():
            if tomllib.loads(dst.read_text(encoding="utf-8")) == tomllib.loads(text):
                print(f"already converted: {dst.name} matches {src.name}")
                continue
            print(f"refused, nothing written: {dst} exists and differs from {src.name}")
            return 1
        writes.append((dst, text))
        print(f"{src.name} -> {dst.name}: {n} silos, {state}, decisions() unchanged")
    for dst, text in writes:
        dst.write_text(text, encoding="utf-8")
    if writes:
        print(f"\nwrote {', '.join(d.name for d, _ in writes)} in {mig}")
    print("The .yaml files are left in place; delete them by hand once you are satisfied.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
