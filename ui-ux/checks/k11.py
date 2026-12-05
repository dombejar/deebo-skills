"""Line K11: no thin weights. About three weights in all. The heavy one is
not for long text.

The scan reads each CSS font-weight a rule sets, each variable read through
(normal is 400, bold 700). A weight under 300 (thin or extra light) is named.
When the project sets more than four weights in all, the place of the fifth
is named: about three, with one to spare. A weight of 700 or more on reading
text is named: a rule whose part (the last part of its selector) is body,
p, article, main or blockquote, or a class whose last word is prose or
article. A heading or a link inside reading text is not reading text.
bolder and lighter are left out, as they depend on the parent. So is an
icon font (a font-family with icon, awesome, glyph or symbol in it, as K10
reads it) and a rule on ::before or ::after: their weights pick glyphs, not text. Inline styles and Tailwind classes are not read.
"""
from __future__ import annotations

import re

from scanlib import ICON_FONT, house_result, style_rules
from uiux_core import FAIL, Finding

LINE = "K11"
HOUSE = house_result(LINE)
THIN = 300
MOST_WEIGHTS = 4
HEAVY = 700
MOST = 12
_READING_TAGS = {"body", "p", "article", "main", "blockquote"}
_READING_WORDS = {"prose", "article"}
_GLYPH = re.compile(r"::?(before|after)\b", re.I)


def reading(compound: str) -> bool:
    """True when a selector's last compound is a block of reading text."""
    tag = re.match(r"[a-zA-Z][\w-]*", compound)
    if tag and tag.group(0).lower() in _READING_TAGS:
        return True
    for cls in re.findall(r"\.([\w-]+)", compound):
        words = [w for w in re.split(r"[-_]+", cls.lower()) if w]
        if words and words[-1] in _READING_WORDS:
            return True
    return False


def weight(value: str):
    v = value.strip().lower()
    if v in ("normal", "regular"):
        return 400
    if v == "bold":
        return 700
    return int(float(v)) if re.fullmatch(r"\d+(\.\d+)?", v) else None


def scan_project(files):
    seen: list[int] = []
    found = 0
    for sr in style_rules(files):
        value = sr.read("font-weight")
        w = weight(value) if value is not None else None
        if w is None or _GLYPH.search(sr.rule.selector) or ICON_FONT.search(sr.read_any("font-family") or ""):
            continue
        part = {"file": sr.path, "line": sr.line_of("font-weight")}
        hits = []
        if w < THIN:
            hits.append((f"font-weight {w}: a thin weight", "no weight under 300"))
        if w not in seen:
            seen.append(w)
            if len(seen) == MOST_WEIGHTS + 1:
                hits.append((f"a fifth weight, {w}: the project sets {', '.join(map(str, sorted(seen)))}",
                             "about three weights"))
        if w >= HEAVY and any(reading(c) for c in sr.last_part()):
            hits.append((f"{sr.rule.selector.strip()[:60]}: font-weight {w} on reading text",
                         "a heavy weight only on short text"))
        for value_text, limit in hits:
            found += 1
            if found > MOST:
                return
            yield Finding(LINE, FAIL, part, value_text, limit)
