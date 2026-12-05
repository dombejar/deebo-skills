"""What the form, word and access checks share: markup tags, the elements they
open, and flat CSS rules, read out of a file's text. Standard library only.

A check imports what it needs: `from markup import tags, elements, ...`.
Every position is an offset into the file's own text, so `line_of` gives the
line a finding names. Comments are blanked with spaces first, and newlines
stay, so line numbers hold.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

STYLE_SHEETS = (".css", ".scss", ".sass", ".less")
MARKUP = (".html", ".htm", ".vue", ".svelte", ".astro")
SCRIPTS = (".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx")
# Files that may hold tags: markup, and JSX in a script.
MARKUP_FILES = MARKUP + (".jsx", ".tsx")
STYLE_FILES = STYLE_SHEETS + MARKUP
ALL_FILES = STYLE_SHEETS + MARKUP + SCRIPTS

# Inputs a person types into. The rest are buttons, boxes or hidden.
NOT_TYPED = {"hidden", "checkbox", "radio", "submit", "button", "reset", "image", "file",
             "range", "color"}


def line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def ext(path: str) -> str:
    low = path.lower()
    dot = low.rfind(".")
    return low[dot:] if dot >= 0 else ""


def _blank(m: re.Match) -> str:
    return re.sub(r"[^\n]", " ", m.group(0))


_CSS_COMMENT = re.compile(r"/\*.*?\*/", re.S)
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.S)
# A // comment in a script: not in a URL (http://), not right after a quote mark.
_LINE_COMMENT = re.compile(r"(?<![:\"'`\\/])//[^\n]*")


_SCRIPT_BLOCK = re.compile(r"(<script\b[^>]*>)(.*?)</script\s*>", re.S | re.I)


def blank_comments(path: str, text: str) -> str:
    """The text with its comments turned to spaces. Newlines stay. A markup
    file's <script> blocks lose their // comments too."""
    e = ext(path)
    text = _CSS_COMMENT.sub(_blank, text)
    if e in MARKUP:
        text = _HTML_COMMENT.sub(_blank, text)
        text = _SCRIPT_BLOCK.sub(lambda m: m.group(1) + _LINE_COMMENT.sub(_blank, m.group(2))
                                 + m.group(0)[len(m.group(1)) + len(m.group(2)):], text)
    if e in SCRIPTS or e in (".scss", ".sass", ".less"):
        text = _LINE_COMMENT.sub(_blank, text)
    return text


def plain_name(*names) -> str:
    """Field names as small words: "birthYear", "dob_year" -> "birth year dob year"."""
    out = " ".join(n for n in names if n)
    out = re.sub(r"([a-z])([A-Z])", r"\1 \2", out)
    return re.sub(r"[_\-\[\].]+", " ", out).lower()


def words(text: str) -> str:
    """Markup text as plain words: tags, {expressions} and entities dropped."""
    text = re.sub(r"<[^>]*>", " ", text)
    text = re.sub(r"\{[^{}]*\}", " ", text)
    text = re.sub(r"&nbsp;|&#160;", " ", text)
    return " ".join(text.split())


# --- tags -------------------------------------------------------------------------

@dataclass
class Tag:
    name: str
    start: int      # offset of `<`
    end: int        # offset just past `>`
    attrs: str      # the text between the name and the closing `>`
    closed: bool    # written as <x ... />

    def pairs(self) -> list:
        """(name, value) of each attribute, read one at a time, so a word inside
        a quoted value is never taken for an attribute. A value is the text inside
        its quotes or braces, or "" when the attribute stands alone (`required`)."""
        if not hasattr(self, "_pairs"):
            self._pairs = _attributes(self.attrs)
        return self._pairs

    def attr(self, *names: str):
        """The value of the first of these attributes that is there, or None.
        A Vue binding (`:name`, `v-bind:name`) counts as the attribute itself."""
        found = {}
        for key, value in self.pairs():
            bare = key[len("v-bind:"):] if key.startswith("v-bind:") else key[1:] if key.startswith(":") else key
            found.setdefault(key, value)
            found.setdefault(bare, value)
        for name in names:
            if name in found:
                return found[name]
        return None

    def has(self, *names: str) -> bool:
        return self.attr(*names) is not None

    def on(self, *names: str) -> bool:
        """Whether one of these attributes is there and not set to false."""
        v = self.attr(*names)
        return v is not None and v.strip().lower() != "false"

    def classes(self) -> str:
        return self.attr("class", "className") or ""


