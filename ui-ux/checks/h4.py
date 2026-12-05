"""Line H4: Every tappable part has a pressed look: about 0.97 size, in 100 to 160 ms.

Reads CSS rules whose selector holds :active and that scale the part
(transform: scale(...) / scale3d(...) or the scale property): the scale must be
0.95 to 0.98 and the transition for transform (on the same selector without
:active, or on the pressed rule) must run 100 to 160 ms (NEAR within 10 ms).
Reads Tailwind active:scale-N classes in markup. Reads each <button> and
role="button" tag in markup and asks for a pressed look.
A CSS module class (className={styles.btn}) counts as `btn`. A :active inside
:not(...) is not a pressed rule.
Leaves out: links, inputs, disabled buttons, a <Button> component (it sets its
own look), scaleX/scaleY, JS-driven press effects, a time held in var(), and
Tailwind duration classes (the time is checked in CSS only).

The page check presses each part a person taps (buttons, role="button",
summary, and parts that open something), holds the press, and slides off
before letting go, so nothing is clicked. It compares the part's look before
and while pressed: no change, or a change with no new size, is no pressed
look. A new size must be 0.95 to 0.98 of the old, and the press motion on
the part must run 100 to 160 ms. When the part keeps its size, the first of its
first 8 inner parts that changes size is read instead. At most 12 parts a
page, within probelib's time budget. A part that is covered, see-through or
off to the side is left out.
"""
from __future__ import annotations

import re
import time

from scanlib import (MARKUP_FILES, house_result, STYLE_FILES, blank_comments, css_rules, line_of,
                     tags, transitions)
import probelib
from uiux_core import FAIL, NEAR, Finding

LINE = "H4"
HOUSE = house_result(LINE)
LIMIT = "scale 0.95 to 0.98, in 100 to 160 ms"
FILES = STYLE_FILES + MARKUP_FILES

SCALE_FN = re.compile(r"scale(?:3d)?\(\s*(-?[\d.]+)(%?)", re.I)
TW_SCALE = re.compile(r"active:scale-(?:\[(-?[\d.]+)\]|(\d+))(?![\w.-])")
BARE_BUTTON = re.compile(r"(?<![\w.#=\-\"'])button(?![\w-])")


def _num(x: float) -> str:
    return f"{x:g}"


def _scale_of(rule):
    """The first number of the scale a rule sets, or None."""
    for prop, value, _ in rule.decls():
        if prop == "transform":
            m = SCALE_FN.search(value)
            if m:
                return float(m.group(1)) / (100 if m.group(2) else 1)
        elif prop == "scale":
            m = re.match(r"(-?[\d.]+)(%?)", value)
            if m:
                return float(m.group(1)) / (100 if m.group(2) else 1)
    return None


NOT = re.compile(r":not\([^)]*\)")


def _pressed(sel: str) -> bool:
    """:active, but not inside :not(...)."""
    return ":active" in NOT.sub("", sel)


def _norm(sel: str) -> str:
    """One selector with its pseudo-classes taken out (:active, :hover,
    :not(...)), so `.card .btn:not(:disabled):active` reads `.card .btn`.
    Pseudo-elements (::after) stay."""
    sel = NOT.sub("", sel)
    sel = re.sub(r"(?<!:):[\w-]+(?:\([^)]*\))?", "", sel)
    return " ".join(sel.split())


def _bases(sel: str) -> list[str]:
    """Where a pressed part's transition may sit: the whole selector without
    pseudo-classes, and its last compound alone (`.card .btn` and `.btn`)."""
    out = []
    for part in sel.split(","):
        whole = _norm(part)
        out += [whole, re.split(r"[\s>+~]+", whole)[-1]]
    return [b for b in dict.fromkeys(out) if b]


