"""Visual kit for the Tower page (HQ #12): one renderer per piece, same house style A as page.py.

Each renderer takes a small data dict and returns an HTML string for the panel body. Each has one rule
baked in. A rule break raises KitError (a ValueError), so the page build fails loudly. Data shapes: STATE.md.
Nothing here reads the clock or the network. All text is untrusted and escaped.
"""
import datetime
import html
import math
import re


class KitError(ValueError):
    pass


def fail(msg):
    raise KitError(msg)


def esc(v):
    return html.escape("" if v is None else str(v), quote=True)


def safe_url(v):
    """Allow http(s) and relative paths only. shortcut: no data: or file: URLs, add if a run needs them."""
    s = re.sub(r"[\x00-\x20\x7f]", "", str(v or ""))  # browsers drop tabs and newlines inside URLs
    if not s or s.startswith("//"):
        return ""
    m = re.match(r"^([A-Za-z][A-Za-z0-9+.-]*):", s)
    if m and m.group(1).lower() not in ("http", "https"):
        return ""
    return s


# ---------- never-use guard ----------
NEVER = {  # refused kind -> the piece to use instead
    "pie": "waffle", "donut": "waffle", "doughnut": "waffle",
    "sankey": "state diagram",
    "treemap": "tree", "sunburst": "tree", "circle_packing": "tree",
    "radar": "status table",
    "word_cloud": "status table",
    "stream_graph": "small multiples",
    "3d": "the flat 2D version of the same piece",
    "dual_axis": "small multiples (two panels, one shared scale each)",
    "burndown": "burnup",
}


def norm_kind(kind):
    return re.sub(r"[\s-]+", "_", str(kind or "").strip().lower())


# ---------- small checks and helpers ----------
def num(v, what):
    if isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v):
        fail("%s must be a number" % what)
    return v


def txt(v, what, required=True):
    s = "" if v is None else str(v)
    if required and not s.strip():
        fail("%s is missing" % what)
    return s


def obj(v, what):
    if not isinstance(v, dict):
        fail("%s must be an object" % what)
    return v


def lst(v, what, lo=1, hi=None):
    if not isinstance(v, list) or len(v) < lo or (hi is not None and len(v) > hi):
        fail("%s must be a list of %s%s items" % (what, lo, "-%d" % hi if hi else "+"))
    return v


def fmt(v):
    return ("%.2f" % v).rstrip("0").rstrip(".") or "0"


def clip(s, n):
    s = str(s if s is not None else "")
    return s if len(s) <= n else s[: n - 1] + "…"


def wrap(s, width, lines=2):
    out, cur = [], ""
    for w in str(s or "").split():
        if cur and len(cur) + 1 + len(w) > width:
            out.append(cur)
            cur = w
        else:
            cur = (cur + " " + w).strip()
    out.append(cur)
    if len(out) > lines:
        out = out[:lines]
        out[-1] = clip(out[-1] + "…", width)
    return [clip(x, width) for x in out]


def rel_url(v, what):
    """Media must be a relative path: Artifact pages block media from other sites."""
    s = safe_url(v)
    if not s or s.startswith("/") or "\\" in s or ".." in s.split("/") or re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", s):
        fail("%s must be a relative path (Artifact pages block media from other sites)" % what)
    return s


def pct(v, what):
    v = num(v, what)
    if not 0 <= v <= 100:
        fail("%s must be between 0 and 100 (percent of the image)" % what)
    return v


def svg(w, h, body, label):
    """Natural size (text stays readable); a drawing wider than its box scrolls sideways inside .scroll."""
    return '<div class="scroll"><svg class="kd" viewBox="0 0 %d %d" style="min-width:%dpx" role="img" aria-label="%s">%s</svg></div>' % (
        w, h, w, esc(label), body)


def sname(v, what):
    if not isinstance(v, str) or not v.strip():
        fail("%s must be text" % what)
    return v


def head(x, y, a):
    return '<polygon class="ah" points="%.1f,%.1f %.1f,%.1f %.1f,%.1f"/>' % (
        x, y, x - 8 * math.cos(a - 0.45), y - 8 * math.sin(a - 0.45), x - 8 * math.cos(a + 0.45), y - 8 * math.sin(a + 0.45))


def arrow(x1, y1, x2, y2, cls="ln"):
    return '<line class="%s" x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f"/>%s' % (cls, x1, y1, x2, y2, head(x2, y2, math.atan2(y2 - y1, x2 - x1)))


def boxtext(x, y, w, lines, cls=""):
    """Centered text lines inside a box whose top-left is (x, y) and height fits the lines."""
    n = len(lines)
    return "".join(
        '<text class="%s" x="%.1f" y="%.1f" text-anchor="middle">%s</text>' % (cls, x + w / 2, y + 4 + (i - (n - 1) / 2) * 14, esc(t))
        for i, t in enumerate(lines)
    )


# ---------- tree: plan structure. Rule: at most 4 levels deep ----------
MAX_TREE_DEPTH = 4


def _tree_node(n, depth):
    n = obj(n, "tree node")
    if depth > MAX_TREE_DEPTH:
        fail("tree is deeper than %d levels; split it into two trees" % MAX_TREE_DEPTH)
    done = n.get("done") is True
    h = '<li><span class="tn%s">%s%s</span>%s' % (" dn" if done else "", "✓ " if done else "", esc(txt(n.get("label"), "tree node label")), '<span class="tnote">%s</span>' % esc(n["note"]) if n.get("note") else "")
    kids = n.get("children") or []
    if kids:
        h += "<ul>%s</ul>" % "".join(_tree_node(k, depth + 1) for k in lst(kids, "tree children"))
    return h + "</li>"