_ATTR_NAME = re.compile(r"[^\s=/>\"'{]+")


def _attributes(s: str) -> list:
    out, i, n = [], 0, len(s)
    while i < n:
        ch = s[i]
        if ch.isspace() or ch == "/":
            i += 1
            continue
        if ch == "{":  # a JSX spread, {...props}
            end = matching(s, i)
            out.append(("{...}", s[i + 1:end]))
            i = end + 1
            continue
        m = _ATTR_NAME.match(s, i)
        if not m:
            i += 1  # a stray quote or `=`
            continue
        key, i = m.group(0), m.end()
        j = i
        while j < n and s[j].isspace():
            j += 1
        if j < n and s[j] == "=":
            j += 1
            while j < n and s[j].isspace():
                j += 1
            value = _value_at(s, j)
            if j < n and s[j] in "\"'`":
                close = s.find(s[j], j + 1)
                i = n if close < 0 else close + 1
            elif j < n and s[j] == "{":
                i = matching(s, j) + 1
            else:
                i = j + len(value)
        else:
            value = ""
        out.append((key, value))
    return out


def _value_at(s: str, i: int) -> str:
    if i >= len(s):
        return ""
    ch = s[i]
    if ch in "\"'`":
        end = s.find(ch, i + 1)
        return s[i + 1:(len(s) if end < 0 else end)]
    if ch == "{":
        return s[i + 1:matching(s, i)]
    m = re.match(r"[^\s>]+", s[i:])
    return m.group(0) if m else ""


def matching(s: str, i: int) -> int:
    """The offset of the bracket that closes the one at s[i], skipping quoted text."""
    pairs = {"{": "}", "(": ")", "[": "]"}
    want = [pairs[s[i]]]
    j = i + 1
    while j < len(s) and want:
        ch = s[j]
        if ch in "\"'`":
            end = s.find(ch, j + 1)
            j = len(s) if end < 0 else end + 1
            continue
        if ch in pairs:
            want.append(pairs[ch])
        elif ch == want[-1]:
            want.pop()
            if not want:
                return j
        j += 1
    return len(s)


def tags(text: str, names):
    """Each start tag with one of these names, as a Tag. A name matches as
    written, so the JSX component `<Input>` is not the tag `<input>`. Braces in
    a JSX attribute may hold `>`: they are skipped."""
    rx = re.compile(r"<(" + "|".join(re.escape(n) for n in names) + r")(?=[\s/>])")
    for m in rx.finditer(text):
        j = m.end()
        while j < len(text) and text[j] != ">":
            ch = text[j]
            if ch == "{":
                j = matching(text, j) + 1
                continue
            if ch in "\"'":
                end = text.find(ch, j + 1)
                j = len(text) if end < 0 else end + 1
                continue
            j += 1
        attrs = text[m.end():j]
        closed = attrs.rstrip().endswith("/")
        yield Tag(m.group(1), m.start(), min(j + 1, len(text)), attrs.rstrip().rstrip("/"), closed)


VOID = {"input", "img", "br", "hr", "meta", "link", "area", "base", "col", "source", "wbr"}


@dataclass
class Element:
    tag: Tag
    inner: str      # the text between the start tag and its end tag
    inner_start: int

    @property
    def text(self) -> str:
        return words(self.inner)


# Elements whose end tag may be left out: a new one of the same name ends the last.
OPTIONAL_END = {"p", "li", "option", "dt", "dd", "tr", "td", "th"}


