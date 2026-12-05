"""What the code-search checks share: reading CSS rules, markup tags and JS
objects out of a file's text, and how hard a line holds. Standard library only.

A check imports what it needs: `from scanlib import css_rules, tags, ...`.
Every position is an offset into the file's own text, so `line_of` gives the
line a finding names. Comments are blanked with spaces first and newlines
stay, so line numbers hold.
"""
from __future__ import annotations

import bisect
import colorsys
import re
from dataclasses import dataclass, field

from uiux_core import FAIL, WARN, design_path, load_lines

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
    holds a digit. Every other line warns. Every line of groups J (space)
    and K (type) warns, by the owner's ruling of 12/4, and so do L2, L17, R2
    and R3, by the same day's ruling; a project file can still move any of
    them to fail.
    """
    rec = load_lines()[line]
    if rec["group"] in ("J", "K"):   # J and K warn by default: the owner's ruling, 12/4
        return WARN
    if line in ("L2", "L17", "R2", "R3"):   # these warn by default: the owner's ruling, 12/4
        return WARN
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


# --- values that come from the design file (ticket 186) -------------------------
#
# T9, J1, J2, N2, L15 and L1 read every value a project types: in CSS rules,
# <style> blocks, style="..." attributes, JSX and Vue style objects, SVG fill and
# stroke attributes, and Tailwind classes. A CSS variable is read through to its
# definitions, and a raw value is named where it is typed. A definition no rule
# uses is not read. The design file is never read as code.


# Which scale or set of the design file a property's value comes from.
_KINDS = (
    ("space", re.compile(r"(scroll-)?(margin|padding)(-(top|right|bottom|left|block|inline)(-(start|end))?)?"
                         r"|((row|column|grid(-row|-column)?)-)?gap")),
    ("position", re.compile(r"top|right|bottom|left|inset(-(block|inline)(-(start|end))?)?")),
    ("text", re.compile(r"font-size")),
    ("radius", re.compile(r"border(-(top|bottom)-(left|right)|-(start|end)-(start|end))?-radius")),
    ("shadow", re.compile(r"box-shadow|text-shadow")),
    ("motion", re.compile(r"(-webkit-)?(transition|animation)(-duration|-delay)?")),
    ("z", re.compile(r"z-index")),
)
# The properties whose value may hold a color. A font or an animation name is never read as one.
_COLOR_PROPS = re.compile(
    r"color|background(-color|-image)?|border(-(top|right|bottom|left|block|inline)(-(start|end))?)?(-color)?"
    r"|outline(-color)?|box-shadow|text-shadow|fill|stroke|caret-color|accent-color|column-rule(-color)?"
    r"|text-decoration(-color)?|text-emphasis(-color)?|-webkit-text-(fill|stroke)-color|stop-color|flood-color"
    r"|lighting-color|scrollbar-color|filter|backdrop-filter|-webkit-tap-highlight-color|-webkit-text-stroke(-color)?")
NAMED_COLORS = frozenset("""aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond blue
blueviolet brown burlywood cadetblue chartreuse chocolate coral cornflowerblue cornsilk crimson cyan darkblue
darkcyan darkgoldenrod darkgray darkgreen darkgrey darkkhaki darkmagenta darkolivegreen darkorange darkorchid
darkred darksalmon darkseagreen darkslateblue darkslategray darkslategrey darkturquoise darkviolet deeppink
deepskyblue dimgray dimgrey dodgerblue firebrick floralwhite forestgreen fuchsia gainsboro ghostwhite gold
goldenrod gray green greenyellow grey honeydew hotpink indianred indigo ivory khaki lavender lavenderblush
lawngreen lemonchiffon lightblue lightcoral lightcyan lightgoldenrodyellow lightgray lightgreen lightgrey
lightpink lightsalmon lightseagreen lightskyblue lightslategray lightslategrey lightsteelblue lightyellow lime
limegreen linen magenta maroon mediumaquamarine mediumblue mediumorchid mediumpurple mediumseagreen
mediumslateblue mediumspringgreen mediumturquoise mediumvioletred midnightblue mintcream mistyrose moccasin
navajowhite navy oldlace olive olivedrab orange orangered orchid palegoldenrod palegreen paleturquoise
palevioletred papayawhip peachpuff peru pink plum powderblue purple rebeccapurple red rosybrown royalblue
saddlebrown salmon sandybrown seagreen seashell sienna silver skyblue slateblue slategray slategrey snow
springgreen steelblue tan teal thistle tomato turquoise violet wheat white whitesmoke yellow yellowgreen""".split())
BLACK, WHITE = "#000000ff", "#ffffffff"
PILL = 999   # a radius this big or bigger is a pill or a circle, not a step


def value_kind(prop: str):
    """space, position, text, radius, shadow, motion or z: what the property's value is. None for any other."""
    return next((name for name, rx in _KINDS if rx.fullmatch(prop)), None)