def tree(d, i):
    return '<ul class="tree root">%s</ul>' % _tree_node(obj(d, "tree data").get("root"), 1)


# ---------- annotated screenshot + before/after: masks are solid blocks, never blur ----------
def _stage(img, alt, callouts=(), masks=(), boxes=()):
    h = '<div class="stage" role="button" tabindex="0" data-zoom aria-label="Open full size: %s"><img src="%s" alt="%s" loading="lazy">' % (esc(alt), esc(img), esc(alt))
    for m in masks:
        m = obj(m, "mask")
        h += '<span class="mask" style="left:%s%%;top:%s%%;width:%s%%;height:%s%%">%s</span>' % (
            fmt(pct(m.get("x"), "mask x")), fmt(pct(m.get("y"), "mask y")), fmt(pct(m.get("w"), "mask w")), fmt(pct(m.get("h"), "mask h")), esc(m.get("label", "hidden")))
    for b in boxes:
        b = obj(b, "highlight")
        h += '<span class="hl" style="left:%s%%;top:%s%%;width:%s%%;height:%s%%"></span>' % (
            fmt(pct(b.get("x"), "highlight x")), fmt(pct(b.get("y"), "highlight y")), fmt(pct(b.get("w"), "highlight w")), fmt(pct(b.get("h"), "highlight h")))
    for n, c in enumerate(callouts, 1):
        c = obj(c, "callout")
        h += '<span class="pin" style="left:%s%%;top:%s%%">%d</span>' % (fmt(pct(c.get("x"), "callout x")), fmt(pct(c.get("y"), "callout y")), n)
    return h + "</div>"


def _mask_note(masks):
    return '<p class="cap">Solid blocks hide: %s.</p>' % esc(", ".join(str(m.get("label", "hidden")) for m in masks)) if masks else ""


def annotated_screenshot(d, i):
    d = obj(d, "annotated screenshot data")
    callouts = lst(d.get("callouts"), "callouts", 1, 12)
    masks = d.get("masks") or []
    img = rel_url(d.get("image"), "image")
    h = _stage(img, txt(d.get("alt"), "alt text"), callouts, masks)
    h += '<ol class="pinlist">%s</ol>' % "".join('<li><span class="n">%d</span>%s</li>' % (n, esc(txt(c.get("text"), "callout text"))) for n, c in enumerate(callouts, 1))
    return h + _mask_note(masks)


def before_after(d, i):
    d = obj(d, "before/after data")
    masks, boxes = d.get("masks") or [], d.get("highlights") or []
    alt = txt(d.get("alt"), "alt text")
    # masks apply to both images; the highlight shows what changed on both
    left = _stage(rel_url(d.get("before"), "before"), "Before: " + alt, (), masks, boxes)
    right = _stage(rel_url(d.get("after"), "after"), "After: " + alt, (), masks, boxes)
    return '<div class="ba"><figure><figcaption>Before</figcaption>%s</figure><figure><figcaption>After</figcaption>%s</figure></div>%s' % (left, right, _mask_note(masks))


# ---------- status table: ticks and crosses always come with a word ----------
def status_table(d, i):
    rows = lst(obj(d, "status table data").get("rows"), "rows")
    b = ""
    for r in rows:
        r = obj(r, "row")
        if not isinstance(r.get("ok"), bool):
            fail("status table row %r needs ok: true or false" % r.get("item"))
        b += '<tr><td>%s</td><td class="%s">%s</td><td>%s</td></tr>' % (esc(txt(r.get("item"), "row item")), "ok" if r["ok"] else "no", "✓ pass" if r["ok"] else "✗ fail", esc(r.get("note", "")))
    return '<div class="scroll"><table class="kt"><thead><tr><th>Check</th><th>Result</th><th>Note</th></tr></thead><tbody>%s</tbody></table></div>' % b


# ---------- comparison table: old -> new, both always shown ----------
def comparison_table(d, i):
    rows = lst(obj(d, "comparison table data").get("rows"), "rows")
    b = ""
    for r in rows:
        r = obj(r, "row")
        if r.get("old") is None or r.get("new") is None:
            fail("comparison row %r needs both old and new" % r.get("item"))
        same = str(r["old"]) == str(r["new"])
        b += '<tr><td>%s</td><td>%s</td><td class="ar" aria-label="becomes">→</td><td class="%s">%s</td><td>%s</td></tr>' % (
            esc(txt(r.get("item"), "row item")), esc(r["old"]), "" if same else "chg", esc(r["new"]), "same" if same else "changed")
    return '<div class="scroll"><table class="kt"><thead><tr><th>Item</th><th>Old</th><th></th><th>New</th><th></th></tr></thead><tbody>%s</tbody></table></div>' % b


