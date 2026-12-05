"""What the code-search checks share: reading CSS rules, markup tags and JS
objects out of a file's text, and how hard a line holds. Standard library only.

A check imports what it needs: `from scanlib import css_rules, tags, ...`.
Every position is an offset into the file's own text, so `line_of` gives the
line a finding names. Comments are blanked with spaces first and newlines
stay, so line numbers hold.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from uiux_core import FAIL, WARN, load_lines

STYLE_SHEETS = (".css", ".scss", ".sass", ".less")
MARKUP = (".html", ".htm", ".vue", ".svelte", ".astro")
SCRIPTS = (".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx")
# Files that hold a style sheet, markup with <style> blocks, or both.
STYLE_FILES = STYLE_SHEETS + MARKUP
MARKUP_FILES = MARKUP + (".jsx", ".tsx")
ALL_FILES = STYLE_SHEETS + MARKUP + SCRIPTS


# --- how hard a line holds ----------------------------------------------------

def house_result(line: str) -> str:
    """What a broken line gives when no project file changes it: fail or warn.

    A line fails when its source was checked and its words give a number:
    its `sure` holds C (checked word for word) or R (read in full), holds
    neither E (a part was not checked) nor H (a house line), and its text
    holds a digit. Every other line warns.
    """
    rec = load_lines()[line]
    sure = set(rec["sure"])
    checked = bool(sure & {"C", "R"}) and not sure & {"E", "H"}
    return FAIL if checked and re.search(r"\d", rec["text"]) else WARN


# --- text ---------------------------------------------------------------------

def line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _blank(m: re.Match) -> str:
    return re.sub(r"[^\n]", " ", m.group(0))


_CSS_COMMENT = re.compile(r"/\*.*?\*/", re.S)
_HTML_COMMENT = re.compile(r"<!--.*?-->", re.S)
# A // comment in a script: not inside a URL (http://), not after a quote mark.
_LINE_COMMENT = re.compile(r"(?<![:\"'`\\/])//[^\n]*")


def blank_comments(path: str, text: str) -> str:
    """The text with its comments turned to spaces. Newlines stay."""
    low = path.lower()
    text = _CSS_COMMENT.sub(_blank, text)
    if low.endswith(MARKUP):
        text = _HTML_COMMENT.sub(_blank, text)
    if low.endswith(SCRIPTS) or low.endswith((".scss", ".sass", ".less")):
        text = _LINE_COMMENT.sub(_blank, text)
    return text


def ext(path: str) -> str:
    low = path.lower()
    dot = low.rfind(".")
    return low[dot:] if dot >= 0 else ""


# --- CSS ------------------------------------------------------------------------

_STYLE_BLOCK = re.compile(r"(<style\b[^>]*>)(.*?)</style\s*>", re.S | re.I)


def css_parts(path: str, text: str):
    """(offset, css) for each piece of CSS in a file: the whole of a style
    sheet, or each <style> block of a markup file. Comments already blank."""
    e = ext(path)
    if e in STYLE_SHEETS:
        yield 0, text
    elif e in MARKUP:
        for m in _STYLE_BLOCK.finditer(text):
            yield m.start(2), m.group(2)


@dataclass
class Rule:
    selector: str           # the full selector, with a nested `&` filled in
    prelude: str            # the text before `{`, as written
    start: int              # offset of the prelude in the file
    body: str               # the rule's own declarations; nested blocks blanked
    body_start: int         # offset of the body in the file
    at_rules: list = field(default_factory=list)   # the @media / @supports ... around it, outer first
    is_at: bool = False     # an @ block itself (@media, @keyframes, @font-face ...)

    def decls(self):
        """(property in small letters, value, offset in the file) for each declaration."""
        pos = 0
        for piece in self.body.split(";"):
            if ":" in piece and piece.strip():
                name, _, value = piece.partition(":")
                prop = name.strip().lower()
                if re.fullmatch(r"-?[a-z][a-z0-9-]*|--[\w-]+", prop):
                    lead = len(piece) - len(piece.lstrip())
                    yield prop, value.strip().removesuffix("!important").strip(), self.body_start + pos + lead
            pos += len(piece) + 1

    def get(self, prop: str):
        """The last value set for a property, or None."""
        out = None
        for p, v, _ in self.decls():
            if p == prop:
                out = v
        return out

    def inside(self, pattern: str) -> bool:
        return any(re.search(pattern, a, re.I) for a in self.at_rules)


MAX_PARTS = 64   # a nested selector list joins at most this many parts


def _join(parent: str, child: str) -> str:
    """A nested selector in full. Comma lists multiply as they nest, so past
    MAX_PARTS parts the rest are left out: real CSS never comes near it."""
    if not parent:
        return child
    outs = []
    for c in child.split(","):
        c = c.strip()
        for p in parent.split(","):
            p = p.strip()
            outs.append(c.replace("&", p) if "&" in c else f"{p} {c}")
            if len(outs) >= MAX_PARTS:
                return ", ".join(outs)
    return ", ".join(outs)


def css_rules(path: str, text: str):
    """Every block of CSS in the file, as a Rule, in order. `text` is the
    file's text with comments already blank."""
    for offset, css in css_parts(path, text):
        yield from _rules(css, offset)


