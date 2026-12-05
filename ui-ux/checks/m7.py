"""Line M7: each kind of part has a set height: a dialog 24, a sheet that
blocks the page 16, a menu or a plain sheet 8, a notice 6, a top bar 4, a
button 2, a card 1.

The scan reads each CSS rule for a kind of part this line names, by the last
part of its selector: the tag dialog or button, role=dialog, or a class
whose first word is dialog or modal, drawer, menu, dropdown or popover,
toast, snackbar or notice, topbar or navbar (also app-bar and top-bar),
button or btn, or card. A class is read by its last word when that names a
kind (.card-btn is a button), else by its first word. A class for a piece
of a part (card__title, menu-item, navbar-brand) is not the part. A rule with a hover, focus or pressed state
anywhere in its selector is left out: the line sets the part's resting
height. The part's height is its shadow's longest drop (the y offset), each
variable read through; a ring with no drop is left out. Only the order is
checked, not the heights themselves: a part that drops further than a kind
the line puts above it is named, such as a card above a dialog. A drawer is
taken as a sheet that blocks the page. A class named sheet is left out, as a
scan cannot tell a sheet that blocks the page from a plain one. Inline
styles and Tailwind classes are not read.
"""
from __future__ import annotations

import re

from scanlib import house_result, shadow_layers, style_rules
from uiux_core import FAIL, Finding, number

LINE = "M7"
HOUSE = house_result(LINE)
# (kind, height the line sets), highest first.
KINDS = [("dialog", 24), ("drawer", 16), ("menu", 8), ("notice", 6), ("top bar", 4), ("button", 2), ("card", 1)]
RANK = {k: h for k, h in KINDS}
LIMIT = "dialog 24 > sheet 16 > menu 8 > notice 6 > top bar 4 > button 2 > card 1"
FIRST = {"dialog": "dialog", "modal": "dialog", "drawer": "drawer", "menu": "menu", "dropdown": "menu",
         "popover": "menu", "toast": "notice", "snackbar": "notice", "notice": "notice", "topbar": "top bar",
         "navbar": "top bar", "appbar": "top bar", "button": "button", "btn": "button", "card": "card"}
WHOLE = {"app-bar": "top bar", "top-bar": "top bar", "app_bar": "top bar", "top_bar": "top bar"}
TAGS = {"dialog": "dialog", "button": "button"}
PIECES = {"item", "items", "link", "icon", "label", "title", "header", "body", "footer", "text", "content", "wrap",
          "wrapper", "group", "list", "container", "inner", "image", "img", "media", "divider", "trigger", "toggle",
          "close", "action", "actions", "grid", "row", "col", "section", "subtitle", "caption", "badge", "arrow",
          "brand", "nav", "tab", "tabs", "bar", "field", "input", "logo", "search", "avatar", "toggler", "collapse"}
_STATE = re.compile(r":(hover|focus|focus-visible|focus-within|active|checked)\b", re.I)


def kind_of(compound: str):
    """The kind of part a selector's last compound names, or None."""
    if _STATE.search(compound):
        return None
    tag = re.match(r"[a-zA-Z][\w-]*", compound)
    if tag and tag.group(0).lower() in TAGS:
        return TAGS[tag.group(0).lower()]
    if re.search(r"\[role=['\"]?(alert)?dialog", compound, re.I):
        return "dialog"
    for cls in re.findall(r"\.([\w-]+)", compound):
        if "__" in cls:
            continue
        base = cls.split("--")[0].lower()
        if base in WHOLE:
            return WHOLE[base]
        words = [w for w in re.split(r"[-_]", base) if w]
        if len(words) > 1 and words[-1] in FIRST:
            return FIRST[words[-1]]   # .card-btn is a button in a card
        if words and words[0] in FIRST and not (len(words) > 1 and words[-1] in PIECES):
            return FIRST[words[0]]
    return None


def scan_project(files):
    tallest: dict[str, tuple] = {}   # kind -> (drop, selector, path, line)
    for sr in style_rules(files):
        if _STATE.search(sr.rule.selector):
            continue   # .btn-check:focus + .btn is a focus state too
        kinds = {kind_of(c) for c in sr.last_part()} - {None}
        value = sr.read("box-shadow")
        if len(kinds) != 1 or value is None:
            continue
        drops = [abs(layer.y) for layer in shadow_layers(value) if not layer.inset and layer.y]
        if not drops:
            continue
        kind = kinds.pop()
        if kind not in tallest or max(drops) > tallest[kind][0]:
            tallest[kind] = (max(drops), sr.rule.selector.strip()[:60], sr.path, sr.line_of("box-shadow"))
    for kind, (drop, sel, path, line) in tallest.items():
        above = [(k, tallest[k]) for k, h in KINDS if h > RANK[kind] and k in tallest and tallest[k][0] < drop]
        if above:
            k, (d, s, _, _) = above[0]
            yield Finding(LINE, FAIL, {"file": path, "line": line},
                          f"the {kind} {sel} drops {number(drop)} px, further than the {k} {s} at {number(d)} px",
                          LIMIT)
