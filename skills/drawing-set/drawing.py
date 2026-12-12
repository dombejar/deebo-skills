"""Build a systems-engineering drawing set page: numbered sheets with title blocks, on a drafting grid.

A drawing set's own figures live with the job that makes it. That job's script imports this module,
draws each figure with `Svg` (and `seq` for swimlanes), and hands the sheets to `page`, which fills
`template.html` and numbers every sheet. See `example/example.py` for a whole set.
"""
from __future__ import annotations

import html
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parent / "template.html"
SLOT = re.compile(r"\{\{([A-Z]+)\}\}")


def E(s) -> str:
    """Escape text for HTML or SVG."""
    return html.escape(str(s), quote=False)


class Svg:
    """One drawing. Coordinates are in viewBox units; the drawing scales to the sheet's width.

    Class names come from the template: bx (box), fill, bd (dashed boundary), ln (line), acc (the
    "needs you" accent), m (mono), s (small, muted), b (bold), h (halo behind text), onfill (text on fill).
    """

    def __init__(self, W, H, label, minw=None):
        self.W, self.H, self.label, self.o = W, H, label, []
        self.minw = minw if minw else int(W * 0.9)

    def raw(self, x):
        self.o.append(x)

    def rect(self, x, y, w, h, cls="bx", rx=0):
        self.o.append(f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" class="{cls}"' + (f' rx="{rx}"' if rx else "") + "/>")

    def text(self, x, y, t, cls="", anchor=None, rawt=False):
        a = f' text-anchor="{anchor}"' if anchor else ""
        c = f' class="{cls}"' if cls else ""
        self.o.append(f'<text x="{x:g}" y="{y:g}"{c}{a}>{t if rawt else E(t)}</text>')

    def line(self, pts, cls="", head=True, both=False):
        """A polyline through pts. The line stops short under each arrowhead so the tip stays sharp."""
        pts = [tuple(map(float, p)) for p in pts]
        heads = ""
        dpts = list(pts)
        if head:
            heads += _head(pts[-2], pts[-1], cls)
            dpts[-1] = _cut(pts[-2], pts[-1])
        if both:
            heads += _head(pts[1], pts[0], cls)
            dpts[0] = _cut(pts[1], pts[0])
        self.o.append('<polyline points="' + " ".join(f"{x:.1f},{y:.1f}" for x, y in dpts) + f'" class="ln {cls}"/>' + heads)

    def tag(self, x, y, t, cls=""):
        """An interface or actor tag, such as I-07 or YOU, centred on (x, y)."""
        w = len(t) * 6.7 + 9
        self.o.append(f'<rect x="{x - w / 2:.1f}" y="{y - 8:g}" width="{w:.1f}" height="16" class="tg {cls}"/>')
        self.text(x, y + 4, t, "m " + cls, "middle")

    def box(self, x, y, w, h, num, title, sub=None, cls="bx", right=None):
        """A numbered block, such as 3.0 Shared writer, with an optional second line and right-hand note."""
        self.rect(x, y, w, h, cls)
        ty = y + 18 if sub else y + h / 2 + 4
        n = f'<tspan class="n">{E(num)}</tspan> ' if num else ""
        self.text(x + 8, ty, n + E(title), "", rawt=True)
        if sub:
            self.text(x + 8, y + 34, sub, "s")
        if right:
            self.text(x + w - 8, ty, right, "m s", "end")

    def state(self, x, y, w, h, name, cls="bx", final=False):
        """A state with rounded corners. A final state gets a double ring."""
        acc = "acc" if "acc" in cls else ""
        self.rect(x, y, w, h, cls, rx=10)
        if final:
            self.rect(x + 3, y + 3, w - 6, h - 6, "ln " + acc, rx=7)
        self.text(x + w / 2, y + h / 2 + 4, name, "b " + acc, "middle")

    def out(self) -> str:
        return (f'<svg class="dg" viewBox="0 0 {self.W:g} {self.H:g}" style="min-width:{self.minw}px" role="img" '
                f'aria-label="{html.escape(self.label)}">' + "".join(self.o) + "</svg>")


def _cut(a, b, d=5):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy) or 1
    return (b[0] - dx / L * d, b[1] - dy / L * d)


def _head(a, b, cls):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(dx, dy) or 1
    ux, uy = dx / L, dy / L
    bx, by = b[0] - ux * 8, b[1] - uy * 8
    p = [(b[0], b[1]), (bx - uy * 3.4, by + ux * 3.4), (bx + uy * 3.4, by - ux * 3.4)]
    return '<polygon points="' + " ".join(f"{x:.1f},{y:.1f}" for x, y in p) + f'" class="ah {cls}"/>'