# ---------- limit bars: refuse a bar without max_source ----------
def limit_bars(d, i):
    b = ""
    for r in lst(obj(d, "limit bars data").get("bars"), "bars"):
        r = obj(r, "bar")
        label = txt(r.get("label"), "bar label")
        v, mx = num(r.get("value"), "bar value"), num(r.get("max"), "bar max")
        if mx <= 0:
            fail("bar %r: max must be above 0" % label)
        src = r.get("max_source")
        if not isinstance(src, str) or not src.strip():
            fail("bar %r has no max_source: say where the max comes from" % label)
        over = v > mx
        unit = esc(r.get("unit", ""))
        b += (
            '<li class="lb%s"><div class="lb-h"><span>%s</span><b>%s / %s %s%s</b></div>'
            '<div class="lb-bar" role="img" aria-label="%s of %s %s"><i style="width:%s%%"></i></div><p class="lb-src">Max from: %s</p></li>'
            % (" over" if over else "", esc(label), fmt(v), fmt(mx), unit, " · over the max" if over else "", fmt(v), fmt(mx), unit, fmt(min(100, 100 * max(v, 0) / mx)), esc(src))
        )
    return '<ul class="lbars">%s</ul>' % b


# ---------- timeline: milestones ----------
def timeline(d, i):
    ms = lst(obj(d, "timeline data").get("milestones"), "milestones", 1, 12)
    step = 130
    w = 70 + step * (len(ms) - 1) + 70
    nxt = next((k for k, m in enumerate(ms) if not (isinstance(m, dict) and m.get("done") is True)), None)
    o = ['<line class="ln lnb" style="stroke-width:5" x1="40" y1="70" x2="%d" y2="70"/>' % (w - 40)]
    for k, m in enumerate(ms):
        m = obj(m, "milestone")
        x = 70 + step * k
        done = m.get("done") is True
        o.append('<circle class="%s" cx="%d" cy="70" r="8"/>' % ("dotd" if done else "dot", x))
        if k == nxt:
            o.append('<circle class="ring" cx="%d" cy="70" r="14"/><text class="b bl" x="%d" y="108" text-anchor="middle">next</text>' % (x, x))
        for j, t in enumerate(wrap(txt(m.get("label"), "milestone label"), 17)):
            o.append('<text class="b" x="%d" y="%d" text-anchor="middle">%s</text>' % (x, 28 + 14 * j, esc(t)))
        o.append('<text class="mu" x="%d" y="94" text-anchor="middle">%s</text>' % (x, esc(clip(txt(m.get("date"), "milestone date"), 16))))
    return svg(w, 120, "".join(o), "Timeline: " + "; ".join("%s %s" % (m.get("label"), m.get("date")) for m in ms))


# ---------- flowchart: fixed process steps in order ----------
def flowchart(d, i):
    steps = lst(obj(d, "flowchart data").get("steps"), "steps", 2, 10)
    gap, bw, bh = 168, 132, 56
    o = []
    for k, s in enumerate(steps):
        s = obj(s, "step")
        x = 16 + gap * k
        o.append('<rect class="bx" x="%d" y="14" width="%d" height="%d"/><text class="mu" x="%d" y="26">%d</text>' % (x, bw, bh, x + 5, k + 1))
        o.append(boxtext(x, 14 + bh / 2 - 4, bw, wrap(txt(s.get("label"), "step label"), 17), "b"))
        if s.get("note"):
            o.append('<text class="mu" x="%d" y="%d" text-anchor="middle">%s</text>' % (x + bw / 2, 14 + bh + 16, esc(clip(s["note"], 22))))
        if k:
            o.append(arrow(x - gap + bw, 42, x - 2, 42))
    return svg(16 + gap * (len(steps) - 1) + bw + 16, 100, "".join(o), "Flowchart: " + " then ".join(str(s.get("label")) for s in steps))


# ---------- sequence diagram: handoffs between parties ----------
def sequence_diagram(d, i):
    d = obj(d, "sequence diagram data")
    parties = [sname(p, "party") for p in lst(d.get("parties"), "parties", 2, 5)]
    if len(set(parties)) != len(parties):
        fail("sequence diagram parties must be different from each other")
    msgs = lst(d.get("messages"), "messages", 1, 14)
    gap = 170
    x = {p: 90 + gap * k for k, p in enumerate(parties)}
    h = 70 + 42 * len(msgs)
    o = []
    for p in parties:
        o.append('<line class="ln dash" x1="%d" y1="40" x2="%d" y2="%d"/>' % (x[p], x[p], h - 10))
        o.append('<rect class="bx hd" x="%d" y="8" width="120" height="30"/>%s' % (x[p] - 60, boxtext(x[p] - 60, 23, 120, [clip(p, 15)], "b hdt")))
    for k, m in enumerate(msgs):
        m = obj(m, "message")
        a, b = m.get("from"), m.get("to")
        if a not in x or b not in x or a == b:
            fail("message %r: 'from' and 'to' must be two different listed parties" % m.get("text"))
        y = 74 + 42 * k
        o.append(arrow(x[a], y, x[b] + (-2 if x[b] > x[a] else 2), y))
        o.append('<text x="%.1f" y="%d" text-anchor="middle">%s</text>' % ((x[a] + x[b]) / 2, y - 6, esc(clip("%d. %s" % (k + 1, txt(m.get("text"), "message text")), 30))))
    return svg(180 + gap * (len(parties) - 1), h, "".join(o), "Sequence: " + "; ".join("%s to %s: %s" % (m.get("from"), m.get("to"), m.get("text")) for m in msgs))


