"""Reading the store and the legacy silos into `Memory` objects."""

from __future__ import annotations

import datetime as dt
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from claude_hybrid_memory.spec import SLUG_RE, STATUS_VOLATILITY, WIKILINK_RE

# The same variables the hooks read (hooks/post_tool.py, session_start.py, session_end.py). Until
# 2026-12-17 only the hooks did, so a scratch run that set them still aimed the CLI at the live
# store, `--write` included.
HOME_STORE = Path.home() / ".claude" / "memory"
STORE = Path(os.environ.get("CLAUDE_MEMORY_STORE", HOME_STORE))
LEGACY = Path(os.environ.get("CLAUDE_PROJECTS_DIR", Path.home() / ".claude" / "projects"))


def mismatched_projects(root: Path, legacy: Path) -> bool:
    """Whether linking would symlink a real silo at a scratch store: `root` is not the usual
    store, but `legacy` is the usual projects dir and nobody said so. It is the one way an eval
    under `--root` wrote outside it (2026-11-04). A store that really does live elsewhere sets
    both variables."""
    if legacy.resolve() != LEGACY.resolve():
        return False
    if root.resolve() != STORE.resolve():
        return True
    return STORE.resolve() != HOME_STORE.resolve() and "CLAUDE_PROJECTS_DIR" not in os.environ


@dataclass
class Memory:
    path: Path
    meta: dict
    body: str
    scope: str  # "store" | "legacy"
    container: str  # territory path, or legacy silo name
    raw: str = ""
    links: list = field(default_factory=list)
    nonlinks: list = field(default_factory=list)
    maybe: list = field(default_factory=list)
    fm_problems: list = field(default_factory=list)

    @property
    def stem(self) -> str:
        return self.path.stem

    @property
    def name(self) -> str:
        return str(self.meta.get("name") or "").strip()

    @property
    def slug(self) -> str:
        return self.name or self.stem

    @property
    def volatility(self) -> str | None:
        v = self.meta.get("volatility")
        if v:
            return str(v).strip()
        st = str(self.meta.get("status") or "").strip().upper()
        return STATUS_VOLATILITY.get(st)

    @property
    def last_verified(self) -> dt.date | None:
        return parse_date(self.meta.get("last_verified"))

    def age_days(self, today: dt.date) -> int | None:
        lv = self.last_verified
        if lv is None:
            return None
        return (today - lv).days


def parse_date(v) -> dt.date | None:
    if not v:
        return None
    s = str(v).strip().strip("\"'")
    try:
        return dt.date.fromisoformat(s[:10])
    except ValueError:
        return None


class FrontmatterError(ValueError):
    """A block the strict reader will not vouch for: real YAML might read it differently."""


# The subset of YAML the store writes (measured on 2,387 real blocks, 2026-12-11): string
# scalars (plain, '…', "…" with escapes); block mappings, nested (`metadata:`, `members:`);
# one-line flow mappings of strings (each `members:` entry, `{owner: self, mode: active}`, or
# `{}`); and lists of strings, inline `[a, "b"]` or block `- a`. Nothing is
# typed: a plain `true`, `123` or `null` stays a string, since every consumer wants one.
# Anything outside the subset, or where a real YAML parser might not read the same text, is
# refused rather than guessed at: Claude Code reads these files with a real YAML parser.
_KEY = re.compile(r"([A-Za-z0-9_][\w.-]*):(?:[ \t]+(.*))?")
# Keys YAML would type (bool, null, number): stricter than YAML 1.1, never looser.
_TYPED_KEY = re.compile(
    r"[-+0-9._:]+|y|Y|n|N|yes|Yes|YES|no|No|NO|true|True|TRUE|false|False|FALSE"
    r"|on|On|ON|off|Off|OFF|null|Null|NULL"
)
# Outside YAML's printable set, and the line breaks YAML has that str.split("\n") does not
# (\x85 is outside the set already).
_UNPRINTABLE = re.compile(
    r"[^\x09\x0a\x0d\x20-\x7e\xa0-\ud7ff\ue000-\ufffd\U00010000-\U0010ffff]"
    r"|[\u2028\u2029]|\r(?!\n)"
)
_ESCAPES = {
    "0": "\0",
    "a": "\a",
    "b": "\b",
    "t": "\t",
    "\t": "\t",
    "n": "\n",
    "v": "\v",
    "f": "\f",
    "r": "\r",
    "e": "\x1b",
    " ": " ",
    '"': '"',
    "/": "/",
    "\\": "\\",
    "N": "\x85",
    "_": "\xa0",
    "L": "\u2028",
    "P": "\u2029",
}
_HEX = {"x": 2, "u": 4, "U": 8}
_INDICATORS = ",[]{}#&*!|>'\"%@`"


