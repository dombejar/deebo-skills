"""Line I10: when the device asks for less motion, drop movement and keep fades.

Reads the whole project. Two faults:
- the project moves things (a transition on transform, translate, scale, rotate
  or all; an animation whose @keyframes sets one of them; a JSX motion tag with
  x, y, scale or rotate in initial / animate) and handles reduced motion
  nowhere: one finding at the first moving rule;
- a reduced-motion rule on `*` (or html *, *::before) that sets animation: none,
  transition: none, or a duration of 1 ms or less: it drops the fades too.
Handling is prefers-reduced-motion, useReducedMotion, reducedMotion= / :,
or the Tailwind motion-reduce: / motion-safe: classes.
Leaves out: movement written only in Tailwind classes, and comments.

The page check opens the page as a device that asks for less motion, taps
each part that may open something, and names each motion that still moves
(transform, translate, scale, rotate, or a position property), at load or
after a tap. Fades and colors may stay. A press on the tapped part and an
endless motion (a spinner) are left out. It does not judge whether fades
were kept: the scan does.
"""
from __future__ import annotations

import re

import probelib
from uiux_core import FAIL, Finding
from scanlib import (ALL_FILES, animations, blank_comments, css_rules, house_result, jsx_prop_object,
                     keyframes, line_of, tags, times_ms, top_keys, transitions)

LINE = "I10"
HOUSE = house_result(LINE)
LIMIT = "drop movement under reduced motion, keep fades"

MOVES = {"transform", "-webkit-transform", "translate", "scale", "rotate", "all"}
MOVE_PROPS = {"transform", "translate", "scale", "rotate"}
MOVE_KEYS = {"x", "y", "scale", "rotate"}
HANDLED = re.compile(r"prefers-reduced-motion|useReducedMotion|reducedMotion\s*[=:]|motion-(?:reduce|safe):")
REDUCED = re.compile(r"prefers-reduced-motion(?!\s*:\s*no-preference)", re.I)


def _moving_frames(parsed):
    names = set()
    for _, text, rules in parsed:
        for name, frames in keyframes(rules).items():
            if any(p in MOVE_PROPS for _, fr in frames for p, _, _ in fr.decls()):
                names.add(name)
    return names


def _first_move(parsed, moving):
    for path, text, rules in parsed:
        spots = []
        for r in rules:
            if r.is_at or r.inside(r"keyframes") or r.inside(r"prefers-reduced-motion"):
                continue
            spots += [pos for n, _, _, pos in transitions(r) if n in MOVES]
            spots += [pos for n, _, _, _, pos in animations(r) if n in moving]
        if re.search(r"<(?:motion|m)\.\w+", text):
            names = sorted(set(re.findall(r"<((?:motion|m)\.\w+)", text)))
            for tag in tags(text, names, ignore_case=False):
                for prop in ("animate", "initial"):
                    obj = jsx_prop_object(tag, prop)
                    if obj is not None and MOVE_KEYS & set(top_keys(obj)):
                        spots.append(tag.start)
        if spots:
            return path, text, min(spots)
    return None


def _drops_fades(path, text, rules):
    for r in rules:
        if r.is_at or not r.inside(REDUCED.pattern):
            continue
        sel = next((s.strip() for s in r.selector.split(",")
                    if s.strip().startswith(("*", "html *")) or "*::before" in s), None)
        if sel is None:
            continue
        for prop, value, pos in r.decls():
            off = ((prop in ("animation", "transition") and value.lower() == "none")
                   or (prop in ("animation-duration", "transition-duration")
                       and times_ms(value) and max(times_ms(value)) <= 1))
            if off:
                shown = f"{sel} {prop}: {value} under reduced motion drops fades too"
                yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, pos)}, shown, LIMIT)
                break


def scan_project(files):
    parsed = []
    for path, text in files:
        if path.lower().endswith(ALL_FILES):
            text = blank_comments(path, text)
            parsed.append((path, text, list(css_rules(path, text))))
    for path, text, rules in parsed:
        yield from _drops_fades(path, text, rules)
    if any(HANDLED.search(text) for _, text, _ in parsed):
        return
    spot = _first_move(parsed, _moving_frames(parsed))
    if spot:
        path, text, pos = spot
        yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, pos)},
                      "motion with no prefers-reduced-motion", LIMIT)


POSITION = {"top", "left", "right", "bottom", "inset"}


def measure(page, run):
    page.emulate_media(reduced_motion="reduce")
    seen = set()
    found = probelib.explore(page, run)
    yield from probelib.risky_findings(LINE, run, found)
    for e, when in probelib.motions(found):
        moving = [p for p in probelib.props_of(e) if p in MOVE_PROPS or p in POSITION]
        if not moving or (e["element"], tuple(moving)) in seen:
            continue
        seen.add((e["element"], tuple(moving)))
        yield Finding(LINE, FAIL, {"page": run.label, "element": f"{e['element']} {when}"},
                      f"{', '.join(moving)} {e['duration']:g}ms under reduced motion", LIMIT)