# ---------- state diagram: states and the moves between them ----------
def state_diagram(d, i):
    d = obj(d, "state diagram data")
    states = [sname(s, "state") for s in lst(d.get("states"), "states", 2, 7)]
    if len(set(states)) != len(states):
        fail("state diagram states must be different from each other")
    moves = lst(d.get("moves"), "moves", 1, 16)
    gap, bw, bh = 140, 100, 34
    x = {s: 20 + gap * k + bw / 2 for k, s in enumerate(states)}
    top = bot = 0
    for m in moves:
        m = obj(m, "move")
        a, b = m.get("from"), m.get("to")
        if a not in x or b not in x or a == b:
            fail("move %r to %r: both ends must be two different listed states" % (a, b))
        hh = 24 + 16 * abs(states.index(b) - states.index(a))
        if states.index(b) > states.index(a):
            top = max(top, hh)
        else:
            bot = max(bot, hh)
    cy = top + 30
    h = int(cy + bh / 2 + bot + 34)
    cur = d.get("current")
    o = []
    for m in moves:
        a, b = m["from"], m["to"]
        up = states.index(b) > states.index(a)
        hh = 24 + 16 * abs(states.index(b) - states.index(a))
        x1, x2 = x[a], x[b]
        y0 = cy - bh / 2 if up else cy + bh / 2
        ctl = y0 - 2 * hh * (1 if up else -1)
        o.append('<path class="ln" fill="none" d="M%.1f %.1f Q%.1f %.1f %.1f %.1f"/>' % (x1, y0, (x1 + x2) / 2, ctl, x2, y0))
        o.append(head(x2, y0, math.atan2(y0 - ctl, x2 - (x1 + x2) / 2)))
        if m.get("label"):
            o.append('<text class="mu" x="%.1f" y="%.1f" text-anchor="middle">%s</text>' % ((x1 + x2) / 2, (y0 + ctl) / 2 + (-5 if up else 12), esc(clip(m["label"], 20))))
    for s in states:
        c = s == cur
        o.append('<rect class="bx%s" x="%.1f" y="%.1f" width="%d" height="%d" rx="17"/>' % (" cur" if c else "", x[s] - bw / 2, cy - bh / 2, bw, bh))
        o.append(boxtext(x[s] - bw / 2, cy - 4, bw, [clip(s, 13)], "b" + (" hdt" if c else "")))
    return svg(40 + gap * (len(states) - 1) + bw, h, "".join(o), "State diagram: %s. Moves: %s." % (", ".join(states), "; ".join("%s to %s" % (m["from"], m["to"]) for m in moves)))


# ---------- dependency map: refuse more than 8 nodes ----------
MAX_DEP_NODES = 8


def dependency_map(d, i):
    d = obj(d, "dependency map data")
    nodes = lst(d.get("nodes"), "nodes")
    ids = [sname(obj(n, "node").get("id"), "node id") for n in nodes]
    if len(set(ids)) != len(ids):
        fail("dependency map node ids must be different from each other")
    edges = d.get("edges") or []
    pred = {n: [] for n in ids}
    for e in edges:
        if not (isinstance(e, list) and len(e) == 2 and e[0] in pred and e[1] in pred and e[0] != e[1]):
            fail("each edge must be [before, after] with two different listed ids, got %r" % (e,))
        pred[e[1]].append(e[0])
    layer = {}

    def lv(n, seen=()):
        if n in seen:
            fail("dependency map has a loop through %s" % n)
        if n not in layer:
            layer[n] = max([lv(p, seen + (n,)) + 1 for p in pred[n]] or [0])
        return layer[n]

    for n in ids:
        lv(n)
    if len(nodes) > MAX_DEP_NODES:  # after validation, so bad data fails at any size
        return '<p class="empty">Too many to draw, see board. (%d items; the map stops at %d.)</p>' % (len(nodes), MAX_DEP_NODES)
    rows, pos = {}, {}
    for n in ids:
        pos[n] = rows.get(layer[n], 0)
        rows[layer[n]] = pos[n] + 1
    gap, bw, bh = 180, 130, 40
    X = lambda n: 12 + gap * layer[n]
    Y = lambda n: 12 + 56 * pos[n]
    o = [arrow(X(a) + bw, Y(a) + bh / 2, X(b) - 2, Y(b) + bh / 2) for b in ids for a in pred[b]]
    for n, nd in zip(ids, nodes):
        st = nd.get("state")
        cls = "bxr" if st == "stuck" else "bxb" if st == "done" else "bx"
        o.append('<rect class="%s" x="%d" y="%d" width="%d" height="%d"/>' % (cls, X(n), Y(n), bw, bh))
        o.append(boxtext(X(n), Y(n) + bh / 2 - 4, bw, [clip(n, 15)] + ([clip(nd["label"], 17)] if nd.get("label") else []), "b"))
    return svg(24 + gap * max(layer.values()) + bw, 24 + 56 * max(rows.values()), "".join(o), "Dependency map: " + "; ".join("%s before %s" % (a, b) for b in ids for a in pred[b]) if edges else "Dependency map: no dependencies")


