"""Line J3: a part does not set its own outer margin. Its parent sets the gap.

The scan reads each CSS rule whose selector is a class alone, such as .card
or .card:hover: a part's own rule, with no parent and no sibling in it. A
margin there that is not zero and not auto (centering) is named. The parent
sets the gap instead, with gap or a rule for its children (.list > .card,
.stack > * + *). A rule that places a part among its siblings
(:first-child, :last-child, :nth-child) is left out, and so is a -1px
hairline overlap, and a full-bleed break-out (calc(50% - 50vw), or
calc(-50vw + 50%)). Any other calc, such as calc(1rem + 2vw), is named. A spacing utility (.mb-4) and a grid's negative margin
(.row) are named too: by the line, the parent sets the gap. Margins in
inline style and Tailwind classes are not read.
"""
from __future__ import annotations

import re

from scanlib import house_result, split_list, style_rules
from uiux_core import FAIL, Finding

LINE = "J3"
HOUSE = house_result(LINE)
MOST = 12
_MARGIN = re.compile(r"margin(-(top|right|bottom|left|block|inline)(-(start|end))?)?")
_OWN = re.compile(r"\.[\w-]+(::?[\w-]+(\([^()]*\))?)*")
_AMONG = re.compile(r":(first|last|nth|only)-", re.I)
_BLEED = re.compile(r"calc\(\s*(50%\s*-\s*50vw|-50vw\s*\+\s*50%)\s*\)", re.I)   # a full-bleed break-out
_LENGTH = re.compile(r"(?<![\w.#-])(-?\d*\.?\d+)(px|rem|em|%|vh|vw)?(?![\w%-])", re.I)


def _gap(value: str) -> bool:
    """True when the margin holds a length that is not zero, not a -1px hairline and not full-bleed."""
    if _BLEED.search(value):
        return False
    for m in _LENGTH.finditer(value):
        n = float(m.group(1))
        if n and not (n == -1 and (m.group(2) or "").lower() == "px"):
            return True
    return False


def scan_project(files):
    found = 0
    for sr in style_rules(files):
        sels = [s.strip() for s in split_list(sr.rule.selector)]
        if not sels or not all(_OWN.fullmatch(s) for s in sels) or any(_AMONG.search(s) for s in sels):
            continue
        for prop in dict.fromkeys(p for p, _, _ in sr.rule.decls() if _MARGIN.fullmatch(p)):
            value = sr.read(prop)
            if value and _gap(value):
                found += 1
                if found > MOST:
                    return
                yield Finding(LINE, FAIL, {"file": sr.path, "line": sr.line_of(prop)},
                              f"{sr.rule.selector.strip()[:60]} sets its own {prop}: {' '.join(value.split())}",
                              "its parent sets the gap")
