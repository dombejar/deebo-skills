"""Line I4: Three named curves. Never `ease-in` on a screen part. `linear` only for progress.

Reads CSS (style sheets and <style> blocks): `ease-in` (not ease-in-out) in
a transition or animation part or a timing-function property; `linear` on a
rule or animation not named for progress, a spinner, a loader, a marquee,
a skeleton and the like (infinite animations are left out). Reads the
Tailwind classes `ease-in` and `ease-linear` on markup tags, and
`ease: "easeIn"` in scripts. Counts distinct cubic-bezier(...) values in a
file and flags the fourth.
Leaves out keyframe frames, `ease-in-out`, `linear(...)`, steps(), and any
text in comments.
"""
from __future__ import annotations

import re

from scanlib import (ALL_FILES, MARKUP_FILES, SCRIPTS, STYLE_FILES, STYLE_SHEETS, animations,
                     blank_comments, css_rules, house_result, line_of, split_list, tags)
from uiux_core import FAIL, Finding

LINE = "I4"
HOUSE = house_result(LINE)
LIMIT = "three named curves, no ease-in, linear only for progress"
FILES = tuple(dict.fromkeys(STYLE_FILES + MARKUP_FILES + SCRIPTS))

PROGRESS = re.compile(r"progress|spinner|spin|loader|loading|marquee|ticker|indeterminate|skeleton|shimmer", re.I)
BEZIER = re.compile(r"cubic-bezier\(([^)]*)\)", re.I)
EASE_IN_JS = re.compile(r"""\bease\s*:\s*(["'])easeIn\1""")


def _f(path, n, value, limit):
    return Finding(LINE, FAIL, {"file": path, "line": n}, " ".join(value.split())[:100], limit)


def _words(value: str) -> list[str]:
    return re.sub(r"cubic-bezier\([^)]*\)|steps\([^)]*\)|linear\([^)]*\)", " ", value.lower()).replace(",", " ").split()


def _curve(args: str):
    try:
        nums = [float(a) for a in args.split(",")]
    except ValueError:
        return None
    return f"cubic-bezier({', '.join(format(x, 'g') for x in nums)})" if len(nums) == 4 else None


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    for r in css_rules(path, text):
        if r.is_at or r.inside(r"keyframes"):
            continue
        sel = " ".join(r.selector.split())[:50]
        # (kind, timing words, infinite, name, offset)
        parts = []
        for prop, value, pos in r.decls():
            if prop in ("transition", "-webkit-transition"):
                for seg in split_list(value):
                    parts.append(("transition", _words(seg), False, "", pos))
            elif prop == "transition-timing-function":
                for seg in split_list(value):
                    parts.append(("transition", _words(seg), False, "", pos))
            elif prop == "animation-timing-function" and r.get("animation-name") is None:
                for seg in split_list(value):
                    parts.append(("animation", _words(seg), False, "", pos))
        for name, _d, timing, inf, pos in animations(r):
            parts.append(("animation", _words(timing), inf, name, pos))
        seen = set()
        for kind, words, inf, name, pos in parts:
            n = line_of(text, pos)
            if "ease-in" in words and (n, kind, "ease-in") not in seen:
                seen.add((n, kind, "ease-in"))
                yield _f(path, n, f"{sel} {kind} ease-in", "never ease-in on a screen part")
            if ("linear" in words and not inf and not PROGRESS.search(sel) and not PROGRESS.search(name)
                    and (n, kind, "linear") not in seen):
                seen.add((n, kind, "linear"))
                yield _f(path, n, f"{sel} {kind} linear", "linear only for progress")
    if not path.lower().endswith(STYLE_SHEETS):
        names = set(re.findall(r"<([A-Za-z][\w.:-]*)(?=[\s/>])", text))
        for tag in (tags(text, names) if names else []):
            classes = tag.classes()
            n = line_of(text, tag.start)
            for cls in classes:
                base = cls.rsplit(":", 1)[-1]
                if base == "ease-in":
                    yield _f(path, n, "class ease-in", "never ease-in on a screen part")
                elif base == "ease-linear" and not PROGRESS.search(" ".join(classes)):
                    yield _f(path, n, "class ease-linear", "linear only for progress")
    for m in EASE_IN_JS.finditer(text):
        yield _f(path, line_of(text, m.start()), 'ease: "easeIn"', "never ease-in on a screen part")
    curves = []
    for m in BEZIER.finditer(text):
        c = _curve(m.group(1))
        if c and c not in curves:
            curves.append(c)
            if len(curves) == 4:
                yield _f(path, line_of(text, m.start()), f"a fourth curve {c}", "three named curves")
