"""The mistakes playbook: one-line rules with checks, the incident write-ups in a history file,
and no path from one machine (HQ #244)."""
from __future__ import annotations

import re
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKILL_DIR = REPO / "skills" / "magician-mistakes-playbook"
SKILL = SKILL_DIR / "SKILL.md"
HISTORY = SKILL_DIR / "HISTORY.md"

RULE = re.compile(r"^(\d+)\. (.+)$")
MACHINE_PATH = re.compile(r"[A-Za-z]:\\Users\\|/Users/[A-Za-z]|/home/[A-Za-z]|db122", re.I)


def body(path):
    text = path.read_text(encoding="utf-8")
    assert text.startswith("---"), "%s has no frontmatter" % path.name
    return text.split("---", 2)[2]


def rules():
    return [RULE.match(line) for line in body(SKILL).splitlines() if RULE.match(line)]


def test_rules_are_one_line_each_with_a_check():
    found = rules()
    assert 12 <= len(found) <= 18, "expected about 15 rules, found %d" % len(found)
    assert [int(m.group(1)) for m in found] == list(range(1, len(found) + 1))
    for m in found:
        assert " Check: " in m.group(2), "rule %s has no check" % m.group(1)
    lines = body(SKILL).splitlines()
    for i, line in enumerate(lines):
        if RULE.match(line) and i + 1 < len(lines):
            nxt = lines[i + 1]
            assert nxt == "" or RULE.match(nxt), "rule line %d wraps onto the next line" % (i + 1)


def test_skill_is_short_and_names_its_history():
    assert len(SKILL.read_text(encoding="utf-8")) < 7000
    assert "HISTORY.md" in SKILL.read_text(encoding="utf-8")


def test_history_keeps_every_write_up():
    text = HISTORY.read_text(encoding="utf-8")
    heads = re.findall(r"^## (\d+)\. ", text, re.M)
    assert [int(n) for n in heads] == list(range(1, 16))
    for word in ("**What happened.**", "**Rule.**", "**Check.**"):
        assert text.count(word) >= 15, word


def test_no_path_from_one_machine():
    for path in (SKILL, HISTORY):
        for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            assert not MACHINE_PATH.search(line), "%s:%d names one machine's path" % (path.name, i)