def parse_yaml_subset(block: str) -> tuple[dict, list[str]]:
    """The frontmatter mapping, and a note per plain value kept whole past an unquoted ` #`.

    Raises FrontmatterError, naming the line, for anything outside the subset above.
    """
    if m := _UNPRINTABLE.search(block):
        raise FrontmatterError(f"character U+{ord(m.group()):04X} is not allowed")
    lines = []
    for n, raw in enumerate(block.split("\n"), 1):
        ln = raw.removesuffix("\r")
        text = ln.lstrip(" ")
        if not text.strip() or text.startswith("#"):
            continue
        if text[0] == "\t":
            raise FrontmatterError(f"line {n}: tab indentation")
        lines.append((n, len(ln) - len(text), text.rstrip(" \t")))
    notes: list[str] = []
    meta, i = _mapping(lines, 0, 0, notes)
    if i < len(lines):  # only a dedent below 0 could stop early, which cannot happen
        raise FrontmatterError(f"line {lines[i][0]}: unexpected indentation")
    return meta, notes


def _mapping(lines: list, i: int, indent: int, notes: list) -> tuple[dict, int]:
    out: dict = {}
    while i < len(lines):
        n, ind, text = lines[i]
        if ind < indent:
            break
        if ind > indent:
            raise FrontmatterError(f"line {n}: unexpected indentation")
        m = _KEY.fullmatch(text)
        if not m:
            raise FrontmatterError(f"line {n}: a line with no key")
        key, rest = m.group(1), m.group(2) or ""
        if _TYPED_KEY.fullmatch(key):
            raise FrontmatterError(f"line {n}: key {key!r} reads as a typed value")
        if key in out:
            raise FrontmatterError(f"line {n}: duplicate key {key!r}")
        i += 1
        nxt = lines[i] if i < len(lines) else None
        if rest and not rest.startswith("#"):
            out[key] = _value(rest, key, n, notes)
        elif nxt and nxt[1] >= indent and (nxt[2] == "-" or nxt[2].startswith("- ")):
            out[key], i = _sequence(lines, i, nxt[1], key, notes)
        elif nxt and nxt[1] > indent:
            out[key], i = _mapping(lines, i, nxt[1], notes)
        elif rest:
            raise FrontmatterError(f"line {n}: `{key}:` value starts with '#', a comment")
        else:
            out[key] = None
    return out, i


def _sequence(lines: list, i: int, indent: int, key: str, notes: list) -> tuple[list, int]:
    out = []
    while i < len(lines) and lines[i][1] == indent and lines[i][2][:2] in ("-", "- "):
        n, _, text = lines[i]
        item = text[2:].strip()
        if not item or item.startswith("#"):
            raise FrontmatterError(f"line {n}: an empty list item")
        out.append(_value(item, key, n, notes, inline=False))
        i += 1
    return out, i


def _value(rest: str, key: str, n: int, notes: list, inline: bool = True):
    if rest[0] in "\"'":
        s, j = _quoted(rest, 0, n)
        _tail(rest[j:], n)
        return s
    if inline and rest[0] in "[{":
        return _flow(rest, n)
    return _plain(rest, key, n, notes)


def _plain(v: str, key: str, n: int, notes: list) -> str:
    first = v[0]
    if first in _INDICATORS or (first in "-?:" and (len(v) == 1 or v[1] in " \t")):
        raise FrontmatterError(f"line {n}: `{key}:` starts with the indicator {first!r}")
    if re.search(r":[ \t]", v) or v.endswith(":"):
        raise FrontmatterError(f"line {n}: `{key}:` has an unquoted ': '")
    if re.search(r"[ \t]#", v):
        notes.append(
            f"`{key}:` has an unquoted ' #' that YAML reads as a comment; "
            "kept the full text -- quote the value"
        )
    return v