# ---------- swimlanes: one lane per party ----------
def swimlanes(d, i):
    d = obj(d, "swimlanes data")
    lanes = [sname(p, "lane") for p in lst(d.get("lanes"), "lanes", 2, 5)]
    if len(set(lanes)) != len(lanes):
        fail("each swimlane party must appear once")
    steps = lst(d.get("steps"), "steps", 2, 10)
    lh, lw, gap, bw, bh = 64, 110, 150, 124, 44
    sx = lambda k: lw + 20 + gap * k
    o = []
    for r, p in enumerate(lanes):
        y = 10 + lh * r
        o.append('<rect class="lane" x="1" y="%d" width="%d" height="%d"/><text class="b" x="10" y="%d">%s</text>' % (y, lw + 40 + gap * len(steps) - 2, lh, y + 18, esc(clip(p, 14))))
    pts = []
    for k, s in enumerate(steps):
        s = obj(s, "step")
        if s.get("lane") not in lanes:
            fail("step %r: lane must be one of %s" % (s.get("text"), ", ".join(lanes)))
        pts.append((sx(k), 10 + lh * lanes.index(s["lane"]) + (lh - bh) / 2 + 8))
    for k in range(1, len(pts)):
        (xa, ya), (xb, yb) = pts[k - 1], pts[k]
        xm = (xa + bw + xb) / 2
        o.append('<polyline class="ln" fill="none" points="%.1f,%.1f %.1f,%.1f %.1f,%.1f %.1f,%.1f"/>%s' % (xa + bw, ya + bh / 2, xm, ya + bh / 2, xm, yb + bh / 2, xb - 2, yb + bh / 2, head(xb - 2, yb + bh / 2, 0)))
    for k, ((x, y), s) in enumerate(zip(pts, steps)):
        o.append('<rect class="bx" x="%.1f" y="%.1f" width="%d" height="%d"/>' % (x, y, bw, bh))
        o.append(boxtext(x, y + bh / 2 - 4, bw, wrap("%d. %s" % (k + 1, txt(s.get("text"), "step text")), 17), ""))
    return svg(lw + 40 + gap * len(steps), 20 + lh * len(lanes), "".join(o), "Swimlanes: " + "; ".join("%s: %s" % (s.get("lane"), s.get("text")) for s in steps))


# ---------- sparkline: always inline next to its number ----------
def sparkline(d, i):
    b = ""
    for it in lst(obj(d, "sparkline data").get("items"), "items"):
        it = obj(it, "sparkline item")
        vals = [num(v, "sparkline value") for v in lst(it.get("values"), "values", 2)]
        lo, hi = min(vals), max(vals)
        pts = " ".join("%.1f,%.1f" % (1 + 98 * k / (len(vals) - 1), 21 - 18 * ((v - lo) / (hi - lo) if hi > lo else 0.5)) for k, v in enumerate(vals))
        ex, ey = pts.split()[-1].split(",")
        b += '<li><span class="sl">%s</span><b class="sn">%s%s</b><svg class="sp" viewBox="0 0 100 24" role="img" aria-label="trend of %d points, ends at %s"><polyline points="%s"/><circle cx="%s" cy="%s" r="2.5"/></svg></li>' % (
            esc(txt(it.get("label"), "sparkline label")), fmt(vals[-1]), esc(" " + str(it["unit"]) if it.get("unit") else ""), len(vals), fmt(vals[-1]), pts, ex, ey)
    return '<ul class="spk">%s</ul>' % b


# ---------- waterfall: start, adds, drops, end. Rule: the end must equal start plus the steps ----------
def waterfall(d, i):
    d = obj(d, "waterfall data")
    st = obj(d.get("start"), "start")
    start = num(st.get("value"), "start value")
    steps = lst(d.get("steps"), "steps", 1, 10)
    run, bars = start, [(txt(st.get("label"), "start label"), 0, start, "tot", fmt(start))]
    for s in steps:
        s = obj(s, "step")
        dl = num(s.get("delta"), "step delta")
        bars.append((txt(s.get("label"), "step label"), run, run + dl, "add" if dl >= 0 else "drop", ("+" if dl >= 0 else "−") + fmt(abs(dl))))
        run += dl
    en = obj(d.get("end"), "end") if d.get("end") is not None else {}
    if en.get("value") is not None and abs(num(en["value"], "end value") - run) > 1e-9:
        fail("waterfall end %s does not equal start plus the steps (%s)" % (fmt(en["value"]), fmt(run)))
    bars.append((en.get("label") or "End", 0, run, "tot", fmt(run)))
    lo, hi = min(0, min(min(b[1], b[2]) for b in bars)), max(max(b[1], b[2]) for b in bars)
    top, base = 30, 150
    Y = lambda v: base - (base - top) * (v - lo) / ((hi - lo) or 1)
    gap, bw = 92, 60
    o = ['<line class="grid" x1="10" y1="%.1f" x2="%d" y2="%.1f"/>' % (Y(0), 20 + gap * len(bars), Y(0))]
    for k, (lab, a, b, cls, tag) in enumerate(bars):
        x = 20 + gap * k
        y1, y2 = sorted((Y(a), Y(b)))
        o.append('<rect class="wf-%s" x="%d" y="%.1f" width="%d" height="%.1f"/>' % (cls, x, y1, bw, max(y2 - y1, 1)))
        o.append('<text class="b%s" x="%d" y="%.1f" text-anchor="middle">%s</text>' % (" rd" if cls == "drop" else "", x + bw / 2, y1 - 6, esc(tag)))
        for j, t in enumerate(wrap(lab, 12)):
            o.append('<text class="mu" x="%d" y="%d" text-anchor="middle">%s</text>' % (x + bw / 2, base + 18 + 13 * j, esc(t)))
        if k < len(bars) - 1:
            o.append('<line class="grid" x1="%d" y1="%.1f" x2="%d" y2="%.1f"/>' % (x + bw, Y(b), x + gap, Y(b)))
    return svg(30 + gap * len(bars), base + 58, "".join(o), "Waterfall: " + "; ".join("%s %s" % (b[0], b[4]) for b in bars))


