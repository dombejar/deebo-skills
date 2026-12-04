"""Line B10: the page covers the whole screen, and pads its fixed bars clear of
the notch and the home bar.

Two faults: a viewport meta tag with no `viewport-fit=cover`, and a CSS rule
with `position: fixed` against the top or bottom edge that never uses
`env(safe-area-inset-*)`.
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
    if any((rule.get(side) or "").strip() in ZERO for side in ("top", "bottom")):
        return True
    return (rule.get("inset") or "").split()[:1] in (["0"], ["0px"])


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    if ext(path) in PAGES:
        for t in tags(text, ["meta"]):
            if (t.attr("name") or "").lower() == "viewport":
                if "viewport-fit=cover" not in (t.attr("content") or "").replace(" ", "").lower():
                    yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, t.start)},
                                  "viewport with no viewport-fit=cover", LIMIT)
    for rule in css_rules(path, text):
        if (rule.get("position") or "").lower() == "fixed" and _at_edge(rule) and "safe-area-inset" not in rule.body:
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, rule.start)},
                          f"{rule.selector}: a fixed bar with no safe-area padding", LIMIT)