def _quoted(s: str, i: int, n: int) -> tuple[str, int]:
    """The quoted scalar starting at s[i], and the index just past its closing quote."""
    q, out, j = s[i], [], i + 1
    while j < len(s):
        c = s[j]
        if c == q:
            if q == "'" and s[j + 1 : j + 2] == "'":
                out.append("'")
                j += 2
                continue
            return "".join(out), j + 1
        if c == "\\" and q == '"':
            e = s[j + 1 : j + 2]
            if e in _ESCAPES:
                out.append(_ESCAPES[e])
                j += 2
                continue
            if e in _HEX:
                h = s[j + 2 : j + 2 + _HEX[e]]
                if len(h) == _HEX[e] and re.fullmatch(r"[0-9A-Fa-f]+", h):
                    out.append(chr(int(h, 16)))
                    j += 2 + _HEX[e]
                    continue
            raise FrontmatterError(f"line {n}: an unknown escape \\{e}")
        out.append(c)
        j += 1
    raise FrontmatterError(f"line {n}: an unterminated quote")


def _tail(t: str, n: int) -> None:
    if t.strip() and not re.match(r"[ \t]+#", t):
        raise FrontmatterError(f"line {n}: text after a closing quote or bracket")


def _flow(s: str, n: int) -> list[str] | dict[str, str]:
    """A one-line flow list `[a, "b"]` or flow mapping `{k: v, k2: "w"}` of strings, which
    routers use for `groups:` and each `members:` entry. Nothing nests inside it, no item
    may be empty (a trailing comma included), and a plain item may hold none of `,[]{}#:`
    or a quote: YAML's flow rules around those differ enough between parsers to refuse."""
    close = "]" if s[0] == "[" else "}"
    out: list | dict = [] if close == "]" else {}
    j = 1

    def ws() -> None:
        nonlocal j
        while s[j : j + 1] in (" ", "\t"):
            j += 1

    def scalar() -> str:
        nonlocal j
        if s[j : j + 1] in ('"', "'"):
            v, j = _quoted(s, j, n)
            return v
        m = re.match(r"[^,\[\]{}#:'\"]*", s[j:])
        v = m.group().strip(" \t") if m else ""
        if not v or v[0] in _INDICATORS or (v[0] in "-?" and v[1:2] in ("", " ", "\t")):
            raise FrontmatterError(f"line {n}: a flow item YAML may read differently")
        j += m.end() if m else 0
        return v

    ws()
    if s[j : j + 1] == close:
        j += 1
    while j <= len(s) and s[j - 1 : j] != close:
        if isinstance(out, dict):
            m = _KEY.match(s, j)
            key = m.group(1) if m and s[m.end(1) + 1 : m.end(1) + 2] in (" ", "\t") else ""
            if not key or _TYPED_KEY.fullmatch(key) or key in out:
                raise FrontmatterError(f"line {n}: a flow mapping key YAML may read differently")
            j = m.end(1) + 1 if m else j
            ws()
            out[key] = scalar()
        else:
            out.append(scalar())
        ws()
        c = s[j : j + 1]
        j += 1
        if c == ",":
            ws()
            if s[j : j + 1] in (close, ""):
                raise FrontmatterError(f"line {n}: an empty flow item")
        elif c != close:
            raise FrontmatterError(f"line {n}: an unterminated or malformed flow collection")
    _tail(s[j:], n)
    return out


def parse_frontmatter(text: str) -> tuple[dict, str, list[str]]:
    """YAML frontmatter, read so that no text is ever lost silently.

    Returns (meta, body, problems). The strict reader (parse_yaml_subset) refuses whatever
    real YAML might read differently; such a block falls back to the forgiving parser, so a
    keyless line or an unquoted `: ` loses nothing, and the file is named in `problems` so
    the audit says to quote it. A plain value with an unquoted ` #`, which YAML cuts short
    as a comment (`(PR #12)`), is kept whole and named the same way. Both shapes were real
    on 2026-10-21, when 9 of 409 blocks hit them.
    """
    if not text.startswith("---"):
        return {}, text, []
    end = text.find("\n---", 3)
    if end == -1:
        return {}, text, []
    block = text[3:end].lstrip("\n")
    body = text[end + 4 :].lstrip("\n")
    try:
        meta, problems = parse_yaml_subset(block)
    except FrontmatterError as e:
        meta = _parse_loose(block)
        problems = [f"not valid YAML ({e}); read leniently -- quote the offending value"]
    # hoist legacy nested metadata
    nested = meta.get("metadata")
    if isinstance(nested, dict):
        for k, v in nested.items():
            meta.setdefault(k, v)
    return meta, body, problems