def elements(text: str, names):
    """Each element with one of these names, with its inner text up to the end
    tag that closes it, in the order the start tags come. Nested elements of the
    same name are matched in one pass. An element never closed runs to the end
    of the file, except one whose end tag may be left out (OPTIONAL_END)."""
    starts = list(tags(text, names))
    ends: dict = {}
    events = [(t.start, 0, t) for t in starts if not (t.closed or t.name in VOID)]
    rx = re.compile(r"</(" + "|".join(re.escape(n) for n in names) + r")\s*>")
    events += [(m.start(), 1, m) for m in rx.finditer(text)]
    open_: dict = {}
    for pos, kind, item in sorted(events, key=lambda e: e[0]):
        if kind == 0:
            stack = open_.setdefault(item.name, [])
            if item.name in OPTIONAL_END and stack:
                ends[id(stack.pop())] = pos
            stack.append(item)
        else:
            stack = open_.get(item.group(1))
            if stack:
                ends[id(stack.pop())] = pos
    for t in starts:
        if t.closed or t.name in VOID:
            yield Element(t, "", t.end)
        else:
            close = ends.get(id(t), len(text))
            yield Element(t, text[t.end:close], t.end)


@dataclass
class Labels:
    """The labels of one file: by the id they name, and the spans they wrap."""
    by_id: dict
    spans: list     # (start, end, words) of each <label> element

    def of(self, tag: Tag):
        """The words of the label for this control, or None when it has none."""
        ident = tag.attr("id")
        if ident and ident in self.by_id:
            return self.by_id[ident]
        for start, end, text in self.spans:
            if start < tag.start < end:
                return text
        return None


def labels(text: str) -> Labels:
    by_id, spans = {}, []
    for el in elements(text, ["label"]):
        target = el.tag.attr("for", "htmlFor")
        if target:
            by_id[target] = el.text
        spans.append((el.tag.start, el.inner_start + len(el.inner), el.text))
    return Labels(by_id, spans)


def inside(text: str, pos: int, names, test) -> bool:
    """Whether an element with one of these names, for which test(tag) holds, wraps pos."""
    return any(el.tag.start < pos < el.inner_start + len(el.inner)
               for el in elements(text, names) if test(el.tag))


def name_of(el: Element) -> str:
    """What a control is called: its aria-label, its title, or its words."""
    label = el.tag.attr("aria-label", "ariaLabel", "title")
    return (label or el.text).strip()


# --- CSS ----------------------------------------------------------------------------

_STYLE_BLOCK = re.compile(r"(<style\b[^>]*>)(.*?)</style\s*>", re.S | re.I)


def css_parts(path: str, text: str):
    """(offset, css) for each piece of CSS in a file: the whole of a style
    sheet, or each <style> block of a markup file."""
    e = ext(path)
    if e in STYLE_SHEETS:
        yield 0, text
    elif e in MARKUP:
        for m in _STYLE_BLOCK.finditer(text):
            yield m.start(2), m.group(2)


@dataclass
class Rule:
    selector: str   # the text before `{`, on one line
    start: int      # offset of the selector in the file
    body: str
    body_start: int

    def decls(self):
        """(property in small letters, value, offset in the file) for each declaration."""
        pos = 0
        for piece in self.body.split(";"):
            if ":" in piece and piece.strip():
                name, _, value = piece.partition(":")
                lead = len(piece) - len(piece.lstrip())
                yield name.strip().lower(), value.strip(), self.body_start + pos + lead
            pos += len(piece) + 1

    def get(self, prop: str):
        out = None
        for p, v, _ in self.decls():
            if p == prop:
                out = v
        return out


_FLAT = re.compile(r"([^{};]*)\{([^{}]*)\}")


def css_rules(path: str, text: str):
    """Each innermost CSS block (no block inside it), as a Rule. A rule inside
    @media is read on its own. `text` has its comments blank already."""
    for offset, css in css_parts(path, text):
        for m in _FLAT.finditer(css):
            raw = m.group(1)
            lead = len(raw) - len(raw.lstrip())
            yield Rule(" ".join(raw.split()), offset + m.start(1) + lead, m.group(2), offset + m.start(2))
