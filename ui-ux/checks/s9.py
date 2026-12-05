"""Line S9: a table has three columns or more. Its toolbar holds five actions at most.

The scan reads the tables in pages and components. A table whose widest row
holds one or two cells is named (a table with role="presentation" is layout,
and left out; so is one whose cells are made by code between them, such as
cols.map; code inside a cell, such as {r.name}, still counts). A table's toolbar is a role="toolbar" part, or a part whose class
names a toolbar or actions, that ends just before the table or starts just
after it. Its actions are the buttons and links in it, not counting those in a
menu or a <details> that folds them away. More than five is named.
"""
from __future__ import annotations

import re

from markup import MARKUP_FILES, blank_comments, elements, line_of
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "S9"
HOUSE = house_result(LINE)
FILES = MARKUP_FILES
LIMIT = "three columns or more; five actions at most in its toolbar"
MOST = 5
NEAR = 400   # how close a toolbar sits to its table, in characters
BAR_CLASS = re.compile(r"(?<![\w-])(?:toolbar|table-toolbar|actions|table-actions|bulk-actions|action-bar)(?![\w-])")
ACTIONS = ["button", "a", "input", "div", "span", "li"]
FOLDED = re.compile(r"<details\b.*?</details\s*>|<menu\b.*?</menu\s*>|<(\w+)\b[^>]*role\s*=\s*[\"']menu[\"'][^>]*>.*?</\1\s*>", re.S)


def _width(table) -> int:
    """The cells in the widest row, or 0 when code between a row's cells makes them ({cols.map(...)}):
    not counted. Code inside a cell ({r.name}) does not change how many cells there are."""
    best = 0
    for row in elements(table.inner, ["tr"]):
        between = re.sub(r"<(th|td)\b.*?</\1\s*>", " ", row.inner, flags=re.S | re.I)   # cells, code in them and all
        if re.search(r"\{", re.sub(r"<[^>]*>", " ", between)):
            return 0   # code between the cells, such as cols.map, makes them
        n = 0
        for cell in elements(row.inner, ["th", "td"]):
            span = cell.tag.attr("colspan", "colSpan")
            n += int(span) if span and span.strip().isdigit() else 1
        best = max(best, n)
    return best


def _actions(inner: str) -> int:
    inner = FOLDED.sub(" ", inner)
    n = 0
    for el in elements(inner, ACTIONS):
        t = el.tag
        if t.name == "button" or (t.name == "a" and t.has("href")) or (t.attr("role") or "") == "button" \
                or (t.name == "input" and (t.attr("type") or "").lower() in ("button", "submit")):
            n += 1
    return n


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    tables = [t for t in elements(text, ["table"]) if (t.tag.attr("role") or "") not in ("presentation", "none")]
    for t in tables:
        w = _width(t)
        if 0 < w < 3:
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, t.tag.start)}, f"a table with {w} columns", LIMIT)
    if not tables:
        return
    for bar in elements(text, ["div", "nav", "section", "header", "ul", "menu", "footer"]):
        tag = bar.tag
        if (tag.attr("role") or "") != "toolbar" and not BAR_CLASS.search(tag.classes()):
            continue
        end = bar.inner_start + len(bar.inner)
        if not any(0 <= t.tag.start - end <= NEAR or 0 <= tag.start - (t.inner_start + len(t.inner)) <= NEAR for t in tables):
            continue
        n = _actions(bar.inner)
        if n > MOST:
            yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, tag.start)}, f"a toolbar with {n} actions", LIMIT)
