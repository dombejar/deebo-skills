"""Line I15: CSS first. A motion library only for springs, layout changes, exits and drags. Never for a fade.

Flags a JSX motion tag (motion.div, m.div) that only fades: no layout, drag,
exit or variants, no spring, and its initial / animate / whileInView /
whileHover objects hold only opacity (and transition). Also a gsap.to / from /
fromTo whose object sets only opacity or autoAlpha plus duration, ease, delay,
stagger.
Leaves out: tags that move (x, y, scale ...), tags with variants or a prop that
is not an object written in place (cannot tell), and anything in a comment.
"""
from __future__ import annotations

import re

from uiux_core import FAIL, Finding
from scanlib import blank_comments, house_result, jsx_prop_object, line_of, matching, tags, top_keys

LINE = "I15"
HOUSE = house_result(LINE)
LIMIT = "CSS for a fade; a motion library for springs, layout, exits, drags"
FILES = (".jsx", ".tsx", ".js", ".mjs", ".ts", ".vue", ".svelte", ".astro")

NOT_A_FADE = re.compile(r"(?<![\w:.-])(?:layout\w*|drag\w*|while(?!InView|Hover)\w+|exit|variants|style|on[A-Z]\w*)(?![\w:.-])")
STATE_PROPS = ("initial", "animate", "whileInView", "whileHover")
GSAP = re.compile(r"gsap\.(to|from|fromTo)\s*\(")
GSAP_OK = {"opacity", "autoAlpha", "duration", "ease", "delay", "stagger"}


def _tag_only_fades(tag) -> bool:
    if NOT_A_FADE.search(tag.attrs):
        return False
    trans = jsx_prop_object(tag, "transition")
    if trans is not None and "spring" in trans:
        return False
    fades = False
    for name in STATE_PROPS:
        raw = tag.attr(name)
        if raw is None:
            continue
        if not raw.strip().startswith("{"):
            return False   # a name or a variable: cannot tell
        keys = top_keys(jsx_prop_object(tag, name))
        if not set(keys) <= {"opacity", "transition"}:
            return False
        if "spring" in keys.get("transition", ""):
            return False
        fades = fades or "opacity" in keys
    return fades


def _objects(text: str, start: int, end: int):
    """The inside of each top-level { } between start and end."""
    i = start
    while i < end:
        ch = text[i]
        if ch == "{":
            j = matching(text, i)
            yield text[i + 1:j]
            i = j + 1
        elif ch in "([":
            i = matching(text, i) + 1
        elif ch in "\"'`":
            k = text.find(ch, i + 1)
            i = len(text) if k < 0 else k + 1
        else:
            i += 1


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    names = sorted(set(re.findall(r"<((?:motion|m)\.\w+)", text)))
    if names:
        for tag in tags(text, names, ignore_case=False):
            if _tag_only_fades(tag):
                yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, tag.start)},
                              f"{tag.name} only fades", LIMIT)
    for m in GSAP.finditer(text):
        end = matching(text, m.end() - 1)
        objs = [top_keys(o) for o in _objects(text, m.end(), end)]
        if any("..." in o for o in _objects(text, m.end(), end)):
            continue   # a spread may hold movement: cannot tell
        if objs and all(set(k) <= GSAP_OK and ({"opacity", "autoAlpha"} & set(k)) for k in objs):
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, m.start())},
                          f"gsap.{m.group(1)} only fades", LIMIT)
