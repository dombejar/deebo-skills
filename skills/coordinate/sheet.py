"""Run sheet for the coordinator skill: a sheet JSON in, one Artifact-ready explainer page out, in the Tower's own style.

    python sheet.py build --sheet sheet.json --out sheet.html
    python sheet.py hash --sheet sheet.json
    py -3.12 sheet.py render --file sheet.html --shots <folder>

build refuses a key, an email address or a computer user path, then writes nothing and deletes any older page at --out.
hash prints the facts' hash, for check.hash. render scans the file again, and checks it at 1440 and
375 wide (it needs Playwright, so it needs py -3.12 on this PC). Same sheet gives the same bytes: nothing here reads the
clock. All sheet text is untrusted and is escaped. See STATE.md for the input shape and SKILL.md section 6 for the steps.
"""
import argparse
import hashlib
import html
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))  # so `python -I sheet.py` finds kit and page
import page  # noqa: E402
from kit import KitError, esc, fail, lst, norm_kind, obj, render, sname, txt  # noqa: E402

MAX_PANELS = 25  # the last letter, Z, is the proof panel
MAX_MILESTONES = 10  # more than this cannot fit its panel at a size anyone can read
MIN_SCALE = 0.7  # a diagram shrunk below this on desktop has text under 8 px
WIDTHS = ((1440, 900), (375, 812))
PHONE = 640  # the width in style.css where the page goes to its phone layout

# Only what the kit lacks. The tokens and everything else come from style.css.
CSS = page.CSS + """
.sh-t { grid-column:1 / -1; margin:0; font-size:clamp(26px,4.5vw,36px); font-weight:600; line-height:1.1; }
.sh-m { grid-column:1 / -1; display:flex; flex-wrap:wrap; align-items:center; gap:6px 14px; font:12px var(--mono); color:var(--muted); }
.sh-m a { color:var(--blue); padding:8px 0; }
.stk { display:grid; gap:12px; }
.stk > p { margin:0; font-size:15px; max-width:70ch; }
.stk > p.lead { font-size:clamp(18px,2.6vw,22px); line-height:1.35; font-weight:500; max-width:none; }
.stk > p.cap { font:11.5px var(--mono); color:var(--muted); margin-top:-4px; }
.stk > p.swipe { display:none; font:10.5px var(--mono); color:var(--muted); margin-bottom:-6px; }
.stk .needs { margin:0; }
.tally { display:grid; grid-template-columns:repeat(auto-fit,minmax(112px,1fr)); gap:1px; }
.tally div { outline:1px solid var(--rule); padding:8px 10px; min-width:0; }
.tally b { display:block; font:600 24px/1.15 var(--mono); }
.tally span { display:block; font:10.5px/1.3 var(--mono); color:var(--muted); margin-top:2px; }
.tally .r b { color:var(--red); }
.seq { margin:0; padding:0; list-style:none; display:grid; gap:10px; }
.seq li { display:grid; grid-template-columns:30px minmax(0,1fr); gap:8px; font-size:15px; }
.seq .n { font:600 12px var(--mono); border:1px solid var(--ink); height:22px; display:flex; align-items:center; justify-content:center; }
.seq .n.r { background:var(--red-soft); border-color:var(--red); color:var(--red); }
.short { margin:0; padding-left:18px; font-size:15px; display:grid; gap:5px; }
.tl { display:none; margin:0; padding:0; list-style:none; }
.tl li { display:grid; grid-template-columns:84px minmax(0,1fr); gap:10px; padding:6px 0; border-bottom:1px solid var(--rule); font-size:15px; }
.tl .d { font:12px/1.7 var(--mono); color:var(--muted); }
.tl .todo { color:var(--muted); }
.tl .dn { color:var(--blue); font-weight:600; }
.nb { white-space:nowrap; }
@media (min-width:641px) { .stk .scroll > svg.kd { min-width:0 !important; } }
@media (max-width:640px) {
  .stk > p.swipe.on { display:block; }
  .stk > .wide-only { display:none; }
  .tl { display:block; }
  .stk .kt { font-size:13px; }
  .stk .kt th, .stk .kt td { overflow-wrap:break-word; padding-right:6px; }
}
"""

