"""Line I5: Nothing starts at size 0. Start at 0.9 to 0.97 and see-through.

Reads the start states in CSS (style sheets and <style> blocks): a @keyframes
`from` or `0%` frame, and a rule inside `@starting-style`; and the `initial`
object of a JSX motion tag. A start scale below 0.9, or above 0.97 and under
1, is a fault (near when within 0.02 of the range); a start that scales in
range with no opacity below 1 is a fault. Also flags `transform: scale(0)` or
`scale: 0` in any rule, and the Tailwind class `scale-0` on a markup tag.
Leaves out scaleX and scaleY (an underline or a progress bar that grows
along one side), scale in end frames, scale(1) and none, hover scales, rules with
:hover, Tailwind `scale-0` behind a hover, focus, active, data-, aria-,
group or peer variant, and any text in comments.
"""
from __future__ import annotations

import re

from scanlib import (MARKUP_FILES, SCRIPTS, STYLE_FILES, STYLE_SHEETS, blank_comments, css_rules,
                     house_result, jsx_prop_object, keyframes, line_of, tags, top_keys)
from uiux_core import FAIL, NEAR, Finding

LINE = "I5"
HOUSE = house_result(LINE)
LIMIT = "start at scale 0.9 to 0.97, see-through"
FILES = tuple(dict.fromkeys(STYLE_FILES + MARKUP_FILES + SCRIPTS))

LOW, HIGH, SLACK = 0.9, 0.97, 0.02
SCALE_FN = re.compile(r"scale(3d|x|y)?\(([^)]*)\)", re.I)
SKIP_VARIANT = re.compile(r"hover|focus|active|data-|aria-|group|peer")


def _num(word: str):
    word = word.strip()
    try:
        return float(word[:-1]) / 100 if word.endswith("%") else float(word)
    except ValueError:
        return None


def _factors(prop: str, value: str):
    """(shown, [factors]) for each scale in a declaration."""
    out = []
    if prop == "transform":
        for m in SCALE_FN.finditer(value):
            args = [_num(a) for a in m.group(2).split(",")]
            kind = (m.group(1) or "").lower()
            if kind == "3d":
                args = args[:2]
            elif kind in ("x", "y"):
                continue   # one axis: an underline or a progress bar reveal, not a size
            if args and None not in args:
                out.append((m.group(0), args))
    elif prop == "scale":
        args = [_num(a) for a in value.split()[:2]]
        if args and None not in args:
            out.append((f"scale: {value.strip()}", args))
    return out


def _fault(factors):
    """FAIL, NEAR or None for the first factor outside 0.9 to 0.97."""
    for f in factors:
        if f >= 1 or LOW <= f <= HIGH:
            continue
        near = (LOW - SLACK <= f < LOW) or (HIGH < f < 1)
        return NEAR if near else FAIL
    return None


def _start(path, text, what, decls):
    """Findings for one start state. decls: [(prop, value, offset)]."""
    scaled, opacity_ok = False, False
    for prop, value, pos in decls:
        if prop == "opacity":
            v = _num(value)
            if v is not None and v < 1:
                opacity_ok = True
        for shown, fs in _factors(prop, value):
            if all(f >= 1 for f in fs):
                continue
            kind = _fault(fs)
            if kind:
                yield Finding(LINE, kind, {"file": path, "line": line_of(text, pos)},
                              f"{what} starts at {shown}"[:100], LIMIT)
                return
            scaled = True
            seen_shown = shown
            seen_pos = pos
    if scaled and not opacity_ok:
        yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, seen_pos)},
                      f"{what} starts at {seen_shown} with no opacity"[:100], LIMIT)


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    rules = list(css_rules(path, text))
    for name, frames in keyframes(rules).items():
        for sel, fr in frames:
            if sel.replace(" ", "") in ("from", "0%") or any(s.strip() in ("from", "0%") for s in sel.split(",")):
                yield from _start(path, text, f"@keyframes {name}", list(fr.decls()))
    for r in rules:
        in_start = r.inside(r"@starting-style") or r.prelude.startswith("@starting-style")
        if in_start and (not r.is_at or r.prelude.startswith("@starting-style")):
            sel = " ".join(r.selector.split())[:50]
            yield from _start(path, text, f"@starting-style {sel}".strip(), list(r.decls()))
            continue
        if r.is_at or r.inside(r"keyframes") or ":hover" in r.selector:
            continue
        for prop, value, pos in r.decls():
            for shown, fs in _factors(prop, value):
                if all(f == 0 for f in fs):
                    sel = " ".join(r.selector.split())[:50]
                    yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, pos)},
                                  f"{sel} {shown if prop == 'scale' else 'transform: ' + shown}"[:100], LIMIT)
    if path.lower().endswith(STYLE_SHEETS):
        return
    motion = set(re.findall(r"<(motion\.\w+)", text))
    if motion:
        for tag in tags(text, motion, ignore_case=False):
            obj = jsx_prop_object(tag, "initial")
            keys = top_keys(obj) if obj else {}
            n = line_of(text, tag.start)
            scaled = None
            v = _num(keys.get("opacity", ""))
            opacity_ok = v is not None and v < 1
            for key in ("scale",):
                f = _num(keys.get(key, ""))
                if f is None or f >= 1:
                    continue
                kind = _fault([f])
                if kind:
                    yield Finding(LINE, kind, {"file": path, "line": n},
                                  f"{tag.name} initial starts at {key} {keys[key]}", LIMIT)
                    scaled = False
                    break
                scaled = scaled or key + " " + keys[key]
            if scaled and not opacity_ok:
                yield Finding(LINE, FAIL, {"file": path, "line": n},
                              f"{tag.name} initial starts at {scaled} with no opacity", LIMIT)
    names = set(re.findall(r"<([A-Za-z][\w.:-]*)(?=[\s/>])", text))
    for tag in (tags(text, names) if names else []):
        for cls in tag.classes():
            variants, _, base = cls.rpartition(":")
            if base == "scale-0" and not SKIP_VARIANT.search(variants):
                yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, tag.start)},
                              "class scale-0", LIMIT)
