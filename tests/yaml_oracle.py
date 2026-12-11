"""The YAML-era frontmatter reader (src/claude_hybrid_memory/store.py at 23bc8dd), kept as
the reference the stdlib reader is checked against. pyyaml is a dev dependency only: this
module lives under tests/ so the runtime never imports it (docs/stdlib-runtime.md).
"""

from __future__ import annotations

import yaml

from claude_hybrid_memory.store import _parse_loose


class Loader(getattr(yaml, "CSafeLoader", yaml.SafeLoader)):
    """SafeLoader that leaves dates as text, as the runtime's did."""


Loader.yaml_implicit_resolvers = {
    ch: [(tag, rx) for tag, rx in rs if tag != "tag:yaml.org,2002:timestamp"]
    for ch, rs in yaml.SafeLoader.yaml_implicit_resolvers.items()
}


def load(block: str):
    """What real YAML reads; raises yaml.YAMLError."""
    return yaml.load(block, Loader)


def parse_frontmatter(text: str) -> tuple[dict, str, list[str]]:
    """YAML frontmatter, read so that no text is ever lost silently.

    Returns (meta, body, problems). Measured on a real store's 409 blocks
    (2026-10-21), strict YAML alone would have:
      - rejected 5 blocks outright: a line with no key (`tag-test-fodder-corpus.md`) or an
        unquoted `: ` inside a value. Those fall back to the forgiving parser;
      - truncated 4 descriptions at an unquoted ` #` (`(PR #12)`), which YAML reads as a
        comment. The value is kept as written.
    Either way the file is named in `problems`, so the audit says to quote it.
    """
    if not text.startswith("---"):
        return {}, text, []
    end = text.find("\n---", 3)
    if end == -1:
        return {}, text, []
    block = text[3:end].lstrip("\n")
    body = text[end + 4 :].lstrip("\n")
    loose = _parse_loose(block)
    try:
        meta = yaml.load(block, Loader)
    except yaml.YAMLError as e:
        meta = None
        why = str(e).splitlines()[0]
        problems = [f"not valid YAML ({why}); read leniently -- quote the offending value"]
    else:
        problems = []
        if meta is None:
            meta = {}
        elif not isinstance(meta, dict):
            meta = None
            problems = ["frontmatter is not a YAML mapping; read leniently"]
    if meta is None:
        meta = loose
    else:
        for k, v in meta.items():
            lv = loose.get(k)
            if (
                isinstance(v, str)
                and isinstance(lv, str)
                and lv != v
                and lv.startswith(v)
                and lv[len(v) :].lstrip().startswith("#")
            ):
                meta[k] = lv
                problems.append(
                    f"`{k}:` has an unquoted ' #' that YAML reads as a comment; "
                    "kept the full text -- quote the value"
                )
    # hoist legacy nested metadata
    nested = meta.get("metadata")
    if isinstance(nested, dict):
        for k, v in nested.items():
            meta.setdefault(k, v)
    return meta, body, problems