def scan_project(files):
    sheets = []   # (path, text)
    markup = []
    for path, text in sorted(files):
        text = blank_comments(path, text)
        low = path.lower()
        if low.endswith(STYLE_FILES):
            sheets.append((path, text))
        if low.endswith(MARKUP_FILES):
            markup.append((path, text))

    rules = []
    for path, text in sheets:
        for r in css_rules(path, text):
            if not r.is_at and not any("keyframes" in a.lower() for a in r.at_rules):
                rules.append((path, text, r))

    pressed = [(p, t, r) for p, t, r in rules if _pressed(r.selector) and _scale_of(r) is not None]
    # Each plain rule by each part of its selector list, so a shared rule
    # (.btn, .chip { transition: ... }) is found once per part.
    by_part: dict[str, list] = {}
    for _, _, b in rules:
        if not _pressed(b.selector):
            for s in b.selector.split(","):
                by_part.setdefault(_norm(s), []).append(b)

    seen = set()
    for path, text, r in pressed:
        n = line_of(text, r.start)
        sel = " ".join(r.selector.split())
        scale = _scale_of(r)
        if not 0.95 <= scale <= 0.98 and (sel, "scale") not in seen:
            seen.add((sel, "scale"))
            yield Finding(LINE, FAIL, {"file": path, "line": n}, f"{sel} scale({_num(scale)})", LIMIT)
        base = _norm(r.selector)
        group = [r] + [b for s in _bases(r.selector) for b in by_part.get(s, [])]
        named = [d for g in group for name, d, _, _ in transitions(g)
                 if name in ("transform", "all", "scale")]
        times = [d for d in named if d is not None]
        if (base, "time") in seen:
            continue
        seen.add((base, "time"))
        if named and not times:
            continue   # a time held in var(--x): cannot tell
        if not times:
            yield Finding(LINE, FAIL, {"file": path, "line": n}, f"{sel} scale with no transition", LIMIT)
            continue
        d = times[-1]
        if 100 <= d <= 160:
            continue
        near = 90 <= d <= 170
        yield Finding(LINE, NEAR if near else FAIL, {"file": path, "line": n},
                      f"{base} transition transform {_num(d)}ms", LIMIT)

    for path, text in markup:
        for m in TW_SCALE.finditer(text):
            v = float(m.group(1)) if m.group(1) else int(m.group(2)) / 100
            if not 0.95 <= v <= 0.98:
                shown = m.group(0)
                yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, m.start())},
                              f"{shown} scale({_num(v)})", LIMIT)

    selectors = [r.selector for _, _, r in pressed]
    for path, text in markup:
        for tag in tags(text, sorted(set(re.findall(r"<([A-Za-z][\w-]*)", text)))):
            # <button> or <BUTTON>; a <Button> component sets its own look.
            is_button = tag.name.lower() == "button" and tag.name != "Button"
            role = (tag.attr("role") or "").strip("'\" ").lower() == "button"
            if not (is_button or role) or tag.attr("disabled") is not None:
                continue
            # A CSS module class (styles.btn) is the class after the last dot.
            classes = [c.rpartition(".")[2] if re.fullmatch(r"[A-Za-z_$][\w$]*(?:\.[\w-]+)+", c) else c
                       for c in tag.classes()]
            covered = any(c.startswith("active:scale-") for c in classes)
            for sel in selectors:
                if is_button and BARE_BUTTON.search(sel):
                    covered = True
                if role and re.search(r"\[role=[\"']?button[\"']?\]", sel):
                    covered = True
                if any(re.search(r"\." + re.escape(c) + r"(?![\w-])", sel) for c in classes):
                    covered = True
            if not covered:
                cls = tag.attr("class") if tag.attr("class") is not None else tag.attr("className")
                shown = f'<{tag.name}' + (f' class="{" ".join(cls.split())}"' if cls else "") + ">"
                yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, tag.start)},
                              f"{shown} with no pressed look"[:110], LIMIT)


def measure(page, run):
    probelib.block_writes(page)
    probelib.start(page)
    began = time.monotonic()
    skipped = {"risky": []}
    for n, part in enumerate(probelib.parts(page), 1):
        if time.monotonic() - began > probelib.BUDGET_S:
            break
        risky = probelib.risky_part(page, part["key"])
        if risky:
            skipped["risky"].append(risky)
            continue
        got = probelib.press(page, part["key"], n)
        if got is None:
            continue
        before, during = got
        where = {"page": run.label, "element": part["name"]}
        ratio = round(probelib.scale_of(during) / (probelib.scale_of(before) or 1), 3)
        if ratio == 1:
            ratio = probelib.kid_ratio(before, during)   # .btn:active span { scale } shrinks a child
        if ratio == 1:
            what = "with no pressed look" if before == during else "pressed with no change of size"
            yield Finding(LINE, FAIL, where, what, LIMIT)
            continue
        if not 0.95 <= ratio <= 0.98:
            yield Finding(LINE, FAIL, where, f"pressed at scale {_num(ratio)}", LIMIT)
        moves = [e for e in probelib.timed(probelib.log(page, n))
                 if e["inside"] == part["key"] and {"transform", "scale"} & set(probelib.props_of(e))]
        if not moves:
            yield Finding(LINE, FAIL, where, f"pressed at scale {_num(ratio)} at once, with no motion", LIMIT)
            continue
        d = max(e["duration"] for e in moves)
        if not 100 <= d <= 160:
            yield Finding(LINE, NEAR if 90 <= d <= 170 else FAIL, where, f"press motion {_num(d)}ms", LIMIT)
    yield from probelib.risky_findings(LINE, run, skipped)
