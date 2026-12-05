"""Line O8: a picture keeps a set shape and fills it. Its size is on the scale.

The scan reads the CSS: a rule for pictures (img, picture, video, or a
class whose last word is img, image, photo, picture, video, avatar or
thumb, so not a wrapper such as .video-wrapper) that sets both a
width and a height with no object-fit and no aspect-ratio can stretch the
picture, and is named. The probe reads each picture on the page: a picture
that did not load is named, and so is one drawn at another shape than its
own with object-fit fill (stretched). With a "picture" scale in the
project's design file, a picture whose width is off it is named too.
"""
from __future__ import annotations

import re

from probelib import looks
from scanlib import STYLE_FILES, blank_comments, css_rules, house_result, line_of
from uiux_core import FAIL, Finding, NoScale, number, scale

LINE = "O8"
HOUSE = house_result(LINE)
FILES = STYLE_FILES
STRETCH = 0.02   # a shape this close to the picture's own is the same
EVEN = 0.5
MOST = 8
PICTURE_TAGS = {"img", "picture", "video"}
PICTURE_WORDS = {"img", "image", "photo", "picture", "video", "avatar", "thumb", "thumbnail"}


def is_picture(selector: str) -> bool:
    """True when the part a selector picks is a picture: its last part is an
    img, picture or video, or a class whose last word is a picture word
    (.avatar, .card__image), not a wrapper of one (.video-wrapper,
    .avatar-group). A pseudo-element (a slider's thumb) is never a picture."""
    for one in selector.split(","):
        last = re.split(r"[\s>+~]+", one.strip())[-1]
        if not last or "::" in last:
            continue
        tag = re.match(r"[a-zA-Z][\w-]*", last)
        if tag and tag.group(0).lower() in PICTURE_TAGS:
            return True
        for cls in re.findall(r"\.([\w-]+)", last):
            words = [w for w in re.split(r"[-_]+", cls.split("--")[0].lower()) if w]
            if words and words[-1] in PICTURE_WORDS:
                return True
    return False
_SIZE = re.compile(r"^\d*\.?\d+(px|rem|em)$")


def scan_file(path: str, text: str):
    text = blank_comments(path, text)
    for rule in css_rules(path, text):
        if rule.is_at or not is_picture(rule.selector):
            continue
        w, h = rule.get("width"), rule.get("height")
        if not (w and h and _SIZE.match(w) and _SIZE.match(h)):
            continue
        if rule.get("object-fit") or rule.get("aspect-ratio"):
            continue
        start = next(pos for prop, _, pos in rule.decls() if prop in ("width", "height"))
        yield Finding(LINE, FAIL, {"file": path, "line": line_of(text, start)},
                      f"{rule.selector.strip()[:60]}: width {w} and height {h} with no object-fit",
                      "a picture keeps its shape: object-fit or aspect-ratio")


PICTURES = r"""() => {
  const L = __looks, out = [];
  for (const img of document.querySelectorAll('img')) {
    if (out.length >= 40) break;
    const cs = getComputedStyle(img), r = img.getBoundingClientRect();
    let hidden = false;
    for (let e = img; e && e.nodeType === 1; e = e.parentElement) {
      const s = getComputedStyle(e);
      if (s.display === 'none' || s.visibility === 'hidden') { hidden = true; break; }
    }
    if (hidden) continue;
    const src = (img.getAttribute('src') || img.currentSrc || '').slice(0, 80);
    out.push({name: L.name(img), src, broken: img.complete && img.naturalWidth === 0 && !!src,
              w: r.width, h: r.height, nw: img.naturalWidth, nh: img.naturalHeight, fit: cs.objectFit});
  }
  return out;
}"""


def measure(page, run):
    try:
        sizes = sorted(scale("picture"))
    except NoScale:
        sizes = None
    looks(page)
    page.wait_for_load_state("load")
    found = 0
    for p in page.evaluate(PICTURES):
        part = {"page": run.label, "element": p["name"]}
        if p["broken"]:
            value, limit = f'did not load: "{p["src"]}"', "a picture that shows"
        elif p["nw"] and p["nh"] and p["w"] >= 1 and p["h"] >= 1 and p["fit"] == "fill" \
                and abs((p["w"] / p["h"]) / (p["nw"] / p["nh"]) - 1) > STRETCH:
            value = (f"stretched: drawn {number(p['w'])} by {number(p['h'])} px, "
                     f"the picture is {p['nw']} by {p['nh']}")
            limit = "its own shape, or object-fit cover"
        elif sizes and p["w"] >= 1 and not any(abs(p["w"] - s) <= EVEN for s in sizes):
            value, limit = f"{number(p['w'])} px wide", "on the project's picture scale"
        else:
            continue
        found += 1
        if found > MOST:
            return
        yield Finding(LINE, FAIL, part, value, limit)
