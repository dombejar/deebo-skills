"""Walkthrough explainer mode: a script (title + beats) becomes an animated page in house style A (engineering sheet),
served locally and recorded by the normal video pipeline. Tokens copied from skills/coordinate/style.css (light set).

Script: {"title": str, "beats": [{"say": str, "clear": bool?, "draw": [{"kind": ..., ...}]}]}. Vocabulary: see SKILL.md.
"""
import functools
import html
import http.server
import json
import re
import tempfile
import threading
from pathlib import Path

KINDS = {  # kind -> required fields
    "box": ("id", "x", "y", "w", "h", "text"),
    "arrow": ("from", "to"),
    "label": ("x", "y", "text"),
    "highlight": ("target",),
    "counter": ("id", "x", "y", "value"),
    "check": ("at",),
    "cross": ("at",),
}
TONES = ("blue", "red", "plain")


def _point(v):
    return isinstance(v, list) and len(v) == 2 and all(isinstance(n, (int, float)) for n in v)


def load_script(path):
    """Read and check a script; every problem is a ValueError with a plain message."""
    if not path:
        raise ValueError("explainer mode needs --script script.json")
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        data = {}
    beats = data.get("beats")
    if not isinstance(data.get("title"), str) or not isinstance(beats, list) or not beats:
        raise ValueError('script must be {"title": "...", "beats": [...]} with at least one beat')
    ids = set()
    for i, b in enumerate(beats, 1):
        if not isinstance(b, dict) or not isinstance(b.get("say"), str) or not b["say"].strip():
            raise ValueError(f"beat {i}: needs a non-empty 'say' line")
        if b.get("clear"):
            ids = set()
        if not isinstance(b.get("draw", []), list):
            raise ValueError(f"beat {i}: 'draw' must be a list")
        for j, d in enumerate(b.get("draw", []), 1):
            where = f"beat {i}, draw {j}"
            kind = d.get("kind") if isinstance(d, dict) else None
            if kind not in KINDS:
                raise ValueError(f"{where}: unknown draw kind {kind!r}; use one of {', '.join(KINDS)}")
            missing = [k for k in KINDS[kind] if k not in d]
            if missing:
                raise ValueError(f"{where} ({kind}): missing {', '.join(missing)}")
            if d.get("tone", "plain") not in TONES:
                raise ValueError(f"{where} ({kind}): tone must be one of {', '.join(TONES)}")
            for k in ("text", "sub"):
                if k in d and not isinstance(d[k], str):
                    raise ValueError(f"{where} ({kind}): {k} must be text")
            for k in ("x", "y", "w", "h", "value", "curve", "from"):  # "from" is a point only on arrows; counters use it as a number
                if k in d and (k != "from" or kind == "counter") and (isinstance(d[k], bool) or not isinstance(d[k], (int, float))):
                    raise ValueError(f"{where} ({kind}): {k} must be a number")
            for k in ("from", "to", "at", "target"):
                if kind != "counter" and k in d and not (_point(d[k]) or (isinstance(d[k], str) and d[k] in ids)
                                                         or (k == "target" and d[k] is None)):
                    raise ValueError(f"{where} ({kind}): {k} {d[k]!r} is not a box drawn so far (or an [x, y] point)")
            if kind == "box":
                if not isinstance(d["id"], str) or d["id"] in ids:
                    raise ValueError(f"{where} (box): id must be a text id not already drawn (use clear to start over)")
                ids.add(d["id"])
    return data


def steps(script):
    """One runner step per beat; the narration line is the caption (and what the voice says)."""
    return [{"do": "beat", "n": i, "caption": b["say"]} for i, b in enumerate(script["beats"])]


def render_page(script):
    sub = {"__SCRIPT__": json.dumps(script).replace("</", "<\\/").replace("<!--", "<\\!--"),
           "__TITLE__": html.escape(script["title"])}
    return re.sub("__SCRIPT__|__TITLE__", lambda m: sub[m.group()], PAGE)  # one pass: inserted text is never re-substituted


def serve(page):
    """Serve the page on a free local port. Returns (server, url); caller calls server.shutdown()."""
    tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    Path(tmp.name, "index.html").write_text(page, encoding="utf-8")

    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=tmp.name))
    srv._tmp = tmp  # lives as long as the server
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}/"


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>__TITLE__</title>
<style>
:root{--bg:#f2f3f5;--paper:#fff;--ink:#1b1f24;--muted:#5f6670;--rule:#b8bec6;--soft:#f3f5f7;--head:#1b1f24;--head-ink:#fff;
 --blue:#1d5cbb;--blue-soft:#e6eefb;--red:#c22f2a;--red-soft:#fceae9;
 --mono:"IBM Plex Mono",ui-monospace,Consolas,monospace;--sans:"IBM Plex Sans",system-ui,"Segoe UI",sans-serif}