# ---------- slope chart: two points per item, one shared scale ----------
def slope_chart(d, i):
    d = obj(d, "slope chart data")
    items = lst(d.get("items"), "items", 1, 10)
    vals = []
    for it in items:
        obj(it, "item")
        if set(it) & {"c", "values"} or "a" not in it or "b" not in it:
            fail("slope item %r needs exactly two points: a and b" % it.get("label"))
        vals += [num(it["a"], "a"), num(it["b"], "b")]
    lo, hi = min(vals), max(vals)
    Y = lambda v: 150 - 120 * ((v - lo) / (hi - lo) if hi > lo else 0.5)
    xa, xb = 190, 380
    o = ['<text class="b" x="%d" y="14" text-anchor="middle">%s</text><text class="b" x="%d" y="14" text-anchor="middle">%s</text>' % (xa, esc(clip(d.get("left", "Before"), 14)), xb, esc(clip(d.get("right", "Now"), 14)))]
    for it in items:
        ya, yb = Y(it["a"]), Y(it["b"])
        o.append('<line class="ln lnb" x1="%d" y1="%.1f" x2="%d" y2="%.1f"/><circle class="dotd" cx="%d" cy="%.1f" r="4"/><circle class="dotd" cx="%d" cy="%.1f" r="4"/>' % (xa, ya, xb, yb, xa, ya, xb, yb))
        o.append('<text x="%d" y="%.1f" text-anchor="end">%s %s</text><text x="%d" y="%.1f">%s %s</text>' % (xa - 10, ya + 4, esc(clip(txt(it.get("label"), "item label"), 16)), fmt(it["a"]), xb + 10, yb + 4, fmt(it["b"]), esc(clip(it["label"], 16))))
    return svg(580, 170, "".join(o), "Slope chart: " + "; ".join("%s %s to %s" % (it["label"], fmt(it["a"]), fmt(it["b"])) for it in items))


# ---------- what-if control: plain JS, no network ----------
FORMULA_OK = re.compile(r"^[0-9x+\-*/(). ]{1,80}$")
# The build computes the formula once per slider step or option (no eval in the page, so a strict
# content policy cannot break it). The page JS only looks the answer up. Works with no network.
WHATIF_JS = (
    "<script>document.querySelectorAll('.wi').forEach(function(w){var i=w.querySelector('.wi-in'),o=w.querySelector('.wi-out'),"
    "v=w.querySelector('.wi-val'),r=w.getAttribute('data-r').split(';'),lo=+w.getAttribute('data-lo'),st=+w.getAttribute('data-st');"
    "function run(){if(v&&i.type==='range')v.textContent=i.value;"
    "var k=i.type==='range'?Math.round((i.value-lo)/st):i.selectedIndex;o.textContent=r[k]||'n/a'}"
    "i.addEventListener('input',run);i.addEventListener('change',run)});</script>"
)
# Full-size view (HQ #16): a modal <dialog> gets a copy of the tapped stage, so masks, highlights and pins come along.
# Click, Enter or Space on a stage opens it; click, Enter or Esc closes it (Esc is the <dialog> default).
ZOOM_HTML = (
    '<dialog class="zoom" aria-label="Full-size picture"></dialog>'
    "<script>(function(){var d=document.querySelector('.zoom');if(!d||!d.showModal)return;"
    "function open(s){var c=s.cloneNode(true);c.removeAttribute('data-zoom');c.removeAttribute('role');c.removeAttribute('tabindex');c.removeAttribute('aria-label');c.querySelector('img').removeAttribute('loading');"
    "d.textContent='';d.appendChild(c);d.showModal();d.scrollTop=0}"
    "document.addEventListener('click',function(e){var s=e.target.closest&&e.target.closest('[data-zoom]');if(s&&!d.contains(s))open(s)});"
    "document.addEventListener('keydown',function(e){if(e.key!=='Enter'&&e.key!==' ')return;var s=e.target.closest&&e.target.closest('[data-zoom]');"
    "if(s&&!d.contains(s)){e.preventDefault();open(s)}else if(d.open){e.preventDefault();d.close()}});"
    "d.addEventListener('click',function(){d.close()})})();</script>"
)
MAX_STEPS = 400


def raw(v):
    return "%.10g" % v


def _formula(f, x):
    if not isinstance(f, str) or not FORMULA_OK.match(f) or "**" in f or "//" in f:
        fail("formula must use only x, numbers, + - * / and brackets (no powers)")
    try:
        return eval(f, {"__builtins__": {}}, {"x": x})  # charset-checked above: no names but x, no powers
    except Exception:  # NameError ("xx"), bad syntax, divide by zero, a number called like a function
        fail("formula %r does not work for x = %s" % (f, fmt(x)))


