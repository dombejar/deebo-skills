"""Line L16: each fill color has its own color for the text on it.

The scan reads each CSS rule that sets a fill: a background or
background-color with an opaque color, each variable read through. A rule
that sets a fill and no color for its text (in it, or in another rule with
the same selector, in any @ block) is named: the text then takes
whatever color it inherits, which was not chosen for this fill. Left out: a
see-through fill, a gradient or picture alone, a light neutral fill (white
or a pale grey, for which the page's own text color is chosen), a hover,
focus or pressed rule (the part's resting rule sets its text color), a
pseudo-element such as ::before, and a part that holds no text (hr, img, svg, video, canvas, iframe,
a range, a scrollbar, or a class word such as video, player or media). For a fill set on one class or id (.tag-late,
#t0), the markup is read too: when every part that carries it also carries
a class or id whose rule sets a text color, or a Tailwind text color class
(text-white, text-slate-50), or holds no text of its own, it is left out. A project with no markup for it keeps the finding. Inline
styles and other Tailwind classes are not read.
"""
from __future__ import annotations

import colorsys
import re

from scanlib import MARKUP_FILES, blank_comments, colors_in, ext, house_result, see_through, style_rules, tags
from uiux_core import FAIL, Finding

LINE = "L16"
HOUSE = house_result(LINE)
MOST = 12
_NO_TEXT = re.compile(r"(^|[\s>+~,])(hr|img|svg|video|canvas|iframe|picture)\b|::?(before|after|-webkit-|-moz-|"
                      r"placeholder|backdrop|marker)", re.I)
_NO_TEXT_WORDS = {"scrollbar", "range", "thumb", "track", "divider", "separator", "skeleton", "overlay", "backdrop",
                  "scrim", "video", "player", "media"}


def _holds_no_text(selector: str) -> bool:
    if _NO_TEXT.search(selector):
        return True
    words = {w for cls in re.findall(r"\.([\w-]+)", selector) for w in re.split(r"[-_]+", cls.lower())}
    return bool(words & _NO_TEXT_WORDS)


_STATE = re.compile(r":(hover|focus|focus-visible|focus-within|active|disabled|checked|visited)\b", re.I)
PALE, GREYISH = 0.85, 0.25   # a fill this light and this grey takes the page's own text color


def fill(value: str):
    """The fill's color as written when it is one opaque color that is not a light neutral, else None."""
    found = colors_in(value)
    if len(found) != 1 or re.search(r"gradient\(|url\(", value, re.I):
        return None
    written, c = found[0]
    if not c.startswith("#") or see_through(c) or c.endswith("00"):
        return None
    _, light, sat = colorsys.rgb_to_hls(*(int(c[i:i + 2], 16) / 255 for i in (1, 3, 5)))
    if light >= PALE and sat < GREYISH:
        return None
    return written


_SIMPLE = re.compile(r"[.#][\w-]+")
# A Tailwind class for the text color (text-white, md:text-slate-50, text-[#fff]), not a size or alignment. A state
# variant (hover:text-white) is the color in that state only, so it does not count. text-opacity-50 sets no color.
_TW_TEXT = re.compile(r"\.(?:(?:sm|md|lg|xl|2xl|dark|print):)*!?text-(?:white|black|current|inherit|transparent"
                      r"|(?!opacity-)[a-z]+-\d{2,3}(?:/\d+)?|\[(?:#|rgba?\(|hsla?\(|color:|var\()[^\]]*\])")


def _parts(files):
    """(the classes and id of each part in the markup, as .x and #y, and whether it holds text of its own)."""
    out = []
    for path, text in files:
        if ext(path) not in MARKUP_FILES:
            continue
        t = blank_comments(path, text)
        for tag in tags(t, set(re.findall(r"<([A-Za-z][\w.:-]*)", t)), ignore_case=False):
            marks = {"." + c for c in tag.classes()}
            if tag.attr("id"):
                marks.add("#" + tag.attr("id"))
            if not marks:
                continue
            close = t.find(">", tag.start + len(tag.name) + 1 + len(tag.attrs))
            nxt = t.find("<", close + 1) if close >= 0 else -1
            own = t[close + 1:nxt if nxt >= 0 else len(t)] if close >= 0 else ""
            out.append((marks, bool(own.strip())))
    return out


def scan_project(files):
    found = 0
    rules = style_rules(files)
    inked = {" ".join(sr.rule.selector.split()) for sr in rules
             if _SIMPLE.fullmatch(sr.rule.selector.strip()) and sr.read_any("color", any_block=True) is not None}
    parts = _parts(files)
    for sr in rules:
        if _holds_no_text(sr.rule.selector) or _STATE.search(sr.rule.selector):
            continue
        prop = "background-color" if sr.read("background-color") is not None else "background"
        value = sr.read(prop)
        color = fill(value) if value else None
        if color is None or sr.read_any("color", any_block=True) is not None \
                or sr.read_any("-webkit-text-fill-color", any_block=True) is not None:
            continue
        sel = sr.rule.selector.strip()
        if _SIMPLE.fullmatch(sel):
            carry = [(marks, text) for marks, text in parts if sel in marks]
            if carry and all((marks - {sel}) & inked or any(_TW_TEXT.fullmatch(m) for m in marks) or not text
                              for marks, text in carry):
                continue   # every part with this fill takes its text color from another class, or holds no text
        found += 1
        if found > MOST:
            return
        yield Finding(LINE, FAIL, {"file": sr.path, "line": sr.line_of(prop)},
                      f"{sr.rule.selector.strip()[:60]} sets the fill {color} and no text color",
                      "each fill sets the color of its text")
