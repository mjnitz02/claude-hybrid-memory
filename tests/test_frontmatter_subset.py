"""The stdlib frontmatter reader against pyyaml, on synthetic blocks (docs/stdlib-runtime.md).

What it accepts must read exactly as YAML reads it; what YAML might read differently it
refuses, and the file falls back to the forgiving parser with a `frontmatter-not-yaml`
problem. The same check on real data lives in tests/live, never in a fixture: the repo is
public.
"""

from __future__ import annotations

import pytest
import yaml
import yaml_oracle

from claude_hybrid_memory.audit.split import no_split
from claude_hybrid_memory.store import FrontmatterError, parse_frontmatter, parse_yaml_subset

ACCEPTED = [
    "name: a-b\ndescription: plain text, with commas and a - dash\n",
    "description: 'it''s single-quoted'\n",
    'description: "esc \\" \\\\ \\t \\n \\/ \\u00e9 \\x41 \\U0001F680"\n',
    "description: 'quoted # is not a comment: and neither is this'\n",
    'description: "a" # a real comment after a quote\n',
    "members: {}\n",
    "members:\n  repo-a:\n    mode: active\n  repo_b: {owner: self, mode: parked}   # gone\n",
    "members:\n  r: {owner: 'it''s', mode: \"x y\"}\n",
    "groups: [\"One — two\", plain words, 'single']\n",
    "groups: []\n",
    "supersedes:\n  - a-b\n  - 'c-d'\n  - \"e: f\"\n",
    "supersedes:\n- a-b\n- c-d\nname: x\n",
    "metadata:\n  type: project\n  originSessionId: abc-123\n",
    "# a comment line\nname: x\n\n   \nother: y\n",
    "url: http://example.com/a#b\n",
    "x: a:b\nv: C#\nz: 100%\nw: a!b\n",
    "x: -leading\nv: ?query\nz: :colon\n",
    "x: trailing spaces   \nv: a  b\n",
    "x: tab\tinside\n",
    "last_verified: 2026-10-02\n",
    "x: crlf\r\nv: z\r\n",
    "empty:\nnext: v\n",
    "a.b_c-d: dotted key\n",
]


@pytest.mark.parametrize("block", ACCEPTED)
def test_what_it_accepts_reads_as_yaml_reads_it(block: str):
    assert parse_yaml_subset(block) == (yaml_oracle.load(block), [])


# Each is refused. pyyaml either raises on it or reads something the subset will not vouch
# for (a block scalar, a tag, an alias, a duplicate key, a multi-line value, ...).
REJECTED = {
    "an unquoted ': '": "description: RESOLVED - `build-mode: manual` is merged\n",
    "a value ending in ':'": "description: see:\n",
    "a line with no key": "name: x\njust words, no key\n",
    "an unterminated double quote": 'x: "abc\n',
    "an unterminated single quote": "x: 'abc\n",
    "a quote spanning lines": 'x: "abc\n  def"\n',
    "tab indentation": "members:\n\trepo: x\n",
    "a plain value continued on the next line": "x: a\n  b\n",
    "a nested key under a value": "x: a\n  y: b\n",
    "an indented first line": "  x: a\n",
    "a duplicate key": "x: a\nx: b\n",
    "a key YAML types as bool": "true: x\n",
    "a key YAML types as int": "123: x\n",
    "a key YAML 1.1 types as bool, though pyyaml does not": "y: x\n",
    "an unknown escape": 'x: "\\q"\n',
    "a control character": "x: a\x07b\n",
    "a lone carriage return": "x: a\rb\n",
    "a unicode line separator": "x: a\u2028b\n",
    "text after a closing quote": 'x: "a" b\n',
    "a value that is only a comment": "x: # nothing\n",
    "an empty list item": "s:\n  -\n",
    "a trailing comma": "g: [a, b,]\n",
    "a nested flow list": "g: [[a]]\n",
    "a flow list over two lines": "g: [a,\n  b]\n",
    "a mapping inside a flow list": "g: [a: b]\n",
    "a nested flow mapping": "m: {a: {b: c}}\n",
    "a duplicate flow key": "m: {a: b, a: c}\n",
    "an alias in a flow list": "g: [*x]\n",
    "an unterminated flow list": "g: [a, b\n",
    "a flow item with a colon": "g: [a:b]\n",
    **{f"a value starting with {c!r}": f"x: {c}v\n" for c in "*&!|>%@`,]}"},
    "a literal block scalar": "x: |\n  text\n",
    "a block sequence marker as a value": "x: - a\n",
    "a mapping key marker as a value": "x: ? a\n",
    "a list item holding a mapping": "s:\n  - a: b\n",
}


@pytest.mark.parametrize("block", REJECTED.values(), ids=REJECTED.keys())
def test_what_yaml_might_misread_is_refused_and_read_leniently(block: str):
    with pytest.raises(FrontmatterError):
        parse_yaml_subset(block)
    meta, _, problems = parse_frontmatter("---\n" + block + "---\n")
    assert len(problems) == 1 and "not valid YAML" in problems[0]
    assert isinstance(meta, dict)


def test_an_unquoted_hash_is_kept_whole_and_named_at_any_depth():
    meta, notes = parse_yaml_subset("description: x (PR #12) y\nmembers:\n  r: a #b\n")
    assert meta == {"description": "x (PR #12) y", "members": {"r": "a #b"}}
    assert len(notes) == 2 and "`description:`" in notes[0] and "`r:`" in notes[1]
    assert yaml_oracle.load("description: x (PR #12) y\n") == {"description": "x (PR"}


def test_values_yaml_would_type_stay_strings():
    block = "a: true\nb: 123\nc: null\nd: ~\ne: no\nf: 1.5\ng: 12:30\n"
    meta, _ = parse_yaml_subset(block)
    assert meta == {k: v for k, v in (ln.split(": ") for ln in block.splitlines())}
    assert yaml_oracle.load(block) != meta  # the one deliberate difference


def test_a_bare_no_still_declines_a_split():
    # YAML read `splittable: no` as False; the stdlib reader keeps the text.
    meta, _, _ = parse_frontmatter("---\nsplittable: no\n---\n")
    assert no_split(meta) == no_split({"splittable": False})


def test_the_reference_is_pyyaml_not_the_runtime():
    assert yaml_oracle.Loader.__mro__[1] in (
        getattr(yaml, "CSafeLoader", yaml.SafeLoader),
        yaml.SafeLoader,
    )