def seq(W, H, lanes, items, label, lw=140) -> str:
    """A sequence diagram (swimlanes). lanes: (x, [title lines], accent). items, drawn in order:
    ('msg', i, j, y, num, text[, cls]) an arrow from lane i to lane j;
    ('self', i, y, num, line1, line2, side) a loop on lane i, side 1 right or -1 left;
    ('frame', x1, y1, x2, y2, text) an ALT frame; ('div', x1, x2, y, text) the frame's else line."""
    g = Svg(W, H, label)
    for x, _tl, _acc in lanes:
        g.raw(f'<line x1="{x}" y1="60" x2="{x}" y2="{H - 14}" class="life"/>')
    for it in items:
        k = it[0]
        if k == "frame":
            _, x1, y1, x2, y2, t = it
            g.rect(x1, y1, x2 - x1, y2 - y1, "frame")
            g.rect(x1, y1, 38, 18, "fill")
            g.text(x1 + 7, y1 + 13, "ALT", "m onfill")
            g.text(x1 + 46, y1 + 13, t, "m h")
        elif k == "div":
            _, x1, x2, y, t = it
            g.raw(f'<line x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" class="ln dash acc"/>')
            g.text(x1 + 8, y + 16, t, "m acc h")
        elif k == "msg":
            _, i, j, y, num, t = it[:6]
            cls = it[6] if len(it) > 6 else ""
            xa, xb = lanes[i][0], lanes[j][0]
            g.line([(xa, y), (xb, y)], cls)
            g.text((xa + xb) / 2, y - 7, f'<tspan class="n">{E(num)}</tspan> {E(t)}', "h " + ("acc" if "acc" in cls else ""), "middle", rawt=True)
        elif k == "self":
            _, i, y, num, l1, l2, side = it
            x = lanes[i][0]
            d = 34 * side
            g.line([(x, y), (x + d, y), (x + d, y + 22), (x, y + 22)])
            anc = "start" if side > 0 else "end"
            tx = x + d + 8 * side
            g.text(tx, y + 8, f'<tspan class="n">{E(num)}</tspan> {E(l1)}', "h", anc, rawt=True)
            if l2:
                g.text(tx, y + 23, l2, "h", anc)
        else:
            raise ValueError(f"unknown sequence item {k!r}")
    for x, tl, acc in lanes:
        g.rect(x - lw / 2, 18, lw, 42, "bx" + (" acc" if acc else ""))
        if len(tl) == 1:
            g.text(x, 44, tl[0], "b" + (" acc" if acc else ""), "middle")
        else:
            g.text(x, 36, tl[0], "b", "middle")
            g.text(x, 52, tl[1], "b", "middle")
    return g.out()


# ---------------- page parts ----------------

@dataclass
class Sheet:
    """One numbered drawing sheet. Its FIG number and Sheet n of N are set by `page`, in page order."""
    title: str
    svg: str
    caption: str
    wide: bool = True  # wide sheets scroll sideways inside their frame and show a swipe hint on phones
    extra: str = ""  # raw HTML under the caption


@dataclass
class Table:
    """A numbered table on a sheet frame, such as the interface table under a block diagram."""
    title: str
    head: list
    rows: list
    caption: str = ""
    id_col: bool = True  # the first column is an ID, set in mono


@dataclass
class Pair:
    """Two sheets side by side on a wide screen, stacked on a narrow one."""
    left: Sheet
    right: Sheet


@dataclass
class Section:
    """A numbered section: kicker such as '2.0 FLOW', heading, a sub line, then parts in order.
    A part is a Sheet, Table, Pair or a raw HTML string."""
    kicker: str
    heading: str
    sub: str = ""
    parts: list = field(default_factory=list)


@dataclass
class Doc:
    """The drawing set's title block. prefix makes drawing numbers: PREFIX-000 for the set, PREFIX-001 for FIG 1."""
    prefix: str
    title: str
    rev: str
    date: str
    status: str = "For review"


def interface_table(rows, caption="An interface is one hand-off between two parts. The IDs match the tags on the block diagram.") -> Table:
    """rows: (ID, from, to, what crosses, how often)."""
    return Table("Interfaces", ["ID", "From", "To", "What crosses", "How often"], rows, caption)


def _sheets(sections):
    for s in sections:
        for p in s.parts:
            if isinstance(p, Sheet):
                yield p
            elif isinstance(p, Pair):
                yield p.left
                yield p.right


def _title_block(doc, no, total, title):
    return (f'<div class="tb"><div><span>Dwg no</span><b>{E(doc.prefix)}-{no:03d}</b></div>'
            f'<div class="grow"><span>Title</span><b>{E(title)}</b></div><div><span>Rev</span><b>{E(doc.rev)}</b></div>'
            f'<div><span>Date</span><b>{E(doc.date)}</b></div><div><span>Sheet</span><b>{no} of {total}</b></div></div>')