MAX_DEPTH = 32


def _rules(css: str, offset: int):
    stack = []    # (prelude, prelude start, open brace, selector, at_rules, children)
    blocks = []
    last = 0
    deep = 0      # braces past MAX_DEPTH: not real CSS, so they make no block
    i, n = 0, len(css)
    while i < n:
        ch = css[i]
        if ch in "\"'":
            end = css.find(ch, i + 1)
            i = n if end < 0 else end + 1
            continue
        if ch == "{" and len(stack) >= MAX_DEPTH:
            deep += 1
        elif ch == "}" and deep:
            deep -= 1
        elif ch == "{":
            raw = css[last:i]
            lead = len(raw) - len(raw.lstrip())
            prelude = " ".join(raw.split())
            parent_sel = next((s[3] for s in reversed(stack) if not s[0].startswith("@")), "")
            ats = [s[0] for s in stack if s[0].startswith("@")]
            is_at = prelude.startswith("@")
            sel = parent_sel if is_at else _join(parent_sel, prelude)
            stack.append((prelude, last + lead, i, sel, ats, []))
            last = i + 1
        elif ch == "}":
            if stack:
                prelude, pstart, open_, sel, ats, kids = stack.pop()
                body = list(css[open_ + 1:i])
                for a, b in kids:
                    for k in range(a - open_ - 1, b - open_):
                        if body[k] != "\n":
                            body[k] = " "
                blocks.append(Rule(sel, prelude, offset + pstart, "".join(body), offset + open_ + 1,
                                   ats, prelude.startswith("@")))
                if stack:
                    stack[-1][5].append((pstart, i))
            last = i + 1
        elif ch == ";":
            last = i + 1
        i += 1
    blocks.sort(key=lambda r: r.start)
    return blocks


def keyframes(rules):
    """name -> [(frame selector such as "from" or "0%", Rule)] for each @keyframes."""
    out: dict[str, list] = {}
    for r in rules:
        m = re.match(r"@(?:-[a-z]+-)?keyframes\s+([\w-]+)", r.prelude, re.I)
        if m:
            out.setdefault(m.group(1), [])
    for r in rules:
        if r.at_rules:
            m = re.match(r"@(?:-[a-z]+-)?keyframes\s+([\w-]+)", r.at_rules[-1], re.I)
            if m and not r.is_at:
                out.setdefault(m.group(1), []).append((r.prelude.lower(), r))
    return out


_TIME = re.compile(r"(?<![\w.-])(-?\d*\.?\d+)(ms|s)\b", re.I)