SECRETS = (
    # the last label must be letters or punycode, so a version such as name@1.40.0 passes. A file such as logo@2x.png is still refused.
    ("an email address", re.compile(r"[\w.+-]+(?:@|%40)(?:[\w-]+\.)+(?:[^\W\d_]{2,}|(?i:xn--[\w-]+))(?![\w-])")),
    # shortcut: only known key shapes and name=value pairs are caught, add a shape when one gets through
    ("a key", re.compile(
        r"(?<![\w-])(?:sk-[\w-]{16,}|(?:sk|rk|pk)_(?:live|test)_\w{10,}|A(?:KIA|SIA)[0-9A-Z]{16}|gh[pousr]_\w{20,}|github_pat_\w{20,}"
        r"|glpat-[\w-]{16,}|npm_\w{20,}|fc-[0-9a-f]{20,}|SG\.[\w-]{16,}\.[\w-]{16,}|\d/\d{10,}(?:/\d+)?:[0-9a-f]{20,}"
        r"|xox[abprs]-[\w-]{10,}|AIza[\w-]{30,}|hf_\w{20,}|dp\.[a-z]{2}\.\w{10,}|vc[pk]_\w{20,}|eyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]{5,})"
        r"|-----BEGIN [A-Z ]*PRIVATE KEY|(?i:\bbearer\s+[\w.~+/-]{20,})|(?i:\bauthorization[\"']?\s*[:=]\s*[\"']?basic\s+(?=[\w+/]*[\d+/=]|(?-i:[\w+/]+[A-Z]))[\w+/]{8,})"  # a digit, + / =, or a capital after the first letter, so "Basic authentication" passes
        # a name, then = and any value, or : and a value with a letter and a digit, or 16 letters. So "Password: required" passes. Not \b: _ counts as a word character.
        r"|(?i:(?<![a-z0-9])(?:api[_-]?key|secret(?:[_-]?(?:access[_-]?)?key)?|private[_-]?key|token|password|passwd|pwd)(?![a-z0-9])[\"']?\s*"
        r"(?:=\s*[\"']?[^\s\"'<>&]{6,}|:\s*[\"']?(?:(?=\S*\d)(?=\S*[a-z])[^\s\"'<>&,]{8,}|[a-z_-]{16,})))"
        # api_key is not a word people write in a sentence, so any value after its colon counts
        r"|(?i:(?<![a-z0-9])api[_-]?key[\"']?\s*:\s*[\"']?[^\s\"'<>&,]{6,})")),
    # a user's own folder names the person, as in the walkthrough privacy review. Not after a letter, a digit or a dot, so a web link passes.
    # /Users with its capital, and /home/<name>/ with a folder after it, so an app route such as /users/42 or /home/feed passes.
    ("a computer user path", re.compile(r"(?i:\b[a-z]:[\\/]+users[\\/]+[^\\/\s\"'<>])|(?<![\w.])/Users/[^/\s\"'<>]|(?<![\w.])/home/[^/\s\"'<>]+/")),
)
# render fails a page that carries it. The whole tag, so sheet text that quotes the words cannot match: that text is escaped.
DRAFT = '<div class="pill" role="status"><span class="sq" aria-hidden="true"></span><b>Draft: no one has checked these facts</b></div>'
TICKET_ID = re.compile(r"(?<![\w-])[A-Za-z]+-\d+(?![\w-])")


def hits(text):
    return [name for name, rx in SECRETS if rx.search(text)]


def walk(v, where="sheet"):
    if isinstance(v, dict):
        for k, x in v.items():
            k = str(k)
            yield k, where
            yield from walk(x, "%s.%s" % (where, "?" if hits(k) else k))  # the path goes to logs, so a key used as a name stays out
    elif isinstance(v, list):
        for i, x in enumerate(v):
            yield from walk(x, "%s[%d]" % (where, i))
    elif isinstance(v, str):
        yield v, where


