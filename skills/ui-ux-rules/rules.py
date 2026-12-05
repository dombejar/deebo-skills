#!/usr/bin/env python3
"""Write and lint the rule block of the ui-ux-rules skill.

The block in SKILL.md comes from the Rule lines of ui-ux/lines.jsonl, and ends
with the Person lines: what only a person can check. One place changes a line:
the list. This script writes the block from it, and the lint fails when the
two disagree.

    python skills/ui-ux-rules/rules.py           # lint; exit 1 on any problem
    python skills/ui-ux-rules/rules.py --write   # rewrite the block from the list
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKILL = HERE / "SKILL.md"
DATA = HERE.parent.parent / "ui-ux" / "lines.jsonl"

START = "<!-- rules:start: written by rules.py --write from ui-ux/lines.jsonl; do not edit by hand -->"
END = "<!-- rules:end -->"
START_RX = re.compile(r"^<!-- rules:start\b.*-->$", re.M)
END_RX = re.compile(r"^<!-- rules:end\b.*-->$", re.M)
LINE_RX = re.compile(r"^\s*[-*]\s+\**([A-Z]\d+)\**\s*:\s?(.*)$")

PARTS = {"All": "All apps", "Phone": "Phone app", "Desk": "Dense desktop tool"}
EMPTY = "No rule lines here yet."
# The Person lines' part, after the three parts of the Rule lines (ticket 201).
PERSON = "A person checks"
PERSON_NOTE = "A script cannot judge these. A person checks them, on the real screen."


def load_rules(data: Path = DATA) -> list[dict]:
    """The list's records, in its own order."""
    # Split on "\n" only, as ui-ux/lint.py does: text may hold other line breaks.
    return [json.loads(l) for l in _read(data).split("\n") if l.strip()]


def _read(path: Path) -> str:
    """The file's text with CRLF made LF, and no other line break touched."""
    return path.read_bytes().decode("utf-8").replace("\r\n", "\n")


def render(records: list[dict]) -> str:
    """The rule block, from the Rule lines of the given records, without its markers."""
    rules = [r for r in records if "Rule" in r.get("kinds", [])]
    out: list[str] = []
    for fit, title in PARTS.items():
        out += [f"## {title}", ""]
        mine = [r for r in rules if r.get("fits") == fit]
        if not mine:
            out += [EMPTY, ""]
            continue
        group = None
        for r in mine:
            if r["group_name"] != group:
                if group is not None:
                    out.append("")
                group = r["group_name"]
                out += [f"### {group}", ""]
            out.append(f"- {r['id']}: {r['text']}")
        out.append("")
    out += [f"## {PERSON}", "", PERSON_NOTE, ""]
    out += [f"- {r['id']}: {r['text']}" for r in records if "Person" in r.get("kinds", [])] or [EMPTY]
    out.append("")
    return "\n".join(out).rstrip("\n")


def _block(records: list[dict]) -> str:
    """What sits between the markers."""
    return "\n\n" + render(records) + "\n\n"


def _split(text: str):
    """(before, block, after) around the markers, or None when they are not there once each."""
    starts, ends = list(START_RX.finditer(text)), list(END_RX.finditer(text))
    if len(starts) != 1 or len(ends) != 1 or ends[0].start() < starts[0].end():
        return None
    s, e = starts[0], ends[0]
    return text[: s.end()], text[s.end():e.start()], text[e.start():]


def lint_text(text: str, records: list[dict]) -> list[str]:
    probs = []
    by_id = {r["id"]: r for r in records}
    rules = [r for r in records if "Rule" in r.get("kinds", [])]
    people = [r for r in records if "Person" in r.get("kinds", [])]
    split = _split(text)
    if split is None:
        probs.append("the rules:start and rules:end markers must each appear once, in that order")
        block_start = block_end = -1
    else:
        if START not in split[0]:
            probs.append("the rules:start marker is not the one rules.py --write writes")
        if not split[2].startswith(END + "\n") and split[2] != END:
            probs.append("the rules:end marker is not the one rules.py --write writes")
        block_start = len(split[0])
        block_end = block_start + len(split[1])

    seen: Counter = Counter()
    part = None
    pos = 0
    for line in text.split("\n"):
        here, pos = pos, pos + len(line) + 1
        inside = block_start <= here < block_end
        if inside and line.startswith("## "):
            part = line[3:].strip()
        m = LINE_RX.match(line)
        if not m:
            continue
        lid, words = m.group(1), m.group(2)
        person = inside and part == PERSON
        seen[(lid, person)] += 1
        rec = by_id.get(lid)
        if rec is None:
            probs.append(f"{lid}: the skill holds a line the list does not have")
            continue
        if person:
            if "Person" not in rec.get("kinds", []):
                probs.append(f"{lid}: the part {PERSON!r} holds a list line that is not a Person line")
            elif words != rec["text"]:
                probs.append(f"{lid}: its words differ from the list")
            continue
        if "Rule" not in rec.get("kinds", []):
            probs.append(f"{lid}: the skill holds a list line that is not a Rule line")
            continue
        if words != rec["text"]:
            probs.append(f"{lid}: its words differ from the list")
        if rec.get("fits") not in PARTS:
            probs.append(f"{lid}: its fits value {rec.get('fits')!r} is not All, Phone or Desk")
        elif not inside:
            probs.append(f"{lid}: sits outside the rule block")
        elif part != PARTS.get(rec.get("fits")):
            probs.append(f"{lid}: fits {rec.get('fits')} but sits in the part {part!r}")

    for (lid, person), n in seen.items():
        if n > 1:
            probs.append(f"{lid}: appears {n} times" + (f" in the part {PERSON!r}" if person else ""))
    for r in rules:
        if r.get("fits") not in PARTS and (r["id"], False) not in seen:
            probs.append(f"{r['id']}: its fits value {r.get('fits')!r} is not All, Phone or Desk")
        elif (r["id"], False) not in seen:
            probs.append(f"{r['id']}: the skill misses this Rule line")
    for r in people:
        if (r["id"], True) not in seen:
            probs.append(f"{r['id']}: the skill misses this Person line, in the part {PERSON!r}")

    if not probs and split is not None and split[1] != _block(records):
        probs.append("the rule block is not what rules.py --write would write from the list")
    return probs


def lint(skill: Path = SKILL, data: Path = DATA) -> list[str]:
    return lint_text(_read(skill), load_rules(data))


def write(skill: Path = SKILL, data: Path = DATA) -> None:
    raw = skill.read_bytes().decode("utf-8")
    text = raw.replace("\r\n", "\n")
    split = _split(text)
    if split is None:
        raise SystemExit(f"{skill}: the rules:start and rules:end markers must each appear once")
    before, _, after = split
    before = START_RX.sub(lambda _m: START, before)
    after = END_RX.sub(lambda _m: END, after, count=1)
    out = before + _block(load_rules(data)) + after
    if "\r\n" in raw:  # keep a CRLF file CRLF
        out = out.replace("\n", "\r\n")
    skill.write_bytes(out.encode("utf-8"))


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--write", action="store_true", help="rewrite the rule block from the list")
    ap.add_argument("--skill", type=Path, default=SKILL)
    ap.add_argument("--data", type=Path, default=DATA)
    args = ap.parse_args(argv)
    if args.write:
        write(args.skill, args.data)
    probs = lint(args.skill, args.data)
    if probs:
        print(f"{len(probs)} problem(s):")
        for p in probs:
            print(p)
        return 1
    print("ui-ux-rules ok: the rule block matches the list")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
