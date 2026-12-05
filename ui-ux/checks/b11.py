"""Line B11: the app shell is `100dvh`, with `100vh` only as a fallback. Full
width is `100%`, never `100vw`.

Faults: any `100vw`; a `100vh` with no `100dvh` for the same selector and
property in any block of the file (a style sheet or <style> block), or with
no `100dvh` on its own line (inline styles and scripts); and the Tailwind classes
`w-screen`, `h-screen`, `min-h-screen` and `max-h-screen`.

In markup and JSX, only CSS, style attributes, class lists and script code
are read. Page text and other attributes (alt, title) are not, so "never
100vw" written in a <p> is no fault.
"""
from __future__ import annotations

import re
from bisect import bisect_right

from markup import ALL_FILES, MARKUP, STYLE_SHEETS, _SCRIPT_BLOCK, _STYLE_BLOCK, all_tags, attribute_spans, blank_comments, css_rules, ext
from uiux_core import FAIL, Finding

LINE = "B11"
# The house rule: sure R, and a number in its words, so a broken B11 fails.
HOUSE = FAIL
LIMIT = "100dvh, with 100vh only as a fallback; 100% for full width, never 100vw"
FILES = ALL_FILES

VH = re.compile(r"(?<![\w.-])100vh\b")
VW = re.compile(r"(?<![\w.-])100vw\b")
PROP = re.compile(r"([\w-]+)['\"]?\s*:\s*['\"]?[^;,'\"\n]*$")
TAILWIND = re.compile(r"(?<![\w-])(w-screen|h-screen|min-h-screen|max-h-screen)(?![\w-])")
# Attributes that hold a class list or a style, as written in HTML, JSX, Vue, Svelte and Angular.
READ = re.compile(r"(?:v-bind)?:?(?:class|className|style|sx|tw)|\[(?:class|style|ngClass|ngStyle)(?:\.[\w-]+)?\]|ngClass|ngStyle",
                  re.I)
# Text between two tags in JSX: no code marks in it.
JSX_TEXT = re.compile(r"[^<{;=\"'`]*")


def _keep(view: list, text: str, a: int, b: int):
    view[a:b] = text[a:b]


def code_view(path: str, text: str) -> str:
    """The text with only the parts B11 reads left; the rest turned to spaces,
    newlines kept. A style sheet or script file is read whole. Markup keeps its
    <style> and <script> blocks; markup and JSX keep class and style attributes.
    JSX also keeps its code, but not the text between its tags."""
    e = ext(path)
    jsx = e in (".jsx", ".tsx")
    if e not in MARKUP and not jsx:
        return text
    view = list(text) if jsx else [c if c == "\n" else " " for c in text]
    if not jsx:
        for rx in (_STYLE_BLOCK, _SCRIPT_BLOCK):
            for m in rx.finditer(text):
                _keep(view, text, m.start(2), m.end(2))
    ends = []
    for tag in all_tags(text):
        base = tag.start + 1 + len(tag.name)
        if jsx:
            for k in range(tag.start, tag.end):
                if view[k] != "\n":
                    view[k] = " "
        for key, at, a, b in attribute_spans(tag.attrs):
            if key.lower().startswith("class:"):  # Svelte class:h-screen={x}
                _keep(view, text, base + at, base + b)
            elif READ.fullmatch(key):
                _keep(view, text, base + a, base + b)
        ends.append(tag.end)
    if jsx:
        ends += [m.end() for m in re.finditer(r"</[\w:.-]*\s*>", text)]
        for end in ends:
            gap = JSX_TEXT.match(text, end)
            nxt = gap.end()
            if nxt < len(text) and text[nxt] in "<{" or nxt == len(text):
                for k in range(end, nxt):
                    if view[k] != "\n":
                        view[k] = " "
    return "".join(view)


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    view = code_view(path, text)
    # The offset of each newline, so a line number is a bisect, not a count from the top.
    lines = [-1] + [i for i, ch in enumerate(text) if ch == "\n"] + [len(text)]
    covered = []
    rules = list(css_rules(path, text))
    # A 100dvh for the same selector and property anywhere in the file, as in @supports.
    dvh = {(r.selector, p) for r in rules for p, v, _ in r.decls() if "100dvh" in v}
    for rule in rules:
        covered.append((rule.body_start, rule.body_start + len(rule.body)))
        for prop, value, pos in rule.decls():
            if VW.search(value) or (VH.search(value) and (rule.selector, prop) not in dvh):
                yield Finding(LINE, FAIL, {"file": path, "line": bisect_right(lines, pos)}, f"{prop}: {value}", LIMIT)
    covered.sort()
    starts = [a for a, _ in covered]
    dvh_lines = {bisect_right(lines, m.start()) for m in re.finditer("100dvh", view)}
    for rx in (VW, VH):
        for m in rx.finditer(view):
            k = bisect_right(starts, m.start()) - 1
            if k >= 0 and m.start() < covered[k][1]:
                continue
            row = bisect_right(lines, m.start())
            if rx is VH and row in dvh_lines:
                continue
            start = lines[row - 1] + 1
            prop = PROP.search(view[max(start, m.start() - 80):m.start()])
            shown = f"{prop.group(1)}: {m.group(0)}" if prop else m.group(0)
            yield Finding(LINE, FAIL, {"file": path, "line": row}, shown, LIMIT)
    if ext(path) not in STYLE_SHEETS:
        for m in TAILWIND.finditer(view):
            yield Finding(LINE, FAIL, {"file": path, "line": bisect_right(lines, m.start())},
                          f"class {m.group(1)}", LIMIT)