def what_if(d, i):
    d = obj(d, "what-if data")
    inp, out = obj(d.get("input"), "input"), obj(d.get("output") or {}, "output")
    dec = out.get("decimals", 0)
    if not isinstance(dec, int) or isinstance(dec, bool) or not 0 <= dec <= 6:
        fail("output decimals must be a whole number from 0 to 6")
    x0 = num(inp.get("value"), "input value")
    unit = esc(inp.get("unit", ""))
    cid = "wi%d" % i
    if inp.get("type") == "slider":
        lo, hi, step = num(inp.get("min"), "min"), num(inp.get("max"), "max"), num(inp.get("step", 1), "step")
        n = round((hi - lo) / step) + 1 if step > 0 else 0
        if not lo <= x0 <= hi or not 2 <= n <= MAX_STEPS or abs((x0 - lo) / step - round((x0 - lo) / step)) > 1e-9:
            fail("slider needs min <= value <= max, value on a step, and 2 to %d steps" % MAX_STEPS)
        xs = [lo + k * step for k in range(n)]
        k0 = round((x0 - lo) / step)
        ctl = '<input class="wi-in" id="%s" type="range" min="%s" max="%s" step="%s" value="%s"><output class="wi-val" for="%s">%s</output> %s' % (cid, raw(lo), raw(hi), raw(step), raw(x0), cid, raw(x0), unit)
        lookup = 'data-lo="%s" data-st="%s"' % (raw(lo), raw(step))
    elif inp.get("type") == "select":
        opts = lst(inp.get("options"), "options", 2, 12)
        xs = [num(o.get("value"), "option value") for o in opts]
        if x0 not in xs:
            fail("select value must be one of the options")
        k0 = xs.index(x0)
        ctl = '<select class="wi-in" id="%s">%s</select>' % (cid, "".join('<option value="%s"%s>%s</option>' % (raw(v), " selected" if v == x0 else "", esc(txt(o.get("label"), "option label"))) for o, v in zip(opts, xs)))
        lookup = 'data-lo="0" data-st="1"'
    else:
        fail("input type must be slider or select")
    table = ["%.*f" % (dec, _formula(d.get("formula"), x)) for x in xs]  # every step is checked here, so a bad one fails the build
    return (
        '<div class="wi" data-r="%s" %s><label for="%s">%s</label><div class="wi-c">%s</div>'
        '<p class="wi-r">%s: <b class="wi-out">%s</b> %s</p><p class="cap">Formula: %s, with x = the control. Works without the network.</p></div>'
        % (";".join(table), lookup, cid, esc(txt(d.get("label"), "what-if label")), ctl, esc(out.get("label", "Result")), table[k0], esc(out.get("unit", "")), esc(d["formula"]))
    )


# ---------- Gantt: refuse unless every bar has real dates ----------
def _day(v, what):
    if not isinstance(v, str) or not re.match(r"^\d{4}-\d{2}-\d{2}$", v):
        fail("%s needs a real date like 2026-11-03, got %r" % (what, v))
    try:
        return datetime.date.fromisoformat(v)
    except ValueError:
        fail("%s is not a real date: %r" % (what, v))


def gantt(d, i):
    d = obj(d, "Gantt data")
    today = _day(d.get("today"), "today (put the date in the data; the page never reads the clock)")
    bars = []
    for b in lst(d.get("bars"), "bars", 1, 14):
        b = obj(b, "bar")
        label = txt(b.get("label"), "bar label")
        s, e = _day(b.get("start"), "bar %r start" % label), _day(b.get("end"), "bar %r end" % label)
        if e < s:
            fail("bar %r ends before it starts" % label)
        bars.append((label, s, e, b.get("done") is True))
    mil = [(txt(obj(m, "milestone").get("label"), "milestone label"), _day(m.get("date"), "milestone %r date" % m.get("label"))) for m in d.get("milestones") or []]
    days = [x for b in bars for x in b[1:3]] + [m[1] for m in mil] + [today]
    d0, d1 = min(days), max(days)
    span = max((d1 - d0).days, 1)
    L, W = 140, 520
    X = lambda dt: L + W * (dt - d0).days / span
    top = 34
    h = top + 28 * len(bars) + (34 if mil else 14) + 20
    o = ['<text class="mu" x="%d" y="%d">%s</text><text class="mu" x="%d" y="%d" text-anchor="end">%s</text>' % (L, h - 4, d0.isoformat(), L + W, h - 4, d1.isoformat())]
    for k, (label, s, e, done) in enumerate(bars):
        y = top + 28 * k
        o.append('<text x="6" y="%d">%s</text>' % (y + 16, esc(clip(label, 18))))
        o.append('<rect class="%s" x="%.1f" y="%d" width="%.1f" height="16"/>' % ("gbar dn" if done else "gbar", X(s), y + 4, max(X(e) - X(s), 3)))
    for label, dt in mil:
        y = top + 28 * len(bars) + 10
        x = X(dt)
        o.append('<polygon class="dia" points="%.1f,%d %.1f,%d %.1f,%d %.1f,%d"/><text x="%.1f" y="%d" text-anchor="middle">%s</text>' % (x, y - 7, x + 7, y, x, y + 7, x - 7, y, x, y + 20, esc(clip(label, 14))))
    tx = X(today)
    o.append('<line class="today" x1="%.1f" y1="22" x2="%.1f" y2="%d"/><text class="b rd" x="%.1f" y="14" text-anchor="middle">today %s</text>' % (tx, tx, h - 18, tx, today.isoformat()))
    return svg(L + W + 40, h, "".join(o), "Gantt: " + "; ".join("%s %s to %s" % (b[0], b[1], b[2]) for b in bars) + ". Today %s." % today)