def _sheet_html(s, no, total, doc):
    hint = '<p class="hint">Swipe sideways to see the whole drawing.</p>' if s.wide else ""
    return (f'<figure class="sheet">\n<div class="sh"><span class="fno">FIG {no}</span><span class="ft">{E(s.title)}</span></div>\n'
            f'<div class="scroll" tabindex="0">{s.svg}</div>{hint}\n<figcaption>{E(s.caption)}</figcaption>{s.extra}\n'
            f'{_title_block(doc, no, total, s.title)}\n</figure>')


def _table_html(t, no):
    head = "".join(f"<th>{E(h)}</th>" for h in t.head)
    body = "".join("<tr>" + "".join(f'<td class="id">{E(c)}</td>' if (k == 0 and t.id_col) else f"<td>{E(c)}</td>"
                                    for k, c in enumerate(r)) + "</tr>" for r in t.rows)
    cap = f"<figcaption>{E(t.caption)}</figcaption>" if t.caption else ""
    return (f'<figure class="sheet">\n<div class="sh"><span class="fno">TABLE {no}</span><span class="ft">{E(t.title)}</span></div>\n'
            f'<div class="tscroll" tabindex="0"><table class="ift"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>\n{cap}\n</figure>')


def page(*, heading, lede, doc, sections, questions=(), kicker="SPEC FOR REVIEW", search="", foot="", template=TEMPLATE) -> str:
    """The whole page as HTML. questions: (question, detail) pairs, shown first and numbered so they
    can be answered in shorthand. Sheets are numbered FIG 1..N in page order and every title block
    reads Sheet n of N."""
    total = sum(1 for _ in _sheets(sections))
    fig = tab = 0
    body = []
    for s in sections:
        out = [f'<section>\n<div><span class="sec">{E(s.kicker)}</span><h2>{E(s.heading)}</h2>'
               + (f'\n<p class="sub">{E(s.sub)}</p>' if s.sub else "") + "</div>"]
        for p in s.parts:
            if isinstance(p, Sheet):
                fig += 1
                out.append(_sheet_html(p, fig, total, doc))
            elif isinstance(p, Pair):
                fig += 2
                out.append('<div class="two">\n' + _sheet_html(p.left, fig - 1, total, doc) + "\n"
                           + _sheet_html(p.right, fig, total, doc) + "\n</div>")
            elif isinstance(p, Table):
                tab += 1
                out.append(_table_html(p, tab))
            elif isinstance(p, str):
                out.append(p)
            else:
                raise TypeError(f"a section part must be a Sheet, Pair, Table or HTML string, not {type(p).__name__}")
        body.append("\n".join(out) + "\n</section>")
    if questions:
        qs = "".join(f"<li><div><b>{E(q)}</b><span>{E(d)}</span></div></li>" for q, d in questions)
        n = len(questions)
        qhtml = (f'<section>\n<div class="panel yes">\n<h2>Waiting on your yes</h2>\n<p class="sub">{n} question{"s" if n != 1 else ""}. '
                 f'Answer in shorthand, like "1 yes, 2 no".</p>\n<ol>{qs}</ol>\n</div>\n</section>')
    else:
        qhtml = ""
    docblock = (f'<div class="doc"><div><span>Doc no</span><b>{E(doc.prefix)}-000</b></div><div class="grow"><span>Title</span><b>{E(doc.title)}</b></div>'
                f'<div><span>Rev</span><b>{E(doc.rev)}</b></div><div><span>Date</span><b>{E(doc.date)}</b></div>'
                f'<div><span>Sheets</span><b>{total}</b></div><div><span>Status</span><b>{E(doc.status)}</b></div></div>')
    slots = {
        "TITLE": E(doc.title),
        "SEARCH": html.escape(search or f"{doc.title}: a systems-engineering drawing set with {total} numbered sheets and title blocks."),
        "KICKER": E(kicker),
        "HEADING": E(heading),
        "LEDE": E(lede),
        "DOC": docblock,
        "QUESTIONS": qhtml,
        "BODY": "\n\n".join(body),
        "FOOT": f'<p class="foot">{E(foot)}</p>' if foot else "",
    }
    tpl = Path(template).read_text(encoding="utf-8")
    missing = set(SLOT.findall(tpl)) - set(slots)
    if missing:
        raise ValueError("the template has slots this page does not fill: " + ", ".join(sorted(missing)))
    # one pass, so text that happens to hold {{...}} is never read as a slot
    return SLOT.sub(lambda m: slots[m.group(1)], tpl)


def write(path, page_html) -> Path:
    """Write the page, making its folder if needed."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(page_html, encoding="utf-8")
    return path
