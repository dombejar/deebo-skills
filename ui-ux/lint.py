#!/usr/bin/env python3
"""Lint the UI and UX list: one JSON record per line in lines.jsonl.

Usage: python ui-ux/lint.py [path]   (default: lines.jsonl beside this file)
Prints one problem per line and exits 1 on any problem; exits 0 on a clean file.
Standard library only.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

DEFAULT = Path(__file__).resolve().parent / "lines.jsonl"

# The allowed kinds. One place to change. "Report check" is the list's own
# seventh kind (lines T2 and T6).
KINDS = ("Ask", "Rule", "Scan", "Probe", "Eye", "Person", "Report check")
FITS = ("All", "Phone", "Desk")
SURE = ("R", "C", "F", "E", "H")

REQUIRED_FIELDS = ("id", "group", "group_name", "text", "kinds", "fits", "from", "sure")
# Fields a line may carry. A later ticket fills "check": the name of the
# check that holds a Scan or Probe line.
OPTIONAL_FIELDS = ("check",)

ID_RX = re.compile(r"([A-Z])([1-9][0-9]*)")
# The repo is public: these never belong in the list.
PRIVATE = (("Dom", re.compile(r"\bDom\b")), ("HQ #", re.compile(r"HQ #")))


def _blank(value) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, list):
        return not value
    return False


def _text_values(value):
    # A loop, not recursion: a deeply nested field must not crash the lint.
    stack = [value]
    while stack:
        v = stack.pop()
        if isinstance(v, str):
            yield v
        elif isinstance(v, list):
            stack.extend(v)
        elif isinstance(v, dict):
            stack.extend(v.values())


def lint_records(records) -> list[str]:
    """records: iterable of (file line number, parsed object). Returns problems."""
    probs: list[str] = []
    seen: dict[str, int] = {}
    for n, rec in records:
        if not isinstance(rec, dict):
            probs.append(f"line {n}: not a JSON object")
            continue
        rid = rec.get("id")
        m = ID_RX.fullmatch(rid) if isinstance(rid, str) else None
        # Only a well-formed id is echoed bare; anything else goes by line number.
        name = rid if m else f"line {n}"

        if _blank(rid) or not isinstance(rid, str):
            probs.append(f"line {n}: no id")
        else:
            if not m:
                probs.append(f"{name}: id {ascii(rid)} is not a group letter and a number")
            elif rec.get("group") != m.group(1):
                probs.append(f"{name}: id {rid} is not in its group {ascii(rec.get('group'))}")
            if rid in seen:
                probs.append(f"{name}: number used twice (lines {seen[rid]} and {n})")
            else:
                seen[rid] = n

        for field in ("group", "group_name", "text"):
            if _blank(rec.get(field)) or not isinstance(rec.get(field), str):
                probs.append(f"{name}: no {field.replace('_', ' ')}")

        kinds = rec.get("kinds")
        if _blank(kinds) or not isinstance(kinds, list):
            probs.append(f"{name}: no kind")
        else:
            for k in kinds:
                if not isinstance(k, str):
                    probs.append(f"{name}: a kind is not text")
                elif k not in KINDS:
                    probs.append(f"{name}: kind {ascii(k)} is not one of {', '.join(KINDS)}")

        fits = rec.get("fits")
        if _blank(fits) or not isinstance(fits, str):
            probs.append(f"{name}: no fit")
        elif fits not in FITS:
            probs.append(f"{name}: fit {ascii(fits)} is not one of {', '.join(FITS)}")

        if _blank(rec.get("from")) or not isinstance(rec.get("from"), str):
            probs.append(f"{name}: no source")

        sure = rec.get("sure")
        if _blank(sure) or not isinstance(sure, list):
            probs.append(f"{name}: no sure mark")
        else:
            for s in sure:
                if not isinstance(s, str):
                    probs.append(f"{name}: a sure mark is not text")
                elif s not in SURE:
                    probs.append(f"{name}: sure mark {ascii(s)} is not one of {', '.join(SURE)}")

        if "check" in rec and (_blank(rec["check"]) or not isinstance(rec["check"], str)):
            probs.append(f"{name}: check is not a name")

        for key in rec:
            if key not in REQUIRED_FIELDS and key not in OPTIONAL_FIELDS:
                probs.append(f"{name}: unknown field {ascii(key)}")

        for value in rec.values():
            for text in _text_values(value):
                for label, rx in PRIVATE:
                    if rx.search(text):
                        probs.append(f"{name}: holds {label!r}, which must not be in the public list")
    return probs


class _RepeatedKey(ValueError):
    pass


def _no_repeated_keys(pairs):
    keys = [k for k, _ in pairs]
    for k in keys:
        if keys.count(k) > 1:
            raise _RepeatedKey(f"field {ascii(k)} given twice")
    return dict(pairs)


def lint_file(path: Path) -> list[str]:
    if not path.is_file():
        return [f"no such file: {path}"]
    try:
        text = path.read_bytes().decode("utf-8")
    except UnicodeDecodeError as e:
        return [f"not UTF-8 text ({e.reason} at byte {e.start})"]
    probs: list[str] = []
    records = []
    # Split on newlines only: str.splitlines() also splits on U+2028 and the like.
    rows = text.split("\n")
    if rows and rows[-1] == "":
        rows.pop()
    for n, raw in enumerate(rows, 1):
        raw = raw.rstrip("\r")
        if not raw.strip():
            probs.append(f"line {n}: blank line")
            continue
        try:
            records.append((n, json.loads(raw, object_pairs_hook=_no_repeated_keys)))
        except _RepeatedKey as e:
            probs.append(f"line {n}: {e}")
        except json.JSONDecodeError as e:
            probs.append(f"line {n}: not JSON ({e.msg})")
        except (ValueError, RecursionError) as e:
            probs.append(f"line {n}: not JSON ({type(e).__name__})")
    if not records:
        probs.append("the file holds no lines")
    return probs + lint_records(records)


def main(argv: list[str]) -> int:
    path = Path(argv[0]) if argv else DEFAULT
    probs = lint_file(path)
    if probs:
        print(f"{len(probs)} problem(s) in {path.name}:")
        for p in probs:
            print(p)
        return 1
    print(f"ui-ux lint ok: {path.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