def _parse_loose(block: str) -> dict:
    """The original forgiving parser: flat `key: value` plus one nested level.

    A line with no key is skipped, not an error. Kept as the fallback for blocks the strict
    reader refuses.
    """
    meta: dict = {}
    parent = None
    for line in block.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        indented = line[0] in " \t"
        m = re.match(r"^\s*([A-Za-z_][\w.-]*)\s*:\s*(.*)$", line)
        if not m:
            continue
        key, val = m.group(1), m.group(2).strip()
        val = val.strip("\"'") if val else ""
        if indented and parent:
            meta.setdefault(parent, {})
            if isinstance(meta[parent], dict):
                meta[parent][key] = val
            continue
        if val == "":
            parent = key
            meta.setdefault(key, {})
        else:
            parent = None
            meta[key] = val
    return meta


def est_tokens(text: str) -> int:
    return max(1, len(text) // 4)


def load_file(p: Path, scope: str, container: str) -> Memory:
    raw = p.read_text(encoding="utf-8", errors="replace")
    meta, body, fm_problems = parse_frontmatter(raw)
    links, nonlinks, maybe = [], [], []
    for cap in WIKILINK_RE.findall(raw):
        t = cap.strip()
        if not t:
            continue
        # Test the RAW capture, not the stripped one. `[[ var ]]` with surrounding spaces
        # is a Jinja delimiter, never a wikilink, and stripping first made it look like the
        # valid slug "var". A real link has no internal or surrounding whitespace.
        if cap != t:
            nonlinks.append(t)
            continue
        # A wikilink target is a slug. Anything else inside double brackets is template
        # syntax, a TOML key path, or prose: Copier's `_envops` trick uses [[ var ]] as a
        # Jinja delimiter, and 10 of 11 apparent dangling links were exactly that. Treating
        # them as errors would make the category 90% noise, which trains it to be ignored.
        # Every real slug in this system is multi-word kebab. A single bare word inside
        # double brackets is prose or a placeholder ([[override]], [[floor]], [[package]]),
        # so it only counts as a link if it actually resolves; that is decided by the
        # caller, which is why single words go to a third bucket.
        if not SLUG_RE.match(t):
            nonlinks.append(t)
        elif "-" in t:
            links.append(t)
        else:
            maybe.append(t)
    return Memory(
        p,
        meta,
        body,
        scope,
        container,
        raw=raw,
        links=links,
        nonlinks=nonlinks,
        maybe=maybe,
        fm_problems=fm_problems,
    )


def scan_store(root: Path) -> tuple[list[Memory], dict]:
    mems, routers = [], {}
    tdir = root / "territories"
    if tdir.is_dir():
        for mem_md in sorted(tdir.rglob("MEMORY.md")):
            terr = str(mem_md.parent.relative_to(tdir))
            routers[terr] = load_file(mem_md, "store", terr)
            for f in sorted(mem_md.parent.glob("*.md")):
                if f.name in ("MEMORY.md", "EXPORTS.md"):
                    continue
                mems.append(load_file(f, "store", terr))
    sdir = root / "standing"
    if sdir.is_dir():
        for f in sorted(sdir.glob("*.md")):
            mems.append(load_file(f, "store", "standing"))
    return mems, routers


def scan_legacy(root: Path) -> tuple[list[Memory], dict]:
    mems, routers = [], {}
    if not root.is_dir():
        return mems, routers
    for silo in sorted(root.iterdir()):
        md = silo / "memory"
        if not md.is_dir():
            continue
        # A symlinked memory dir means this silo is already migrated: its files belong to
        # a territory and were counted by scan_store. Following it here would scan the
        # same file twice and report every slug as ambiguous with itself.
        if md.is_symlink():
            continue
        name = silo.name
        for f in sorted(md.glob("*.md")):
            if f.name == "MEMORY.md":
                routers[name] = load_file(f, "legacy", name)
            else:
                mems.append(load_file(f, "legacy", name))
    return mems, routers