*{box-sizing:border-box}
#__wt_cur{display:none!important}
body{margin:0;background:var(--bg);color:var(--ink);font-family:var(--sans);padding:24px}
.sheet{max-width:1180px;margin:0 auto;background:var(--paper);border:1px solid var(--rule);padding:16px}
.pa{border:1px solid var(--ink)}
.pa-h{display:flex;align-items:stretch;border-bottom:1px solid var(--ink)}
.pa-l{background:var(--head);color:var(--head-ink);font:600 13px var(--mono);display:flex;align-items:center;justify-content:center;min-width:30px}
.pa-t{font-weight:600;font-size:15px;padding:6px 10px;flex:1;margin:0}
.pa-m{font:10.5px var(--mono);color:var(--muted);padding:9px 10px 0}
svg{display:block;width:100%;height:auto}
svg text{font-family:var(--mono);fill:var(--ink);font-size:17px;text-anchor:middle}
.mu{fill:var(--muted)!important;font-size:13px}
.in{animation:in .6s ease-out both}
@keyframes in{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}
.bx{fill:var(--paper);stroke:var(--ink);stroke-width:1.5}
.bx.blue{stroke:var(--blue);fill:var(--blue-soft)}.bx.red{stroke:var(--red);fill:var(--red-soft)}
.ar{fill:none;stroke:var(--ink);stroke-width:2;stroke-dasharray:1;stroke-dashoffset:1;animation:dr .8s ease-out forwards}
.ar.blue{stroke:var(--blue)}.ar.red{stroke:var(--red)}
@keyframes dr{to{stroke-dashoffset:0}}
.tx.blue{fill:var(--blue)!important}.tx.red{fill:var(--red)!important}
.hl{fill:none;stroke:var(--blue);stroke-width:3;stroke-dasharray:8 5;transition:all .6s ease;opacity:0}
.hl.red{stroke:var(--red)}
.mk{fill:var(--paper);stroke-width:2}
</style></head><body>
<div class="sheet"><div class="pa">
 <div class="pa-h"><div class="pa-l">A</div><h1 class="pa-t">__TITLE__</h1><div class="pa-m" id="m">BEAT 0 / 0</div></div>
 <svg id="cv" viewBox="0 0 1200 400">
  <defs>
   <marker id="m-plain" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto"><path d="M0 0L10 5L0 10z" fill="#1b1f24"/></marker>
   <marker id="m-blue" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto"><path d="M0 0L10 5L0 10z" fill="#1d5cbb"/></marker>
   <marker id="m-red" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto"><path d="M0 0L10 5L0 10z" fill="#c22f2a"/></marker>
  </defs>
  <g id="arrows"></g><g id="boxes"></g><g id="labels"></g><g id="marks"></g><rect id="hl" class="hl" x="0" y="0" width="0" height="0" rx="4"/><g id="counters"></g>
 </svg></div></div>
<script>
const S = __SCRIPT__, NS = "http://www.w3.org/2000/svg", $ = id => document.getElementById(id);
let boxes = Object.create(null), counters = Object.create(null);
const mk = (tag, attrs, parent, cls) => { const e = document.createElementNS(NS, tag);
  for (const k in attrs) e.setAttribute(k, attrs[k]); if (cls) e.setAttribute("class", cls); parent.appendChild(e); return e; };