def scan(places):
    """Where a key or email address sits. Never the value: this text goes to logs."""
    return ["%s in %s" % (name, where) for text, where in places for name in hits(text)]


def refuse_secrets(places):
    found = scan(places)
    if found:
        raise ValueError("refused, nothing written: %s. Take it out of the sheet." % "; ".join(found))


# ---------- what the kit lacks ----------
def b_lead(b):
    return '<p class="lead">%s</p>' % esc(txt(b.get("text"), "lead text"))


def b_text(b):
    return "<p>%s</p>" % esc(txt(b.get("text"), "text"))


def b_tally(b):
    return '<div class="tally">%s</div>' % "".join(
        '<div class="%s"><b>%s</b><span>%s</span></div>' % ("r" if obj(t, "tally item").get("bad") is True else "", esc(txt(t.get("value"), "tally value")), esc(txt(t.get("label"), "tally label")))
        for t in lst(b.get("items"), "tally items"))


def b_steps(b):
    return '<ol class="seq">%s</ol>' % "".join(
        '<li><span class="n%s">%d</span><span>%s</span></li>' % (" r" if obj(s, "step").get("bad") is True else "", n, esc(txt(s.get("text"), "step text")))
        for n, s in enumerate(lst(b.get("items"), "steps items"), 1))


def b_list(b):
    return '<ul class="short">%s</ul>' % "".join("<li>%s</li>" % esc(txt(s, "list item")) for s in lst(b.get("items"), "list items"))


def b_needs(b):
    return '<ul class="needs">%s</ul>' % "".join("<li>%s</li>" % esc(txt(s, "ruling")) for s in lst(b.get("items"), "needs items"))