# ---------- small multiples: one shared scale, enforced ----------
def small_multiples(d, i):
    d = obj(d, "small multiples data")
    panels = lst(d.get("panels"), "panels", 2, 12)
    vals = []
    for p in panels:
        p = obj(p, "panel")
        if set(p) & {"min", "max", "unit", "scale", "axis"}:
            fail("panel %r has its own scale: small multiples share one scale for every panel (set it once on the chart)" % p.get("label"))
        vals += [num(v, "panel value") for v in lst(p.get("values"), "panel values", 2)]
    sc = obj(d.get("scale") or {}, "scale")
    lo = num(sc["min"], "scale min") if "min" in sc else min(vals)
    hi = num(sc["max"], "scale max") if "max" in sc else max(vals)
    if "max" not in sc and hi == lo:
        hi = lo + 1  # all values equal: flat lines on a one-unit scale
    if min(vals) < lo or max(vals) > hi or hi <= lo:
        fail("a panel value sits outside the shared scale %s to %s" % (fmt(lo), fmt(hi)))
    unit = " " + str(d["unit"]) if d.get("unit") else ""
    b = ""
    for p in panels:
        v = p["values"]
        pts = " ".join("%.1f,%.1f" % (2 + 116 * k / (len(v) - 1), 52 - 48 * (x - lo) / (hi - lo)) for k, x in enumerate(v))
        b += '<li><span class="sl">%s</span><svg viewBox="0 0 120 56" role="img" aria-label="%s: %d points, ends at %s"><line class="grid" x1="2" y1="52" x2="118" y2="52"/><polyline points="%s"/></svg><b class="sn">%s%s</b></li>' % (
            esc(txt(p.get("label"), "panel label")), esc(p["label"]), len(v), fmt(v[-1]), pts, fmt(v[-1]), esc(unit))
    return '<ul class="sm">%s</ul><p class="cap">Every panel uses the same scale: %s to %s%s.</p>' % (b, fmt(lo), fmt(hi), esc(unit))


# ---------- system card: C4 level 1, one box with its users and outside systems ----------
def system_card(d, i):
    d = obj(d, "system card data")
    if isinstance(d.get("system"), list) or not isinstance(d.get("system"), dict):
        fail("a system card draws exactly one box: system must be one object")
    users = lst(d.get("users"), "users", 0, 5)
    outs = lst(d.get("outside"), "outside systems", 0, 5)
    if not users and not outs:
        fail("a system card needs at least one user or outside system")
    n = max(len(users), len(outs), 1)
    h = 24 + 66 * n
    cy = h / 2
    sx, sw, sh = 245, 170, 90
    o = []
    for side, items, x0 in (("u", users, 12), ("o", outs, 476)):
        for k, it in enumerate(items):
            it = obj(it, "box")
            y = 12 + 66 * k + (66 * (n - len(items))) / 2
            o.append('<rect class="bx%s" x="%d" y="%.1f" width="172" height="50"%s/>' % ("" if side == "u" else " out", x0, y, ' rx="25"' if side == "u" else ""))
            o.append(boxtext(x0, y + 25 - 4, 172, [clip(txt(it.get("name"), "box name"), 22)] + ([clip(it["note"], 24)] if it.get("note") else []), "b" if not it.get("note") else ""))
            o.append(arrow(x0 + 172, y + 25, sx - 2, cy) if side == "u" else arrow(sx + sw, cy, x0 - 2, y + 25))
    sysd = obj(d["system"], "system")
    o.append('<rect class="bx cur" x="%d" y="%.1f" width="%d" height="%d"/>' % (sx, cy - sh / 2, sw, sh))
    o.append(boxtext(sx, cy - 4, sw, [clip(txt(sysd.get("name"), "system name"), 20)] + (wrap(sysd["note"], 22, 1) if sysd.get("note") else []), "b hdt"))
    return svg(660, int(h), "".join(o), "System card: %s. Users: %s. Outside systems: %s." % (sysd.get("name"), ", ".join(str(u.get("name")) for u in users) or "none", ", ".join(str(u.get("name")) for u in outs) or "none"))


KINDS = {
    "tree": tree, "annotated_screenshot": annotated_screenshot, "status_table": status_table, "comparison_table": comparison_table,
    "limit_bars": limit_bars, "timeline": timeline, "flowchart": flowchart, "sequence_diagram": sequence_diagram,
    "state_diagram": state_diagram, "dependency_map": dependency_map, "swimlanes": swimlanes, "before_after": before_after,
    "sparkline": sparkline, "waterfall": waterfall, "slope_chart": slope_chart, "what_if": what_if,
    "gantt": gantt, "small_multiples": small_multiples, "system_card": system_card,
}


def render(kind, data, i):
    """Body HTML for one extra panel. Refuses never-use kinds, unknown kinds and rule breaks."""
    k = norm_kind(kind)
    bare = k if k in NEVER else re.sub(r"_(chart|graph|plot)$", "", k)  # "pie_chart" counts as pie
    if bare in NEVER:
        fail("refused: %r is on the never-use list. Use %s instead." % (kind, NEVER[bare]))
    if k not in KINDS:
        fail("unknown kit kind %r (use one of: %s)" % (kind, ", ".join(sorted(KINDS))))
    try:
        return KINDS[k](data, i)
    except (TypeError, KeyError, AttributeError, IndexError, ValueError) as e:
        if isinstance(e, KitError):
            raise
        raise KitError("%s: data does not match the shape in STATE.md (%s)" % (k, type(e).__name__))