def holds_color(prop: str) -> bool:
    return bool(_COLOR_PROPS.fullmatch(prop))


_HEX = re.compile(r"(?<![\w&-])#([0-9a-fA-F]{3,8})(?![\w-])")
_COLOR_FN = re.compile(r"(?<![\w-])(rgba?|hsla?|hwb|lab|lch|oklab|oklch|color)\(", re.I)
_WORD = re.compile(r"(?<![\w#-])([a-zA-Z]+)(?![\w(-])")


def _channel(word: str, top: float) -> float:
    return float(word[:-1]) * top / 100 if word.endswith("%") else float(word)


def _hue(word: str) -> float:
    m = re.fullmatch(r"(-?\d*\.?\d+)(deg|turn|rad|grad)?", word)
    if not m:
        raise ValueError(word)
    v = float(m.group(1))
    return {"turn": 360, "rad": 180 / 3.141592653589793, "grad": 0.9}.get(m.group(2), 1) * v


def _pure(fn: str, words: list):
    """BLACK or WHITE when an opaque lab(), lch(), oklab(), oklch() or hwb() is pure black
    or pure white; else None."""
    words, alpha = (words[:3], words[3]) if len(words) == 4 else (words, "1")
    if len(words) != 3 or _channel(alpha, 1) < 1:
        return None
    if fn in ("lab", "lch", "oklab", "oklch"):
        top = 100 if fn in ("lab", "lch") else 1
        light = _channel(words[0], top)
        flat = all(abs(_channel(w, 1)) < 1e-6 for w in (words[1:] if fn.endswith("ab") else words[1:2]))
        if flat and light <= 0:
            return BLACK
        if flat and light >= top:
            return WHITE
        return None
    if fn == "hwb":
        white, black = _channel(words[1], 1), _channel(words[2], 1)
        return BLACK if black >= 1 and white <= 0 else WHITE if white >= 1 and black <= 0 else None
    return None