def b_table(b):
    heads = lst(b.get("heads"), "table heads")
    rows = lst(b.get("rows"), "table rows")
    for r in rows:
        if not isinstance(r, list) or len(r) != len(heads):
            fail("each table row must have %d cells, one per head" % len(heads))
    return '<div class="scroll"><table class="kt"><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>' % (
        "".join("<th>%s</th>" % esc(h) for h in heads), "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % esc(c) for c in r) for r in rows))


BLOCKS = {"lead": b_lead, "text": b_text, "tally": b_tally, "steps": b_steps, "list": b_list, "needs": b_needs, "table": b_table}


def kit_block(b, i):
    """A kit piece at its natural size or smaller, so a short diagram does not grow to fill a wide panel."""
    timeline = norm_kind(b.get("kind")) == "timeline"
    if timeline and len(obj(b.get("data"), "timeline data").get("milestones") or []) > MAX_MILESTONES:
        fail("a timeline holds up to %d milestones, so it fits its panel. Keep the ones that changed the run." % MAX_MILESTONES)
    body = re.sub(r'(<svg class="kd"[^>]*?style=")min-width:(\d+)px"', r'\1min-width:\2px;max-width:\2px"', render(b.get("kind"), b.get("data"), i))
    if timeline:  # a phone shows 2 of 8 milestones at a time, so there it is a list and needs no swipe
        body = '<div class="wide-only">%s</div>%s' % (body, phone_timeline(b["data"]["milestones"]))
    else:
        body = ('<p class="swipe">Swipe the diagram to see all of it.</p>' if 'class="kd"' in body else "") + body
    return body


def phone_timeline(milestones):
    return '<ol class="tl">%s</ol>' % "".join(
        '<li%s><span class="d">%s</span><span>%s%s</span></li>' % ("" if m.get("done") is True else ' class="todo"', esc(m["date"]), '<span class="dn">✓ </span>' if m.get("done") is True else "", esc(m["label"]))
        for m in milestones)


def block(b, i):
    obj(b, "block")
    body = BLOCKS[b["kind"]](b) if b.get("kind") in BLOCKS else kit_block(b, i)
    return body + ('<p class="cap">%s</p>' % esc(b["caption"]) if b.get("caption") else "")


def proof_panel(letter, sheet, check):
    lines = lambda items, what: '<ul class="lim">%s</ul>' % "".join("<li>%s</li>" % esc(txt(x, what)) for x in items) if items else '<p class="empty">None.</p>'
    b = '<p class="sub">PROVEN: A TEST OR A RUN SHOWED IT</p>' + lines(sheet["proven"], "proven item")
    b += '<p class="sub">ONLY READ: SOMEONE READ THE CODE, NOTHING RAN</p>' + lines(sheet["traced"], "traced item")
    b += '<p class="sub">WRITTEN FROM THESE RUN RECORDS</p>' + lines(sheet["sources"], "source")
    b += '<p class="sub">CHECKED AGAINST THE RUN RECORDS</p>'
    b += ('<ul class="lim"><li>%s</li></ul>' % check_line(check)) if check else '<p class="empty">Not checked yet. This sheet is a draft.</p>'
    return page.panel(letter, "What was proven", "proven, read, checked", b)


def check_line(check):
    n = check["fixed"]
    return esc("%s checked the facts at %s, and %s." % (check["by"], check["at"], "found nothing wrong" if not n else "fixed %d %s" % (n, "fact" if n == 1 else "facts")))


def facts_hash(sheet):
    """The sheet without check, in one fixed form, so check.hash ties the check to the facts it read."""
    rest = {k: v for k, v in sheet.items() if k != "check"}
    return hashlib.sha256(json.dumps(rest, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def read_check(sheet, writer):
    check = sheet.get("check")
    if check is None:
        return None
    obj(check, "check")
    sname(check.get("by"), "check.by")  # real text: a false must not read as a name and clear the draft mark
    sname(check.get("at"), "check.at")
    if not isinstance(check.get("fixed"), int) or isinstance(check["fixed"], bool) or check["fixed"] < 0:
        fail("check.fixed must be a whole number: how many facts the check corrected")
    if check.get("hash") != facts_hash(sheet):
        fail("check.hash does not match the sheet: a fact changed after the check, so check it again. Then put the hash from `sheet.py hash` in check.hash.")
    plain = lambda who: re.sub(r"^(?:the|a|an)\s+", "", str(who).strip().lower())
    if plain(check["by"]) == plain(writer):
        fail("check.by is the same as written_by. Someone other than the writer checks the sheet.")
    return check


def keep_ids_whole(body):
    """A ticket id such as t-23 must not break after its hyphen. Text only: never inside a tag or a diagram, where a span does not draw."""
    parts = re.split(r"(<svg\b.*?</svg>|<[^>]*>)", body, flags=re.S)
    parts[::2] = [TICKET_ID.sub(r'<span class="nb">\g<0></span>', s) for s in parts[::2]]
    return "".join(parts)


def build(sheet):
    obj(sheet, "sheet")
    title, as_of = txt(sheet.get("title"), "title"), sname(sheet.get("as_of"), "as_of (the snapshot's time; the sheet never reads the clock)")
    writer = sname(sheet.get("written_by"), "written_by")
    for s in lst(sheet.get("sources"), "sources (the run records this sheet was written from)"):
        if ".jsonl" in txt(s, "source").lower():
            fail("a session log is not a source: pastes in it can hold real names. Use state, timeline, tickets, reports and handoffs.")
    if not lst(sheet.get("proven"), "proven", 0) and not lst(sheet.get("traced"), "traced", 0):
        fail("say what was proven and what was only traced by reading")
    lst(sheet.get("traced"), "traced", 0)
    check = read_check(sheet, writer)
    tower = sheet.get("tower")
    if tower is not None and not page.ARTIFACT_URL.fullmatch(str(tower)):
        fail("tower must be the Tower's claude.ai artifact link")
    panels = lst(sheet.get("panels"), "panels", 1, MAX_PANELS)
    out, n = [], 0
    for k, p in enumerate(panels):
        obj(p, "panel")
        span = p.get("span", "s12")
        if span not in ("s5", "s7", "s12"):
            fail("panels[%d].span must be s5, s7 or s12" % k)
        parts = []
        for j, b in enumerate(lst(p.get("blocks"), "panels[%d].blocks" % k)):
            try:
                parts.append(block(b, n))
            except KitError as err:
                raise KitError("panels[%d].blocks[%d]: %s" % (k, j, err))
            n += 1
        out.append(page.panel(chr(ord("A") + k), txt(p.get("title"), "panels[%d].title" % k), p.get("meta", ""), '<div class="stk">%s</div>' % "".join(parts), span))
    stamp = '<span>Snapshot at %s. It does not update.</span>' % esc(as_of)
    if tower:
        stamp += '<a href="%s" target="_blank" rel="noopener">Open the live Tower</a>' % esc(tower)
    if check:
        stamp += "<span>%s</span>" % check_line(check)
    else:
        stamp += DRAFT
    cells = [("Run", sheet.get("run_date", "")), ("Snapshot at", as_of), ("Written by", writer), ("Checked by", "%s, %s" % (check["by"], check["at"]) if check else "Not checked")]
    body = '<h1 class="ct">Run sheet</h1><p class="sh-t">%s</p><div class="sh-m">%s</div>%s%s%s' % (
        esc(title), stamp, "".join(out), proof_panel(chr(ord("A") + len(panels)), sheet, check), page.title_cells("Run sheet", title, cells))
    return page.frame("Run sheet: " + title, keep_ids_whole(body) + (SWIPE_JS if 'class="swipe"' in body else ""), CSS)


# only a diagram wider than its box shows the swipe hint, and only on a phone (the CSS)
SWIPE_JS = ("<script>(function(){function f(){document.querySelectorAll('.stk > .swipe').forEach(function(h){var s=h.nextElementSibling;"
            "h.classList.toggle('on',!!s&&s.scrollWidth>s.clientWidth+1);});}f();addEventListener('resize',f);})();</script>")


# ---------- the render check ----------
MEASURE = """async () => {
  const de = document.documentElement, letter = e => (e.closest('.pa')?.querySelector('.pa-l')?.textContent) || '?';
  const m = {sideways: de.scrollWidth - de.clientWidth, wide: [], nohint: [], small: [], cut: [], broken: []};
  m.empty = ![...document.querySelectorAll('.pa-b')].some(p => p.getClientRects().length && p.innerText.trim());  // a hidden panel has no boxes, and its innerText still returns its words
  for (const i of document.images) {
    i.loading = 'eager';  // a lazy picture below the fold has not loaded yet
    await i.decode().catch(() => {});
    if (!i.naturalWidth) m.broken.push(letter(i));
  }
  for (const s of document.querySelectorAll('.scroll')) {
    if (s.scrollWidth <= s.clientWidth + 1) continue;
    m.wide.push(letter(s));
    const h = s.previousElementSibling;
    if (!(h && h.classList.contains('swipe') && getComputedStyle(h).display !== 'none')) m.nohint.push(letter(s));
  }
  for (const v of document.querySelectorAll('svg.kd')) {
    const box = v.viewBox.baseVal;
    if (v.getBoundingClientRect().width / box.width < %s) m.small.push(letter(v));
    for (const t of v.querySelectorAll('text')) {
      const b = t.getBBox();
      // the box counts the font's full height, and its top 5 px and bottom 3 px are mostly empty, so a kit label that close still reads
      if (b.x < box.x - 1 || b.x + b.width > box.x + box.width + 1 || b.y < box.y - 5 || b.y + b.height > box.y + box.height + 3) { m.cut.push(letter(v)); break; }
    }
  }
  return m;
}""" % MIN_SCALE


def render_problems(width, m, errors):
    """What is wrong at this width, from what the page measured. Panel letters only: this text goes to logs."""
    out = ["the page is empty: no panel has any words"] if m["empty"] else []
    if m.get("draft"):
        out.append("the page is a draft: no one has checked its facts")
    if m["sideways"] > 0:
        out.append("the page scrolls sideways by %d px" % m["sideways"])
    if errors:
        out.append("%d script errors" % errors)
    out += ["text is cut off in the diagram in panel %s" % x for x in m["cut"]]
    out += ["a picture in panel %s did not load" % x for x in m["broken"]]
    if width > PHONE:
        out += ["the diagram in panel %s is cut off inside its panel" % x for x in m["wide"]]
        out += ["the diagram in panel %s is too small to read" % x for x in m["small"]]
    else:
        out += ["the diagram in panel %s scrolls with no swipe hint" % x for x in m["nohint"]]
    return out


def render_check(file, shots):
    try:
        from playwright.sync_api import Error as BrowserError, sync_playwright
    except ImportError:
        raise ValueError("the render check needs Playwright. On this PC, run it with py -3.12")
    file, shots = Path(file), Path(shots)
    doc = file.read_text(encoding="utf-8")
    refuse_secrets([(doc, "the page file"), (html.unescape(doc), "the page file, as a browser shows it")])  # the file may have changed by hand after build
    shots.mkdir(parents=True, exist_ok=True)
    # the Artifact host supplies the document around the page. Keep this file beside the page, so its media loads.
    host = file.with_name(".render-" + file.name)
    host.write_text('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"></head><body>%s</body></html>' % doc, encoding="utf-8")
    failed = 0
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            for w, h in WIDTHS:
                ctx = browser.new_context(viewport={"width": w, "height": h}, is_mobile=w <= PHONE, has_touch=w <= PHONE)
                pg = ctx.new_page()
                errors = []
                pg.on("pageerror", lambda e: errors.append(e))
                pg.goto(host.resolve().as_uri())
                pg.evaluate("document.fonts.ready.then(() => true)")
                problems = render_problems(w, dict(pg.evaluate(MEASURE), draft=DRAFT in doc), len(errors))
                pg.screenshot(path=str(shots / ("sheet-%d.png" % w)), full_page=True)
                if w > PHONE:
                    pg.screenshot(path=str(shots / "sheet-card.png"))  # the Tower card's picture
                print("%s %d: %s" % ("FAIL" if problems else "PASS", w, "; ".join(problems) or "no sideways scroll, no script errors, no diagram cut off"))
                failed += bool(problems)
                ctx.close()
            browser.close()
    except BrowserError as e:  # its message holds the file:// path, and this text goes to logs
        raise ValueError("the browser failed (%s), so nothing was checked. Run it again." % type(e).__name__)
    finally:
        host.unlink(missing_ok=True)
    return failed


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("--sheet", required=True)
    b.add_argument("--out", required=True)
    r = sub.add_parser("render")
    r.add_argument("--file", required=True)
    r.add_argument("--shots", required=True)
    sub.add_parser("hash").add_argument("--sheet", required=True)
    a = ap.parse_args(argv)
    built = False
    try:
        if a.cmd == "render":
            failed = render_check(a.file, a.shots)
            if failed:
                raise SystemExit("sheet.py: the render check failed at %d width(s)" % failed)
            return
        sheet = json.loads(Path(a.sheet).read_text(encoding="utf-8-sig"))  # PowerShell's Out-File adds a BOM
        if a.cmd == "hash":
            print(facts_hash(sheet))
            return
        # first: a rule-break message below may quote the sheet's text. The whole file too: walk splits a name from its value.
        refuse_secrets(list(walk(sheet)) + [(json.dumps(sheet, ensure_ascii=False), "the sheet file")])
        doc = build(sheet)
        refuse_secrets([(doc, "the page")])
        out = Path(a.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        with open(out, "w", encoding="utf-8", newline="\n") as f:
            f.write(doc)
        built = True
    except OSError as e:  # never its path: a file name can hold an address, and this text goes to logs
        raise SystemExit("sheet.py: a file on the command line could not be read or written: %s" % (e.strerror or type(e).__name__))
    except (ValueError, AttributeError, KeyError, TypeError) as e:  # same set as page.py
        raise SystemExit("sheet.py: %s" % e)
    finally:  # a refused build leaves no older page behind, so a stale page cannot be published
        if a.cmd == "build" and not built and Path(a.out).resolve() != Path(a.sheet).resolve():
            try:
                Path(a.out).unlink(missing_ok=True)
            except OSError:
                pass


if __name__ == "__main__":
    main()


