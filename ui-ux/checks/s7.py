"""Line S7: numbers align right, under a header that aligns right.

The scan reads the tables in pages and components. A column is a number column
when two or more of its body cells hold a number written out (1,204.50, -12,
$8, 40%) and none holds other words. Each of its cells must align right, and so
must its header: an align="right", a style with text-align right or end, a
class a style sheet in the project aligns right or end, a framework class
(text-right, text-end, has-text-right), or a rule for that column
(td:nth-child(3), td:last-child, td:not(:first-child), td:nth-child(n+2), or
every td), or its row, row group or table aligns right. A JSX style
({{ textAlign: 'right' }}) counts. A cell whose words come from
code ({row.total}) is not read, and a table with merged cells is left out. A
column whose header names an ID, a year, a code or a phone number is left out,
and so is a version (1.2.3).
With no row of th cells, the first row is the header.
"""
from __future__ import annotations

import re

from markup import MARKUP_FILES, STYLE_FILES, blank_comments, elements, ext, line_of, words
from scanlib import css_rules, house_result
from uiux_core import FAIL, Finding

LINE = "S7"
HOUSE = house_result(LINE)
LIMIT = "numbers and their header align right"
FRAMEWORK = {"text-right", "text-end", "has-text-right", "align-right", "right-aligned", "text-md-right", "text-md-end"}
NUMBER = re.compile(r"^[-+−(]?\s*[$€£¥]?\s*\d[\d,.\s]*%?\)?$")
VERSION = re.compile(r"\d\.\d+\.\d")
RIGHT = re.compile(r"text-align\s*:\s*(?:right|end)\b|textAlign\s*:\s*[\"'](?:right|end)[\"']", re.I)
NAMES = re.compile(r"^(?:#|no\.?|id|ids|code|ref|year|zip|zip code|postcode|post code|phone|tel)$|\b(?:id|year|zip|phone|code)$", re.I)


class Rights:
    """What the project's style sheets align right: classes, columns, or every cell."""

    def __init__(self):
        self.classes, self.columns, self.last, self.every = set(FRAMEWORK), set(), False, False
        self.from_col = None   # td:not(:first-child) or td:nth-child(n+2): every column from this one

    def read(self, path: str, text: str):
        for rule in css_rules(path, text):
            if rule.is_at or (rule.get("text-align") or "").strip().lower() not in ("right", "end"):
                continue
            for one in rule.selector.split(","):
                last = re.split(r"[\s>+~]+", one.strip())[-1]
                self.classes.update(re.findall(r"\.([\w-]+)", last))
                if re.match(r"^(?:table|thead|tbody|tr)$", last):
                    self.every = True   # the cells take it from their row or table
                if re.match(r"^(td|th)\b", last):
                    nth = re.search(r":nth-(?:child|of-type)\(\s*(\d+)\s*\)", last)
                    rest = re.search(r":nth-(?:child|of-type)\(\s*n\s*\+\s*(\d+)\s*\)", last)
                    if rest:
                        self.from_col = min(self.from_col or 99, int(rest.group(1)))
                    elif ":not(:first-child)" in last:
                        self.from_col = min(self.from_col or 99, 2)
                    elif nth:
                        self.columns.add(int(nth.group(1)))
                    elif ":last-child" in last or ":last-of-type" in last:
                        self.last = True
                    elif re.fullmatch(r"(td|th)", last):
                        self.every = True

    def right(self, tags, column: int, width: int) -> bool:
        """Whether a cell aligns right: tags are the cell, then its row, its row group and its table."""
        for tag in tags:
            if tag is None:
                continue
            if (tag.attr("align") or "").strip().lower() == "right" or RIGHT.search(tag.attr("style") or ""):
                return True
            if set(tag.classes().split()) & self.classes:
                return True
        return self.every or column in self.columns or (self.last and column == width) \
            or (self.from_col is not None and column >= self.from_col)


def _rows(text: str, table):
    """Each row of a table: its cells (with offsets in the file), each carrying .up, the tags it
    takes alignment from (itself, its row, its row group, its table)."""
    base = table.inner_start
    groups = list(elements(table.inner, ["thead", "tbody", "tfoot"]))
    for row in elements(table.inner, ["tr"]):
        group = next((g.tag for g in groups if g.inner_start <= row.tag.start <= g.inner_start + len(g.inner)), None)
        cells = []
        for cell in elements(row.inner, ["th", "td"]):
            cell.tag.start += base + row.inner_start
            cell.up = (cell.tag, row.tag, group, table.tag)
            cells.append(cell)
        yield cells


def scan_project(files):
    rights = Rights()
    pages = []
    for path, text in files:
        e = ext(path)
        if e in STYLE_FILES:
            rights.read(path, blank_comments(path, text))
        if e in MARKUP_FILES:
            pages.append((path, blank_comments(path, text)))
    for path, text in pages:
        for table in elements(text, ["table"]):
            if re.search(r"\b(?:colspan|rowspan|colSpan|rowSpan)\s*=", table.inner):
                continue
            rows = [r for r in _rows(text, table) if r]
            head = next((r for r in rows if all(c.tag.name == "th" for c in r)), None)
            if head is None and len(rows) >= 3:   # no th row: the first row is the header
                head = rows[0]
            body = [r for r in rows if r is not head and any(c.tag.name == "td" for c in r)]
            width = max((len(r) for r in rows), default=0)
            for col in range(1, width + 1):
                cells = [r[col - 1] for r in body if len(r) >= col]
                said = [(c, words(c.inner)) for c in cells if not re.search(r"\{", c.inner)]
                said = [(c, w) for c, w in said if w]
                if len(said) < 2 or not all(NUMBER.match(w) and not VERSION.search(w) for _, w in said):
                    continue
                th = head[col - 1] if head and len(head) >= col else None
                name = (words(th.inner) if th else "") or f"column {col}"
                if th and NAMES.search(name):
                    continue   # an ID, a year or a code: a number that is a name
                left = [c for c, _ in said if not rights.right(c.up, col, width)]
                if left:
                    yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, left[0].tag.start)},
                                  f"a number column, {name}, aligns left", LIMIT)
                elif th and not rights.right(th.up, col, width):
                    yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, th.tag.start)},
                                  f"the header of a number column, {name}, aligns left", LIMIT)