def times_ms(value: str) -> list[float]:
    """Each time in a value, in ms: "opacity 200ms, transform .3s" -> [200, 300]."""
    return [float(v) * (1 if u.lower() == "ms" else 1000) for v, u in _TIME.findall(value)]


def split_list(value: str) -> list[str]:
    """A comma list, not split inside brackets: cubic-bezier(a, b, c, d) stays whole."""
    out, depth, cur = [], 0, ""
    for ch in value:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == "," and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


def _words(seg: str) -> list[str]:
    """The words of one part of a list. A function such as cubic-bezier(0.4, 0, 0.2, 1)
    stays one word."""
    glued = re.sub(r"\([^()]*\)", lambda m: re.sub(r"\s+", "", m.group(0)), seg)
    return _TIME.sub(" ", glued).split()


def transitions(rule: Rule):
    """(property, duration ms or None, timing words, offset) for each part of
    a rule's transition. Reads `transition` and the long forms."""
    for prop, value, pos in rule.decls():
        if prop in ("transition", "-webkit-transition"):
            for seg in split_list(value):
                ts = times_ms(seg)
                words = _words(seg)
                name = next((w for w in words if not _is_timing(w)), "all")
                yield name.lower(), (ts[0] if ts else None), " ".join(w for w in words if _is_timing(w)), pos
    props = rule.get("transition-property")
    durs = rule.get("transition-duration")
    if props and durs:
        ds = times_ms(durs) or [0]
        for k, name in enumerate(split_list(props)):
            pos = next(p for q, _, p in rule.decls() if q == "transition-property")
            yield name.lower(), ds[k % len(ds)], rule.get("transition-timing-function") or "", pos


def animations(rule: Rule):
    """(name, duration ms or None, timing words, infinite, offset) for each part of a rule's animation."""
    for prop, value, pos in rule.decls():
        if prop in ("animation", "-webkit-animation"):
            for seg in split_list(value):
                ts = times_ms(seg)
                words = _words(seg)
                timing = [w for w in words if _is_timing(w)]
                rest = [w for w in words if not _is_timing(w) and w.lower() not in _ANIM_WORDS
                        and not re.fullmatch(r"[\d.]+", w)]
                infinite = any(w.lower() == "infinite" for w in words)
                yield (rest[0] if rest else ""), (ts[0] if ts else None), " ".join(timing), infinite, pos
    name = rule.get("animation-name")
    if name:
        ts = times_ms(rule.get("animation-duration") or "")
        pos = next(p for q, _, p in rule.decls() if q == "animation-name")
        inf = "infinite" in (rule.get("animation-iteration-count") or "")
        yield name.split(",")[0].strip(), (ts[0] if ts else None), rule.get("animation-timing-function") or "", inf, pos


_ANIM_WORDS = {"infinite", "alternate", "alternate-reverse", "reverse", "normal", "forwards",
               "backwards", "both", "none", "running", "paused"}


def _is_timing(word: str) -> bool:
    w = word.lower()
    return (w in ("ease", "ease-in", "ease-out", "ease-in-out", "linear", "step-start", "step-end")
            or w.startswith(("cubic-bezier(", "steps(", "linear(", "var(")))


# --- markup tags ----------------------------------------------------------------

