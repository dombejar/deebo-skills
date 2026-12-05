"""Line I1: Move only position and see-through. Never width, height, top, left, margin or padding.

Reads CSS (style sheets and <style> blocks): each transition part and each
`transition-property` list that names a layout property, and each @keyframes
block with a frame that sets one. Reads JSX motion tags (`<motion.div`): an
initial, animate, exit, whileHover, whileTap or whileInView object with a
layout key. Reads Tailwind `transition-[height]` classes on markup tags.
Leaves out `transition: all` (line I2 holds it), transform, opacity,
clip-path and colors, and any text in comments.

The page check opens the page and taps each part that may open something
(see probelib), and reads each motion the browser runs: at load and after
each tap. A motion that changes a layout property is named with its element,
property and time. A motion drawn frame by frame in a script is not seen.
"""
from __future__ import annotations

import re

from scanlib import (ALL_FILES, STYLE_SHEETS, blank_comments, css_rules, jsx_prop_object, keyframes,
                     line_of, tags, top_keys, transitions, house_result)
import probelib
from uiux_core import FAIL, Finding

LINE = "I1"
HOUSE = house_result(LINE)
LIMIT = "move only position and see-through"
FILES = ALL_FILES

LAYOUT = re.compile(r"(?:(?:min|max)-)?(?:width|height)|top|left|right|bottom"
                    r"|inset(?:-[a-z-]+)?|margin(?:-[a-z-]+)?|padding(?:-[a-z-]+)?")
MOTION_PROPS = ("initial", "animate", "exit", "whileHover", "whileTap", "whileInView")
TW_TRANSITION = re.compile(r"transition-\[([^\]]*)\]")


def _is_layout(name: str) -> bool:
    return bool(LAYOUT.fullmatch(name.strip().lower()))


def _kebab(key: str) -> str:
    return re.sub(r"[A-Z]", lambda m: "-" + m.group(0).lower(), key)


def _find(path: str, n: int, value: str) -> Finding:
    return Finding(LINE, FAIL, {"file": path, "line": n}, " ".join(value.split())[:100], LIMIT)


def _all_tags(text: str):
    names = set(re.findall(r"<([A-Za-z][\w.:-]*)(?=[\s/>])", text))
    return tags(text, names) if names else []


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    rules = list(css_rules(path, text))
    for r in rules:
        if r.is_at:
            continue
        for name, dur, _words, pos in transitions(r):
            if _is_layout(name):
                shown = f"transition: {name}" + (f" {dur:g}ms" if dur is not None else "")
                yield _find(path, line_of(text, pos), shown)
        if r.get("transition-duration") is None:   # with a duration, transitions() read it above
            for prop, value, pos in r.decls():
                if prop == "transition-property":
                    for name in value.split(","):
                        if _is_layout(name):
                            yield _find(path, line_of(text, pos), f"transition-property: {name.strip()}")
    for kf_name, frames in keyframes(rules).items():
        hit = next(((p, pos) for _sel, fr in frames for p, _v, pos in fr.decls() if _is_layout(p)), None)
        if hit:
            yield _find(path, line_of(text, hit[1]), f"@keyframes {kf_name} sets {hit[0]}")
    if path.lower().endswith(STYLE_SHEETS):
        return
    motion = set(re.findall(r"<(motion\.\w+)", text))
    if motion:
        for tag in tags(text, motion, ignore_case=False):
            for prop in MOTION_PROPS:
                obj = jsx_prop_object(tag, prop)
                for key in top_keys(obj) if obj else ():
                    if _is_layout(_kebab(key)):
                        yield _find(path, line_of(text, tag.start), f"{tag.name} {prop} {key}")
    for tag in _all_tags(text):
        for cls in tag.classes():
            m = TW_TRANSITION.search(cls)
            if m and any(_is_layout(p) for p in re.split(r"[,_]", m.group(1))):
                yield _find(path, line_of(text, tag.start), f"class {m.group(0)}")


def measure(page, run):
    seen = set()
    found = probelib.explore(page, run)
    yield from probelib.risky_findings(LINE, run, found)
    for e, when in probelib.motions(found):
        layout = [p for p in probelib.props_of(e) if _is_layout(p)]
        if not layout or (e["element"], tuple(layout)) in seen:
            continue
        seen.add((e["element"], tuple(layout)))
        yield Finding(LINE, FAIL, {"page": run.label, "element": f"{e['element']} {when}"},
                      f"{', '.join(layout)} {e['duration']:g}ms", LIMIT)
