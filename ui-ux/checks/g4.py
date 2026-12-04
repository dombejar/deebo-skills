"""Line G4: Counts, prices and timers use fixed-width digits.

Reads style sheets and markup together. A tag whose class or id holds a number
word (price, count, timer, total ...) as a whole piece, split on - _ and
camelCase, needs tabular-nums: in its classes, in its inline style, or in a CSS
rule on its class, its id, or html, body, :root or *. Leaves out plain text,
JS variables, and words like account or country.
"""
from __future__ import annotations

import re

from scanlib import ALL_FILES, MARKUP_FILES, STYLE_FILES, blank_comments, css_rules, ext, house_result, line_of, style_attr_decls, tags
from uiux_core import FAIL, Finding

LINE = "G4"
HOUSE = house_result(LINE)
LIMIT = "use tabular-nums on counts, prices and timers"

WORDS = {"price", "prices", "count", "counter", "countdown", "timer", "clock", "amount", "total",
         "balance", "score", "qty", "quantity", "stat", "stats"}
TAG_RX = re.compile(r"<([a-zA-Z][\w.-]*)")
ROOTS = {"html", "body", ":root", "*"}


def _pieces(name: str) -> list[str]:
    name = re.sub(r"([a-z0-9])([A-Z])", r"\1-\2", name)
    return [p for p in re.split(r"[-_]+", name.lower()) if p]


def _is_number_part(name: str) -> bool:
    ps = _pieces(name)
    return any(p in WORDS for p in ps) or any(a == "badge" and b == "count" for a, b in zip(ps, ps[1:]))


def _fixed_decl(prop: str, value: str) -> bool:
    v = value.lower()
    return (prop == "font-variant-numeric" and "tabular-nums" in v) or \
           (prop == "font-feature-settings" and re.search(r"""["']tnum["']""", v) is not None)


def _covered_by_css(files):
    """(set of class/id selectors, True when a root rule covers everything)."""
    names, everything = set(), False
    for path, text in files:
        if ext(path) not in STYLE_FILES:
            continue
        for rule in css_rules(path, blank_comments(path, text)):
            if rule.is_at or not any(_fixed_decl(p, v) for p, v, _ in rule.decls()):
                continue
            for sel in rule.selector.split(","):
                sel = sel.strip()
                if sel.lower() in ROOTS:
                    everything = True
                names.update(re.findall(r"[.#]([\w-]+)", sel))
    return names, everything


def _tag_names(name_text: str) -> list[str]:
    return TAG_RX.findall(name_text)


def scan_project(files):
    names, everything = _covered_by_css(files)
    if everything:
        return
    for path, text in files:
        if ext(path) not in MARKUP_FILES:
            continue
        text = blank_comments(path, text)
        for tag in tags(text, sorted(set(_tag_names(text)))):
            words = tag.classes()
            tid = tag.attr("id")
            ids = [tid] if tid else []
            hit = [w for w in words + ids if _is_number_part(w)]
            if not hit:
                continue
            if "tabular-nums" in words or any(w in names for w in words + ids):
                continue
            style = tag.attr("style") or ""
            if any(_fixed_decl(p, v) for p, v in style_attr_decls(style).items()):
                continue
            if re.search(r"tabular-nums|tnum", style):
                continue
            cls = "class" if tag.attr("class") is not None or tag.attr("className") is not None else "id"
            if hit[0] in ids and hit[0] not in words:
                cls = "id"
            shown = f'<{tag.name} {cls}="{hit[0]}"> with no tabular-nums'
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, tag.start)}, shown, LIMIT)