def canon_color(text: str):
    """One color in one written form: "#rrggbbaa" for hex, rgb, hsl and black or white; the
    lower-case text for any other. None when it is not a color."""
    t = text.strip().lower()
    m = re.fullmatch(r"#([0-9a-f]{3,8})", t)
    if m:
        h = m.group(1)
        if len(h) in (3, 4):
            h = "".join(c * 2 for c in h)
        if len(h) not in (6, 8):
            return None
        return "#" + (h if len(h) == 8 else h + "ff")
    m = re.fullmatch(r"(rgba?|hsla?)\((.*)\)", t, re.S)
    if m:
        words = [w for w in re.split(r"[\s,/]+", m.group(2).strip()) if w]
        try:
            if len(words) not in (3, 4):
                raise ValueError
            alpha = _channel(words[3], 1) if len(words) == 4 else 1.0
            if m.group(1).startswith("rgb"):
                rgb = [_channel(w, 255) for w in words[:3]]
            else:
                hue = _hue(words[0]) / 360
                sat, light = _channel(words[1], 1), _channel(words[2], 1)
                rgb = [c * 255 for c in colorsys.hls_to_rgb(hue % 1, light, sat)]
        except ValueError:
            return t
        rgb = [max(0, min(255, round(c))) for c in rgb]
        return "#%02x%02x%02x%02x" % (*rgb, max(0, min(255, round(alpha * 255))))
    m = re.fullmatch(r"(lab|lch|oklab|oklch|hwb)\((.*)\)", t, re.S)
    if m:
        try:
            return _pure(m.group(1), [w for w in re.split(r"[\s,/]+", m.group(2).strip()) if w]) or t
        except ValueError:
            return t
    m = re.fullmatch(r"color\(\s*(srgb|srgb-linear|display-p3)\s+(.*)\)", t, re.S)
    if m:
        words = [w for w in re.split(r"[\s/]+", m.group(2).strip()) if w]
        try:
            vals = [_channel(w, 1) for w in words]
        except ValueError:
            return t
        if len(vals) in (3, 4) and (len(vals) == 3 or vals[3] >= 1):
            if all(v <= 0 for v in vals[:3]):
                return BLACK
            if all(v >= 1 for v in vals[:3]):
                return WHITE
        return t
    if t == "black":
        return BLACK
    if t == "white":
        return WHITE
    if t in NAMED_COLORS or _COLOR_FN.match(t):
        return t
    return None


def colors_in(text: str) -> list:
    """(as written, one form) for each color in a value, in order. Strings and url() are already blank."""
    found = []
    for m in _HEX.finditer(text):
        c = canon_color(m.group(0))
        if c:
            found.append((m.start(), m.group(0), c))
    for m in _COLOR_FN.finditer(text):
        end = matching(text, m.end() - 1)
        written = text[m.start():end + 1]
        args = [w for w in re.split(r"[\s,/]+", text[m.end():end]) if w]
        c = canon_color(written)
        if len(args) < 3 or "from" in (a.lower() for a in args) or (m.group(1).lower()[:3] in ("rgb", "hsl")
                                                                     and not (c or "").startswith("#")):
            continue   # its channels come from a variable, such as hsl(var(--background)): the variable is read
        found.append((m.start(), written, c or written.lower()))
    for m in _WORD.finditer(text):
        if m.group(1).lower() in NAMED_COLORS:
            found.append((m.start(), m.group(1), canon_color(m.group(1))))
    return [(w, c) for _, w, c in sorted(found)]


def see_through(canon: str) -> bool:
    """A color with any see-through in it: "#00000054"."""
    return bool(re.fullmatch(r"#[0-9a-f]{6}", canon[:7])) and len(canon) == 9 and canon[7:] != "ff"


_LEN = re.compile(r"(?<![\w.#-])(-?\d*\.?\d+)(px|rem)(?![\w%-])", re.I)
_BARE = re.compile(r"(?<![\w.#%\[-])(-?\d*\.?\d+)(?![\w.%(\[-])")
_MATH = re.compile(r"(?<![\w-])(calc|min|max|clamp)\(", re.I)


def _blank_math(text: str) -> str:
    """calc(), min(), max() and clamp() turned to spaces: a sum is not a step."""
    out, i = [], 0
    for m in _MATH.finditer(text):
        if m.start() < i:
            continue
        end = matching(text, m.end() - 1)
        out.append(text[i:m.start()] + " " * (end + 1 - m.start()))
        i = end + 1
    return "".join(out) + text[i:]


def lengths(text: str, bare: bool = False) -> list:
    """(as written, px) for each length in px or rem (rem at 16), and each bare number when
    `bare` (a JSX style number, a z-index). Zero, %, em and viewport units are left out."""
    t = _blank_math(text)
    out = []
    for m in _LEN.finditer(t):
        v = float(m.group(1)) * (16 if m.group(2).lower() == "rem" else 1)
        if v:
            out.append((m.group(0), v))
    if bare:
        for m in _BARE.finditer(_LEN.sub(lambda x: " " * len(x.group(0)), t)):
            if float(m.group(1)):
                out.append((m.group(0), float(m.group(1))))
    return out


