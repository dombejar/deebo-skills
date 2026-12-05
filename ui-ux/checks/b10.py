"""Line B10: the page covers the whole screen, and pads its fixed bars clear of
the notch and the home bar.

Two faults: a viewport meta tag with no `viewport-fit=cover`, and a CSS rule
with `position: fixed` against the top or bottom edge that never uses
`env(safe-area-inset-*)`: not in itself, not in another rule for the same
selector, and not through a variable that holds it.
"""
from __future__ import annotations

from markup import STYLE_FILES, blank_comments, css_rules, ext, line_of, tags
from uiux_core import FAIL, WARN, Finding

LINE = "B10"
# The house rule: sure C, and no number in its words, so a broken B10 warns.
HOUSE = WARN
LIMIT = "viewport-fit=cover, and fixed bars padded by env(safe-area-inset-*)"
FILES = STYLE_FILES

PAGES = (".html", ".htm", ".astro")
ZERO = {"0", "0px", "0rem", "0em"}


def _at_edge(rule) -> bool:
    """Against the top or the bottom edge, but not both: a rule at both is a
    backdrop or a full cover, not a bar."""
    top, bottom = ((rule.get(side) or "").strip() in ZERO for side in ("top", "bottom"))
    inset = (rule.get("inset") or "").split()
    if inset:
        top = top or inset[0] in ZERO
        bottom = bottom or (inset[2] if len(inset) > 2 else inset[0]) in ZERO
    return top != bottom


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    if ext(path) in PAGES:
        for t in tags(text, ["meta"]):
            if (t.attr("name") or "").lower() == "viewport":
                if "viewport-fit=cover" not in (t.attr("content") or "").replace(" ", "").lower():
                    yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, t.start)},
                                  "viewport with no viewport-fit=cover", LIMIT)
    rules = list(css_rules(path, text))
    padded = {r.selector for r in rules if "safe-area-inset" in r.body}
    safe_vars = {p for r in rules for p, v, _ in r.decls() if p.startswith("--") and "safe-area-inset" in v}
    for rule in rules:
        uses_var = any(f"var({v}" in rule.body for v in safe_vars)
        if ((rule.get("position") or "").lower() == "fixed" and _at_edge(rule)
                and rule.selector not in padded and not uses_var):
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, rule.start)},
                          f"{rule.selector}: a fixed bar with no safe-area padding", LIMIT)
