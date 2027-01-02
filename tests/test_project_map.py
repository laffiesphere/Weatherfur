"""The map of the project stays true: CLAUDE.md and .claude/rules/.

A session reads the map in place of searching, so a path in it that no longer
exists sends the session the wrong way.
"""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
RULES = sorted((ROOT / ".claude" / "rules").glob("*.md"))
AREAS = sorted((ROOT / "docs" / "areas").glob("*.md"))

#: A path from the top of the repository, in backticks.
PATH = re.compile(r"`((?:app|static|tests|docs|tools|\.claude)/[\w./-]+)`")


def _files(pattern: str) -> set:
    """What a rule's pattern matches; Path.glob does not know {a,b}."""
    braces = re.search(r"\{([^}]*)\}", pattern)
    if braces:
        options = [pattern.replace(braces.group(0), option, 1) for option in braces.group(1).split(",")]
    else:
        options = [pattern]
    found = set()
    for option in options:
        # Before Python 3.13 a "**" at the end finds folders only.
        glob = option + "/*" if option.endswith("**") else option
        matches = {path for path in ROOT.glob(glob) if path.is_file()}
        assert matches, f"{option} matches no file"
        found |= matches
    return found


def _paths(rule: Path) -> list:
    return re.findall(r'^  - "(.+)"$', rule.read_text(encoding="utf-8").split("---")[1], re.M)


@pytest.mark.parametrize("rule", RULES, ids=lambda path: path.stem)
def test_a_rule_is_short_and_matches_files(rule: Path):
    assert len(rule.read_text(encoding="utf-8").splitlines()) <= 40
    assert _paths(rule)
    for pattern in _paths(rule):
        _files(pattern)


@pytest.mark.parametrize("page", [ROOT / "CLAUDE.md", *RULES, *AREAS], ids=lambda path: path.stem)
def test_every_path_in_the_map_exists(page: Path):
    missing = [path for path in PATH.findall(page.read_text(encoding="utf-8")) if not (ROOT / path).exists()]
    assert not missing


def test_every_rule_is_in_the_map():
    text = (ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    assert [rule.name for rule in RULES if f".claude/rules/{rule.name}" not in text] == []