def on_scale(v: float, steps, signed: bool = False) -> bool:
    """A step of the scale. A length is read by its size, so -8px is 8; a z-index keeps its sign."""
    return any(abs((v if signed else abs(v)) - s) < 0.01 for s in steps)


HAIRLINE = -1      # margin: -1px overlaps a border, or hides a part for a screen reader: never a gap
OFF_SCREEN = -999  # left: -9999px puts text off the screen for a screen reader: not a position on the page
LOCAL_LAYERS = (-1, 1)   # z-index 1 or -1 orders a part against its neighbour, not a layer of the page


def _leaves(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for k in node.values():
            yield from _leaves(k)
    elif isinstance(node, list):
        for k in node:
            yield from _leaves(k)


def _names(node, path=""):
    """(name, text) for each text leaf: {"ink": {"light": ...}} gives ("ink light", ...)."""
    if isinstance(node, str):
        yield path, node
    elif isinstance(node, dict):
        for k, v in node.items():
            yield from _names(v, f"{path} {k}".strip())


def design_colors(design: dict) -> dict:
    """One form of each color the design file names -> its name, such as "ink light"."""
    out = {}
    for name, text in _names(design.get("colors", {})):
        c = canon_color(text)
        if c:
            out.setdefault(c, name)
    return out


def norm_shadow(text: str) -> str:
    """A shadow in one written form, so the design file's copy and the code's copy compare."""
    t = text.lower()
    for written, c in sorted(colors_in(t), key=lambda x: -len(x[0])):
        t = t.replace(written, c)
    t = re.sub(r"(?<![\d.])0(px|rem)\b", "0", t)
    t = re.sub(r"\s*([,()])\s*", r"\1", " ".join(t.split()))
    return t


def shadow_colors(design: dict) -> dict:
    """One form of each color inside the design file's shadows -> "shadow <name>"."""
    out = {}
    for name, text in _names(design.get("shadows", {})):
        for _, c in colors_in(text.lower()):
            out.setdefault(c, f"shadow {name}")
    return out


def design_shadows(design: dict) -> set:
    return {norm_shadow(t) for t in _leaves(design.get("shadows", {}))}


@dataclass
class Decl:
    path: str
    pos: int
    prop: str
    value: str
    jsx: bool = False
    shown: str = ""     # a Tailwind class names itself: "class p-[13px]"


@dataclass
class Site:
    """One place a value is typed, read as the property that uses it."""
    path: str
    line: int
    prop: str           # the property that uses the value
    kind: str | None    # value_kind(prop)
    colors: bool        # the property may hold a color
    text: str           # what is typed here: strings, url() and a defined var() are blank
    full: str           # the whole value, each variable read through
    shown: str          # "padding: 13px", "--gap: 10px (for padding)" or "class p-[13px]"
    defined: str = ""   # "--gap" when this place is the definition of a variable
    jsx: bool = False
    noted: bool = False  # a comment on the line notes an exception
    in_math: bool = False  # read through a variable inside calc(), min(), max() or clamp(): a factor, not a step


_STR = re.compile(r"\"[^\"\n]*\"|'[^'\n]*'")
_URL = re.compile(r"url\([^)]*\)", re.I)
_VAR = re.compile(r"var\(\s*(--[\w-]+)\s*(?:,|\))", re.I)
_TAG_NAME = re.compile(r"<([A-Za-z][\w.:-]*)(?=[\s/>])")
_NOTED = re.compile(r"/\*(?:(?!\*/)[^\n])*\bexception\b|(?:^|[\s;{}])//[^\n]*\bexception\b|<!--[^\n]*\bexception\b",
                    re.I | re.M)
_SCRIPT = re.compile(r"(<script\b[^>]*>)(.*?)(</script\s*>)", re.S | re.I)
_JS_STRING = re.compile(r"\"(?:[^\"\\\n]|\\.)*\"|'(?:[^'\\\n]|\\.)*'|`(?:[^`\\]|\\.)*`")
_TW_ARB = re.compile(r"^(?:[\w-]+:)*!?(-?)([a-z]+(?:-[a-z]+)*)-\[(.+)\]$")
_TW_BW = re.compile(r"^(?:[\w-]+:)*!?(?:bg|text|border(?:-[trblxyse])?|fill|stroke|ring|outline|decoration|from|via|to"
                    r"|divide|placeholder|accent|caret|shadow)-(black|white)$")
_TW_KIND = {
    "padding": "p px py pt pr pb pl ps pe", "margin": "m mx my mt mr mb ml ms me", "gap": "gap gap-x gap-y space-x space-y",
    "top": "top right bottom left inset inset-x inset-y start end", "z-index": "z", "box-shadow": "shadow",
    "transition-duration": "duration delay",
    "border-radius": "rounded rounded-t rounded-r rounded-b rounded-l rounded-tl rounded-tr rounded-br rounded-bl "
                     "rounded-s rounded-e rounded-ss rounded-se rounded-es rounded-ee",
    "color": "bg fill ring outline decoration accent caret from via to divide placeholder",
}
_TW_PROP = {p: prop for prop, words in _TW_KIND.items() for p in words.split()}


def _tailwind(cls: str):
    """(property, value) for a Tailwind class that types a value, or None."""
    m = _TW_BW.match(cls)
    if m:
        return "color", m.group(1)
    m = _TW_ARB.match(cls)
    if not m:
        return None
    sign, pre, value = m.group(1), m.group(2), m.group(3).replace("_", " ")
    if pre in _TW_PROP:
        if sign and re.fullmatch(r"\d*\.?\d+(px|rem)", value):
            value = "-" + value
        return _TW_PROP[pre], value
    if pre in ("text", "border", "stroke") or re.fullmatch(r"border-[trblxyse]", pre):
        if colors_in(value):
            return "color", value
        if pre == "text" and lengths(value):
            return "font-size", value
    return None


def _kebab(key: str) -> str:
    return key if key.startswith("--") else re.sub(r"[A-Z]", lambda m: "-" + m.group(0).lower(), key)


def _literal(v: str):
    """A JSX value typed as it is: a number or a quoted string. None for an expression."""
    v = v.strip()
    if re.fullmatch(r"-?\d*\.?\d+", v):
        return v
    if len(v) >= 2 and v[0] in "'\"`" and v[-1] == v[0]:
        return v[1:-1]
    return None


def _decls(path: str, text: str):
    """Each declaration a file types, with its offset. `text` has its comments blank."""
    e = ext(path)
    if e in STYLE_FILES:
        for r in css_rules(path, text):
            for prop, value, pos in r.decls():
                if prop.startswith("--"):
                    prop = text[pos:pos + len(prop)]   # a variable's name keeps its case: --Gap is not --gap
                yield Decl(path, pos, prop, value)
    if e not in MARKUP_FILES:
        return
    if e in SCRIPTS:
        text = _JS_STRING.sub(lambda m: _blank(m) if _markup_string(text, m) else m.group(0), text)
    else:
        text = _SCRIPT.sub(lambda m: m.group(1) + _blank(re.match(r"(?s)(.*)", m.group(2))) + m.group(3), text)
    names = set(_TAG_NAME.findall(text))
    for tag in (tags(text, names, ignore_case=False) if names else []):
        head = text[tag.start:tag.start + len(tag.name) + 1 + len(tag.attrs)]
        style = tag.attr("style")
        if style is not None:
            at = max(0, head.find("style"))

            def place(key):   # the property's own line, in a style that spans lines
                k = head.find(key, at)
                return tag.start + (k if k >= 0 else at)
            s = style.strip()
            if s.startswith("{"):
                for k, v in top_keys(s[1:-1] if s.endswith("}") else s[1:]).items():
                    value = _literal(v)
                    if value is not None:
                        yield Decl(path, place(k), _kebab(k), value, jsx=True)
            else:
                for piece in style.split(";"):
                    k, colon, v = piece.partition(":")
                    k = k.strip()
                    if colon and k:
                        yield Decl(path, place(k), k if k.startswith("--") else k.lower(), v.strip())
        for name in ("fill", "stroke", "stop-color"):
            v = tag.attr(name)
            if v:
                value = _literal(v) if v.strip()[:1] in "'\"`" else v
                if value:
                    yield Decl(path, tag.start + max(0, head.find(name)), name, value)
        for cls in tag.classes():
            got = _tailwind(cls)
            if got:
                k = head.find(cls)
                yield Decl(path, tag.start + max(0, k), got[0], got[1], shown=f"class {cls}")


def _markup_string(text: str, m: re.Match) -> bool:
    """A JS string that holds markup, such as "<div style='...'>". An apostrophe in JSX text,
    as in <p>Don't</p>, opens no string: a string follows = ( , : [ ? { + or return."""
    if not re.search(r"<[A-Za-z]", m.group(0)):
        return False
    before = text[:m.start()].rstrip()
    return not before or before[-1] in "=(,:[?{+" or before.endswith("return")


def _var_spans(value: str):
    """(start, end, name, fallback) for each top-level var() in a value."""
    i = 0
    while True:
        m = _VAR.search(value, i)
        if not m:
            return
        open_ = value.index("(", m.start())
        end = matching(value, open_)
        inner = value[open_ + 1:end]
        _, comma, fallback = inner.partition(",")
        yield m.start(), end, m.group(1), (fallback.strip() if comma else None)
        i = end + 1


def _typed(value: str, defs) -> str:
    """What is typed here: strings and url() blank; var() blank when its variable is defined,
    else its fallback."""
    v = _URL.sub(lambda m: " " * len(m.group(0)), _STR.sub(lambda m: " " * len(m.group(0)), value))
    for m in list(_COLOR_FN.finditer(v)):   # rgb(0 0 0 / var(--o)): the variable gives a channel or the alpha
        end = matching(v, m.end() - 1)
        if "var(" in v[m.end():end].lower():
            v = v[:m.start()] + " " * (end + 1 - m.start()) + v[end + 1:]
    out, i = [], 0
    for start, end, name, fallback in _var_spans(v):
        keep = "" if name in defs or fallback is None else _typed(fallback, defs)
        out.append(v[i:start] + " " + keep + " ")
        i = end + 1
    return "".join(out) + v[i:]


def _through(value: str, defs, depth: int = 0) -> str:
    """The whole value with each variable read through to its first definition."""
    if depth > 8:
        return value
    out, i = [], 0
    for start, end, name, fallback in _var_spans(value):
        got = _through(defs[name][0].value, defs, depth + 1) if name in defs else (fallback or "")
        out.append(value[i:start] + got)
        i = end + 1
    return "".join(out) + value[i:]


def _math_spans(value: str) -> list:
    out = []
    for m in _MATH.finditer(value):
        out.append((m.start(), matching(value, m.end() - 1)))
    return out


def value_sites(files) -> list:
    """Every place a project types a value, as a Site. files: (path, text) of the whole project.

    A rule's own value is one site. Each variable it uses is read through: each definition
    of it, in any theme, is one more site at the definition's own place, read as the property
    that uses it. A definition used many times is one site. A definition no rule uses is none.
    """
    here = design_path()
    design_rel = here.as_posix() if here is not None else None
    texts, decls = {}, []
    for path, text in files:
        if design_rel and (design_rel == path or design_rel.endswith("/" + path)):
            continue
        if ext(path) not in STYLE_FILES + MARKUP_FILES:
            continue
        texts[path] = text
        decls += list(_decls(path, blank_comments(path, text)))
    defs: dict = {}
    for d in decls:
        if d.prop.startswith("--"):
            defs.setdefault(d.prop, []).append(d)
    out, seen = [], set()
    starts = {p: [0] + [m.end() for m in re.finditer("\n", t)] for p, t in texts.items()}
    rows = {p: t.splitlines() for p, t in texts.items()}

    def visit(prop, d, defined, depth, in_math=False):
        kind, colors = value_kind(prop), holds_color(prop)
        if defined:
            key = (d.path, d.pos, d.prop, kind, colors, in_math)
            if key in seen:
                return
            seen.add(key)
        line = bisect.bisect_right(starts[d.path], d.pos)
        compact = " ".join(d.value.split())
        shown = d.shown or (f"{d.prop}: {compact}" + (f" (for {prop})" if defined else ""))
        src = rows[d.path]
        noted = bool(_NOTED.search(src[line - 1])) if line <= len(src) else False
        out.append(Site(d.path, line, prop, kind, colors, _typed(d.value, defs), _through(d.value, defs),
                        shown[:120], defined, d.jsx, noted, in_math))
        if depth < 8:
            maths = _math_spans(d.value)
            for start, _, name, _ in _var_spans(d.value):
                inside = in_math or any(a < start < b for a, b in maths)
                for target in defs.get(name, []):
                    visit(prop, target, name, depth + 1, inside)

    for d in decls:
        if not d.prop.startswith("--"):
            visit(d.prop, d, "", 0)
    return sorted(out, key=lambda site: (site.path, site.line))


def site_lengths(site: Site) -> list:
    """(as written, px) for each length at this site that must be a step: not a factor read inside
    calc(), not a pill or a circle, not a hairline -1px."""
    if site.in_math:
        return []
    found = lengths(site.text, bare=site.jsx)
    if site.kind == "radius":
        found = [(w, v) for w, v in found if abs(v) < PILL]
    if site.kind in ("space", "position"):
        found = [(w, v) for w, v in found if v != HAIRLINE]
    if site.kind == "position":
        found = [(w, v) for w, v in found if v > OFF_SCREEN]
    return found


def off_scale(site: Site, steps) -> list:
    """The lengths typed at this site that are not steps of the scale."""
    return list(dict.fromkeys(w for w, v in site_lengths(site) if not on_scale(v, steps)))


def shadow_numbers(site: Site) -> list:
    """The non-zero numbers a shadow types here, colors left out."""
    t = site.text
    for written, _ in colors_in(t):
        t = t.replace(written, " ")
    return [n for n in re.findall(r"-?\d*\.?\d+", t) if float(n)]


def raw_colors(site: Site, named: dict) -> list:
    """(as written, one form) for each raw color at this site. In a variable's definition, a
    color the design file names is not raw: that is how the design file reaches the code. In a
    rule, every typed color is raw, as it cannot follow a theme."""
    if not site.colors:
        return []
    out = []
    for written, c in colors_in(site.text):
        if c.endswith("00") and len(c) == 9 and c.startswith("#"):
            continue   # fully see-through: no color at all
        if site.defined and c in named:
            continue
        out.append((written, c))
    return out


# --- rules with their variables, and shadows (ticket 204) -----------------------------------------

ICON_FONT = re.compile(r"icon|awesome|glyph|symbol", re.I)   # an icon font's family name (K10, K11)

@dataclass
class StyleRule:
    """One CSS rule a project types, with what its variables read through to."""
    path: str
    text: str       # the file's text, comments blank
    rule: Rule
    defs: dict      # each variable the project defines -> its definitions, for read()
    peers: list = field(default_factory=list)   # every rule with the same selector, inside the same @ blocks
    kin: list = field(default_factory=list)     # every rule with the same selector, in any @ block

    def read(self, prop: str):
        """The last value the rule sets for a property, each variable read through; None when unset."""
        v = self.rule.get(prop)
        return None if v is None else _through(v, self.defs)

    def read_any(self, prop: str, any_block: bool = False):
        """As read(), across every rule with the same selector in the same @ blocks: the cascade
        joins `.caps { text-transform: uppercase }` and a later `.caps { letter-spacing: .08em }`.
        With any_block, a rule for the same selector in another @ block counts too: a dark-theme
        rule that restates only the fill keeps the base rule's text color."""
        got = None
        for r in (self.kin if any_block else self.peers) or [self]:
            v = r.read(prop)
            if v is not None:
                got = v
        return got

    def line_of(self, prop: str) -> int:
        """The line of the property's last declaration, or of the rule's start."""
        pos = self.rule.start
        for p, _, at in self.rule.decls():
            if p == prop:
                pos = at
        return line_of(self.text, pos)

    def last_part(self) -> list[str]:
        """The last compound of each selector in the list: `.list > .card:hover` gives `.card:hover`."""
        out = []
        for one in split_list(self.rule.selector):
            parts = re.split(r"\s*[>+~]\s*|\s+", one.strip())
            if parts and parts[-1]:
                out.append(parts[-1])
        return out


def style_rules(files) -> list:
    """Each CSS rule (not an @ block itself) a project types, in style sheets and <style> blocks."""
    texts, defs = [], {}
    for path, text in files:
        if ext(path) not in STYLE_FILES:
            continue
        t = blank_comments(path, text)
        rules = [r for r in css_rules(path, t) if not r.is_at]
        texts.append((path, t, rules))
        for r in rules:
            for prop, value, pos in r.decls():
                if prop.startswith("--"):
                    name = t[pos:pos + len(prop)]
                    defs.setdefault(name, []).append(Decl(path, pos, name, value))
    out = [StyleRule(path, t, r, defs) for path, t, rules in texts for r in rules]
    groups: dict = {}
    for sr in out:
        groups.setdefault((" ".join(sr.rule.selector.split()), tuple(sr.rule.at_rules)), []).append(sr)
    kin: dict = {}
    for sr in out:
        kin.setdefault(" ".join(sr.rule.selector.split()), []).append(sr)
    for sr in out:
        sr.peers = groups[(" ".join(sr.rule.selector.split()), tuple(sr.rule.at_rules))]
        sr.kin = kin[" ".join(sr.rule.selector.split())]
    return out


@dataclass
class Layer:
    """One layer of a box-shadow, in px."""
    x: float
    y: float
    blur: float
    spread: float
    inset: bool
    color: str | None      # one form (canon_color), or None when the layer names no color
    written: str           # the color as written, or ""


def shadow_layers(value: str) -> list:
    """Each layer of a box-shadow value. Lengths in px or rem (at 16); a layer whose lengths
    cannot be read (a variable left, calc()) is left out. "none" gives no layer."""
    out = []
    for seg in split_list(value or ""):
        if seg.strip().lower() in ("none", "", "initial", "inherit", "unset"):
            continue
        rest = seg
        found = colors_in(seg)
        written, color = (found[0] if found else ("", None))
        if written:
            rest = rest.replace(written, " ")
        elif re.search(r"\bcurrentcolor\b", rest, re.I):
            written = re.search(r"\bcurrentcolor\b", rest, re.I).group(0)   # the text color: no color named here
            rest = re.sub(r"\bcurrentcolor\b", " ", rest, flags=re.I)
        inset = bool(re.search(r"\binset\b", rest, re.I))
        rest = re.sub(r"\binset\b", " ", rest, flags=re.I)
        if _MATH.search(rest) or "var(" in rest.lower():
            continue
        nums = []
        for word in rest.split():
            m = re.fullmatch(r"(-?\d*\.?\d+)(px|rem)?", word, re.I)
            if not m or (m.group(2) is None and float(m.group(1)) != 0):
                nums = None
                break
            nums.append(float(m.group(1)) * (16 if (m.group(2) or "").lower() == "rem" else 1))
        if not nums or len(nums) < 2 or len(nums) > 4:
            continue
        nums += [0.0] * (4 - len(nums))
        out.append(Layer(nums[0], nums[1], nums[2], nums[3], inset, color, written))
    return out


def typed_shadows(files):
    """(site, layers) for each box-shadow a project types, once, at the place its numbers are
    typed: a variable's definition (its own value, each variable in it read through), or a
    rule's own layers. A layer a rule takes from a variable is read at the definition."""
    for site in value_sites(files):
        if site.prop == "box-shadow" and re.search(r"\d", site.text):
            layers = shadow_layers(site.full if site.defined else site.text)
            if layers:
                yield site, layers
