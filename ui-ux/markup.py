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
# A // comment in SCSS or Less: not in a URL (http://, url(//cdn...)).
_LINE_COMMENT = re.compile(r"(?<![:\"'`\\/(])//[^\n]*")
_SCRIPT_BLOCK = re.compile(r"(<script\b[^>]*>)(.*?)(</script\s*>)", re.S | re.I)
_STYLE_BLOCK = re.compile(r"(<style\b[^>]*>)(.*?)(</style\s*>)", re.S | re.I)


def _blank_script(text: str, strings: bool = False) -> str:
    """A script with its /* */ and // comments turned to spaces. Quoted text is
    skipped, so "*/*" or "http://" in a string is kept. A ' or " string ends at
    its line's end; a template string may run on. With strings, the text inside
    each string is turned to spaces too, and its quotes stay."""
    out, i, n = list(text), 0, len(text)
    while i < n:
        ch = text[i]
        if ch in "'\"`":
            j = i + 1
            while j < n and text[j] != ch and not (ch != "`" and text[j] == "\n"):
                j += 2 if text[j] == "\\" else 1
            if strings:
                for k in range(i + 1, min(j, n)):
                    if out[k] != "\n":
                        out[k] = " "
            i = j + 1
            continue
        if text.startswith("/*", i):
            end = text.find("*/", i + 2)
            end = n if end < 0 else end + 2
        elif text.startswith("//", i):
            end = text.find("\n", i)
            end = n if end < 0 else end
        else:
            i += 1
            continue
        for k in range(i, end):
            if out[k] != "\n":
                out[k] = " "
        i = end
    return "".join(out)


def _inner(rx, fix, text: str) -> str:
    return rx.sub(lambda m: m.group(1) + fix(m.group(2)) + m.group(3), text)


def blank_comments(path: str, text: str, script_strings: bool = False) -> str:
    """The text with its comments turned to spaces. Newlines stay, so line
    numbers hold. Each kind of file loses its own kind of comment: a script its
    /* */ and //, a style sheet its /* */ (and // in SCSS and Less), markup its
    <!-- -->, and the <style> and <script> blocks inside it theirs. With
    script_strings, the strings inside markup's <script> blocks are blanked too,
    so a tag written in a string is not read as markup."""
    e = ext(path)
    if e in SCRIPTS:
        return _blank_script(text)
    if e in STYLE_SHEETS:
        text = _CSS_COMMENT.sub(_blank, text)
        return text if e == ".css" else _LINE_COMMENT.sub(_blank, text)
    if e in MARKUP:
        text = _HTML_COMMENT.sub(_blank, text)
        text = _inner(_STYLE_BLOCK, lambda s: _CSS_COMMENT.sub(_blank, s), text)
        return _inner(_SCRIPT_BLOCK, lambda b: _blank_script(b, script_strings), text)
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
    return [(key, s[a:b]) for key, _, a, b in attribute_spans(s)]


def attribute_spans(s: str) -> list:
    """(name, name start, value start, value end) of each attribute in a tag's
    attribute text, read as Tag.pairs reads them. The offsets are into s; a
    value is s[value start:value end], and a bare attribute has an empty one."""
    out, i, n = [], 0, len(s)
    while i < n:
        ch = s[i]
        if ch.isspace() or ch == "/":
            i += 1
            continue
        if ch == "{":  # a JSX spread, {...props}
            end = matching(s, i)
            out.append(("{...}", i, i + 1, end))
            i = end + 1
            continue
        m = _ATTR_NAME.match(s, i)
        if not m:
            i += 1  # a stray quote or `=`
            continue
        key, at, i = m.group(0), m.start(), m.end()
        j = i
        while j < n and s[j].isspace():
            j += 1
        if j < n and s[j] == "=":
            j += 1
            while j < n and s[j].isspace():
                j += 1
            value = _value_at(s, j)
            if j < n and s[j] in "\"'`{":
                start = j + 1
                if s[j] == "{":
                    i = matching(s, j) + 1
                else:
                    close = s.find(s[j], j + 1)
                    i = n if close < 0 else close + 1
            else:
                start = j
                i = j + len(value)
            out.append((key, at, start, start + len(value)))
        else:
            out.append((key, at, i, i))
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
    return _tags(text, re.compile(r"<(" + "|".join(re.escape(n) for n in names) + r")(?=[\s/>])"))


def all_tags(text: str):
    """Each start tag of any name, as a Tag."""
    return _tags(text, re.compile(r"<([A-Za-z][\w:.-]*)(?=[\s/>])"))


def _tags(text: str, rx):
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


_CONTAINER = re.compile(r"<(/?)(ul|ol|table|dl|select|tbody|thead)(?=[\s/>])", re.I)


def _nested(text: str, start: int, end: int) -> bool:
    """Whether a list or table opened between start and end is still open at end."""
    depth = 0
    for m in _CONTAINER.finditer(text, start, end):
        depth += -1 if m.group(1) else 1
    return depth > 0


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
            if item.name in OPTIONAL_END and stack and not _nested(text, stack[-1].end, pos):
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
    for el in elements(text, ["label", "Label"]):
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


def css_rules(path: str, text: str):
    """Each CSS rule, as a Rule, in order: a rule, a rule inside @media, and a
    nested rule (CSS nesting, SCSS, Less). An @ block is not a Rule. A rule's body holds only its own declarations:
    the blocks nested in it are blanked. A selector is the text before its `{`,
    as written: a nested `&` is not filled in. `text` has its comments blank already."""
    for offset, css in css_parts(path, text):
        yield from _blocks(css, offset)


def _blocks(css: str, offset: int):
    stack, out, last, i, n = [], [], 0, 0, len(css)
    while i < n:
        ch = css[i]
        if ch in "\"'":
            end = css.find(ch, i + 1)
            i = n if end < 0 else end + 1
            continue
        if ch == "{":
            raw = css[last:i]
            lead = len(raw) - len(raw.lstrip())
            stack.append((" ".join(raw.split()), last + lead, i, []))
            last = i + 1
        elif ch == "}":
            if stack:
                prelude, pstart, open_, kids = stack.pop()
                body = list(css[open_ + 1:i])
                for a, b in kids:
                    for k in range(a - open_ - 1, b - open_):
                        if body[k] != "\n":
                            body[k] = " "
                if not prelude.startswith("@"):
                    out.append(Rule(prelude, offset + pstart, "".join(body), offset + open_ + 1))
                if stack:
                    stack[-1][3].append((pstart, i))
            last = i + 1
        elif ch == ";":
            last = i + 1
        i += 1
    return sorted(out, key=lambda r: r.start)