const tone = d => d.tone || "plain";
const lines = (g, text, x, y, cls, dy) => text.split("\n").forEach((t, i) => { const e = mk("text", {x, y: y + i * dy}, g, cls); e.textContent = t; });
const pt = (v, from) => {  // [x,y] or a box id -> centre point
  if (Array.isArray(v)) return v;
  const b = boxes[v]; return [b.x + b.w / 2, b.y + b.h / 2];
};
const edge = (v, toward) => {  // where a line from the box centre toward `toward` leaves the box (+4 gap)
  if (Array.isArray(v)) return v;
  const b = boxes[v], c = pt(v), dx = toward[0] - c[0], dy = toward[1] - c[1];
  const t = Math.min(dx ? (b.w / 2 + 4) / Math.abs(dx) : 1e9, dy ? (b.h / 2 + 4) / Math.abs(dy) : 1e9);
  return [c[0] + dx * t, c[1] + dy * t];
};
const draw = {
  box(d) {
    boxes[d.id] = d;
    const g = mk("g", {}, $("boxes"), "in");
    mk("rect", {x: d.x, y: d.y, width: d.w, height: d.h, rx: 3}, g, "bx " + tone(d));
    const n = d.text.split("\n").length;
    lines(g, d.text, d.x + d.w / 2, d.y + d.h / 2 - (n - 1) * 9 + (d.sub ? -6 : 5), "tx " + tone(d), 18);
    if (d.sub) lines(g, d.sub, d.x + d.w / 2, d.y + d.h / 2 + 16 + (n - 1) * 9, "mu", 13);
  },
  arrow(d) {
    const a = pt(d.from), b = pt(d.to), mid = [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
    const len = Math.hypot(b[0] - a[0], b[1] - a[1]) || 1, k = d.curve || 0;
    const c = [mid[0] - (b[1] - a[1]) / len * k, mid[1] + (b[0] - a[0]) / len * k];  // bend sideways by `curve` px
    const p = edge(d.from, k ? c : b), q = edge(d.to, k ? c : a), t = tone(d);
    const path = k ? `M${p[0]} ${p[1]} Q${c[0]} ${c[1]} ${q[0]} ${q[1]}` : `M${p[0]} ${p[1]} L${q[0]} ${q[1]}`;
    mk("path", {d: path, pathLength: 1, "marker-end": `url(#m-${t})`}, $("arrows"), "ar " + t);
    if (d.text) { const g = mk("g", {}, $("labels"), "in"); lines(g, d.text, k ? (mid[0] + c[0]) / 2 : mid[0], (k ? (mid[1] + c[1]) / 2 : mid[1]) - 26, "tx " + t, 15); }
  },
  label(d) { const g = mk("g", {}, $("labels"), "in"); lines(g, d.text, d.x, d.y, "tx " + tone(d), 18); },
  highlight(d) {
    const h = $("hl");
    if (d.target == null) { h.style.opacity = 0; return; }
    const b = (Array.isArray(d.target) ? {x: d.target[0] - 20, y: d.target[1] - 20, w: 40, h: 40} : boxes[d.target]);
    h.setAttribute("class", "hl " + tone(d));
    Object.assign(h.style, {x: b.x - 8 + "px", y: b.y - 8 + "px", width: b.w + 16 + "px", height: b.h + 16 + "px", opacity: 1});
  },
  counter(d) {
    let c = counters[d.id];
    if (!c) { const g = mk("g", {}, $("counters"), "in"); c = counters[d.id] = {v: d.from || 0, e: mk("text", {x: d.x, y: d.y}, g, "tx " + tone(d))}; }
    const from = c.v, t0 = performance.now(), show = v => c.e.textContent = `${d.label || ""} ${Math.round(v)}${d.of ? " / " + d.of : ""}`.trim();
    c.v = d.value; show(from);
    const step = now => { const f = Math.min(1, (now - t0) / 800); show(from + (d.value - from) * f); if (f < 1) requestAnimationFrame(step); };
    requestAnimationFrame(step); setTimeout(() => show(d.value), 900);  // rAF may be throttled: always land on the value
  },
  mark(d, ok) {
    const [x, y] = Array.isArray(d.at) ? d.at : [boxes[d.at].x + boxes[d.at].w, boxes[d.at].y];
    const g = mk("g", {}, $("marks"), "in"), col = ok ? "#1d5cbb" : "#c22f2a";
    mk("circle", {cx: x, cy: y, r: 14, stroke: col}, g, "mk");
    mk("path", {d: ok ? `M${x - 6} ${y} L${x - 2} ${y + 5} L${x + 7} ${y - 5}` : `M${x - 5} ${y - 5} L${x + 5} ${y + 5} M${x + 5} ${y - 5} L${x - 5} ${y + 5}`,
      fill: "none", stroke: col, "stroke-width": 3, "stroke-linecap": "round", "stroke-linejoin": "round"}, g);
  },
  check(d) { draw.mark(d, true); },
  cross(d) { draw.mark(d, false); },
};
window.__ex = {
  beat(i) {
    const b = S.beats[i];
    if (b.clear) { for (const id of ["arrows", "boxes", "labels", "marks", "counters"]) $(id).replaceChildren(); boxes = Object.create(null); counters = Object.create(null); $("hl").style.opacity = 0; }
    for (const d of b.draw || []) draw[d.kind](d);
    $("m").textContent = `BEAT ${String(i + 1).padStart(2, "0")} / ${String(S.beats.length).padStart(2, "0")}`;
  },
};
$("m").textContent = `BEAT 00 / ${String(S.beats.length).padStart(2, "0")}`;
</script></body></html>
"""