@dataclass
class Tag:
    name: str
    start: int      # offset of `<`
    attrs: str      # the text between the name and the closing `>`

    def attr(self, name: str):
        """An attribute's value: the text inside its quotes or braces, "" when
        it stands alone (`fill`), None when it is not there. A Vue binding
        (`:width`, `v-bind:width`) counts as the attribute. HTML names ignore
        case (CLASS is class); an exact match wins, for JSX's className."""
        m = self.attr_map()
        if name in m:
            return m[name]
        low = name.lower()
        return next((v for k, v in m.items() if k.lower() == low), None)

    def attr_map(self) -> dict[str, str]:
        """Each attribute name and its value. Words inside a value are never names."""
        out: dict[str, str] = {}
        s, i, n = self.attrs, 0, len(self.attrs)
        while i < n:
            if s[i].isspace() or s[i] == "/":
                i += 1
                continue
            if s[i] == "{":                       # a JSX spread {...props}
                end = matching(s, i)
                out.setdefault("{...}", s[i + 1:end])
                i = end + 1
                continue
            m = re.match(r"[^\s=>/{\"']+", s[i:])
            if not m:
                i += 1
                continue
            name = re.sub(r"^(?::|v-bind:)", "", m.group(0))
            i += m.end()
            j = i
            while j < n and s[j].isspace():
                j += 1
            if j < n and s[j] == "=":
                j += 1
                while j < n and s[j].isspace():
                    j += 1
                value = _value_at(s, j)
                if j < n and s[j] in "\"'`":
                    end = s.find(s[j], j + 1)
                    i = n if end < 0 else end + 1
                elif j < n and s[j] == "{":
                    i = matching(s, j) + 1
                else:
                    i = j + len(value)
                out.setdefault(name, value)
            else:
                out.setdefault(name, "")
        return out

    def classes(self) -> list[str]:
        v = self.attr("class")
        if v is None:
            v = self.attr("className")
        return re.findall(r"[^\s'\"`{}]+", v or "")


def _value_at(s: str, i: int) -> str:
    if i >= len(s):
        return ""
    ch = s[i]
    if ch in "\"'`":
        end = s.find(ch, i + 1)
        return s[i + 1:(len(s) if end < 0 else end)]
    if ch == "{":
        end = matching(s, i)
        return s[i + 1:end]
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


def tags(text: str, names, ignore_case: bool = True):
    """Each start tag with one of these names, as a Tag. Braces in a JSX
    attribute may hold `>`: they are skipped."""
    flags = re.I if ignore_case else 0
    rx = re.compile(r"<(" + "|".join(re.escape(n) for n in names) + r")(?=[\s/>])", flags)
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
        yield Tag(m.group(1), m.start(), text[m.end():j].rstrip("/"))


def style_attr_decls(value: str) -> dict[str, str]:
    """An inline style="..." as {property: value}."""
    out = {}
    for piece in value.split(";"):
        if ":" in piece:
            k, _, v = piece.partition(":")
            out[k.strip().lower()] = v.strip()
    return out


# --- JS objects -------------------------------------------------------------------

def top_keys(obj: str) -> dict[str, str]:
    """The top-level keys of a JS object's inside text, with their raw values:
    "opacity: 0, transition: { duration: 0.2 }" -> {"opacity": "0", "transition": "{ duration: 0.2 }"}."""
    out, depth, cur = {}, 0, ""
    parts = []
    i = 0
    while i < len(obj):
        ch = obj[i]
        if ch in "\"'`":
            end = obj.find(ch, i + 1)
            end = len(obj) if end < 0 else end
            cur += obj[i:end + 1]
            i = end + 1
            continue
        if ch in "{([":
            depth += 1
        elif ch in "})]":
            depth -= 1
        if ch == "," and depth == 0:
            parts.append(cur)
            cur = ""
        else:
            cur += ch
        i += 1
    parts.append(cur)
    for p in parts:
        k, sep, v = p.partition(":")
        k = k.strip().strip("\"'")
        if sep and re.fullmatch(r"[\w$-]+", k):
            out[k] = v.strip()
        elif re.fullmatch(r"[\w$]+", p.strip()):
            out[p.strip()] = p.strip()   # shorthand { opacity }
    return out


def jsx_prop_object(tag: Tag, name: str):
    """The inside of `name={{ ... }}` on a JSX tag, or None."""
    v = tag.attr(name)
    if v is None:
        return None
    v = v.strip()
    if v.startswith("{") and v.endswith("}"):
        return v[1:-1]
    return v
