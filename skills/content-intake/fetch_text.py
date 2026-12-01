"""Content intake, the fixed steps for a text drop: a webpage, an article or a document (PDF).

Run:  python -I fetch_text.py <link or local file> [--out DIR]

--out is the evidence folder (default: a new temp folder). It gets:
  text.md        the text. A page keeps its headings as markdown headings, so it can be cited by section.
                 A document gets a "[p. N]" line before each page, so it can be cited by page number.
  original.pdf   a PDF's original file (a link is downloaded, a local file copied). PDF and HTML only.
  metadata.json  allowlisted facts: canonical URL, title, author, site, dates, outbound links, where the text
                 came from (live or an archive capture), pages, outline, OCR'd pages, evidence and failures.
A page that is unreachable, blocked or behind a paywall is read from the Internet Archive's newest capture,
and the evidence level says so. A page's raw HTML is never saved: it can hold session state. A document page
with no text layer is read by OCR (Windows' built-in engine); its page images go to a temp folder, not --out.
The last line printed is the evidence line. Exit 0 unless nothing was retrieved.
"""
import argparse
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from html.parser import HTMLParser
from pathlib import Path

HERE = Path(__file__).resolve().parent
_spec = importlib.util.spec_from_file_location("intake_fetch", HERE / "fetch.py")
fetch = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fetch)  # scan, clean_url, clean_text and the levels, shared with the video script

# Evidence levels, best first. The skill text quotes them as they are.
PAGE = "full page text"
ARCHIVED = "archived page text"
PARTIAL = "partial page text (paywall or block, no archived copy)"
DOC = "full document text"
DOC_OCR = "document text, partly or wholly by OCR"
DOC_GAPS = "partial document text (some scanned pages unread)"
NO_TEXT = "document with no text layer, OCR failed"
NOTHING = fetch.NOTHING

THIN = 150          # fewer words than this on a live page reads as a paywall or block: try the archive
MIN_CHARS = 25      # a document page with less text than this has no real text layer: OCR it
MAX_BYTES = 60_000_000
ARCHIVE_WAIT = 8    # seconds before the one retry when the Internet Archive says "too many requests"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
REMOVED = "[removed by the credential scan]"


def http_get(url, timeout=30):
    """(final url, status, content type, charset, body). An HTTP error comes back with its status and no body;
    a network error raises. No cookies are kept or sent."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.geturl(), r.status, r.headers.get_content_type(), r.headers.get_content_charset(), \
                r.read(MAX_BYTES)
    except urllib.error.HTTPError as e:
        return url, e.code, "", None, b""


def get(url, label, failed):
    """http_get, with any failure noted in `failed`. None unless a body came back."""
    for attempt in (1, 2):
        try:
            final, status, ctype, charset, body = http_get(url)
        except Exception as e:  # DNS, refused, timeout, TLS: the page is unreachable
            failed.append(f"{label}: {fetch.clean_text(str(getattr(e, 'reason', e)))[-160:]}")
            return None
        if status not in (429, 503) or "archive.org" not in url or attempt == 2:
            break
        time.sleep(ARCHIVE_WAIT)  # the Internet Archive rate-limits bursts; one slow retry usually gets through
    if status >= 400 or not body:
        failed.append(f"{label}: HTTP {status}" if status >= 400 else f"{label}: empty reply")
        return None
    if len(body) >= MAX_BYTES:  # read() stopped at the cap: a cut-off file must not pass as the whole one
        failed.append(f"{label}: larger than {MAX_BYTES // 1_000_000} MB, not read")
        return None
    if body[:2] == b"\x1f\x8b":  # still gzipped (the Internet Archive sends some captures so): junk if read as text
        d = zlib.decompressobj(31)  # 31: gzip header; the cap holds for the unpacked size too
        try:
            body = d.decompress(body, MAX_BYTES)
        except zlib.error:
            body = b""
        if d.unconsumed_tail:
            failed.append(f"{label}: larger than {MAX_BYTES // 1_000_000} MB unpacked, not read")
            return None
        if not d.eof or not body:  # cut off or corrupt
            failed.append(f"{label}: compressed and could not be unpacked")
            return None
    return final, ctype, charset, body


def archive_capture(url, failed):
    """(capture url, YYYY-MM-DD, (final, ctype, charset, body)) for the Internet Archive's newest capture
    that returned 200, or None."""
    q = "https://web.archive.org/cdx/search/cdx?" + urllib.parse.urlencode(
        {"url": fetch.clean_url(url), "output": "json", "filter": "statuscode:200", "limit": "-1",
         "fl": "timestamp,original"})
    got = get(q, "archive lookup", failed)
    try:
        rows = json.loads(got[3]) if got else []
    except ValueError:  # an error page served with status 200
        failed.append("archive lookup: reply was not JSON")
        return None
    if len(rows) < 2:  # row 0 is the header
        if got:
            failed.append("archive: no capture")
        return None
    ts, original = rows[-1]
    raw = get(f"https://web.archive.org/web/{ts}id_/{original}", "archive copy", failed)  # id_: no toolbar
    return (f"https://web.archive.org/web/{ts}/{original}", f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}", raw) if raw else None


def _segments(url):
    return [s for s in urllib.parse.unquote(urllib.parse.urlparse(url).path).split("/") if s]


def moved_away(requested, landed):
    """True when a redirect dropped the article: a deep link (two or more path parts, ending in an article-like
    slug) landed on a home or section page (at most one path part) that does not hold the slug. A shut-down
    site that sends every old link to its front page is the case this catches. Short links, Google News links
    and slug renames land deep, so they are never caught."""
    req, got = _segments(requested), _segments(landed)
    if len(req) < 2 or len(got) > 1:
        return False
    slug = re.sub(r"\.(s?html?|php|aspx?)$", "", req[-1], flags=re.I).lower()
    looks_like_article = "-" in slug or "_" in slug or len(slug) >= 16
    return looks_like_article and slug not in "/".join(got).lower()


TEXT_TYPES = {"text/html", "application/xhtml+xml", "text/plain", ""}  # what read_page can parse


def is_pdf(ctype, body):
    return ctype == "application/pdf" or body[:5] == b"%PDF-"


# ---------- pages ----------

HEADINGS = {f"h{i}" for i in range(1, 7)}
BLOCKS = HEADINGS | {"p", "div", "li", "blockquote", "pre", "td", "th", "dd", "dt", "figcaption", "section",
                     "article", "main", "tr", "table", "ul", "ol", "br", "header"}
# not "form": ASP.NET and some CMS pages wrap the whole body in one
SKIP = {"script", "style", "noscript", "nav", "aside", "footer", "svg", "template", "iframe", "button", "select",
        "dialog"}


class PageParser(HTMLParser):
    """Blocks of text (heading, list item, quote or paragraph), links, meta tags and JSON-LD. A block or link
    inside <article> or <main> is marked, so the body can be told from the site's chrome."""

    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base, self.region, self.skipping = base, 0, []
        self.blocks, self.links, self.meta, self.ld, self.times = [], [], {}, [], []
        self.title, self.canonical, self.buf, self.tag, self.a = "", None, [], "p", None
        self.in_title = self.in_ld = False

    def flush(self):
        text = " ".join("".join(self.buf).split())
        if text:
            self.blocks.append((self.region > 0, self.tag, text))
        self.buf = []

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if tag == "meta":
            key = (a.get("property") or a.get("name") or a.get("itemprop") or "").lower()
            if key and a.get("content"):
                self.meta.setdefault(key, a["content"])
        elif tag == "link" and "canonical" in a.get("rel", "").lower().split():
            self.canonical = self.canonical or a.get("href")
        elif tag == "title":
            self.in_title = True
        elif tag == "script" and "ld+json" in a.get("type", ""):
            self.in_ld, self.ldbuf = True, []
        elif tag == "time" and a.get("datetime"):
            self.times.append(a["datetime"])
        if tag in SKIP or (tag == "header" and not self.region):  # a header inside the article holds its title
            self.skipping.append(tag)
            return
        if self.skipping:
            return
        if tag in ("article", "main"):
            self.region += 1
        if tag in BLOCKS:
            self.flush()
            self.tag = tag if tag in HEADINGS or tag in ("li", "blockquote", "pre") else "p"
        elif tag == "a" and a.get("href"):
            self.a = [self.region > 0, urllib.parse.urljoin(self.base, a["href"]), []]

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        elif tag == "script" and self.in_ld:
            self.in_ld = False
            self.ld.append("".join(self.ldbuf))
        if self.skipping:
            if tag == self.skipping[-1]:
                self.skipping.pop()
            return
        if tag in BLOCKS:
            self.flush()
            self.tag = "p"
        if tag in ("article", "main"):
            self.region = max(0, self.region - 1)
        elif tag == "a" and self.a:
            self.links.append((self.a[0], self.a[1], " ".join("".join(self.a[2]).split())))
            self.a = None

    def handle_data(self, data):
        if self.in_title:
            self.title += data
            return  # the title is a fact, not a body line
        if self.in_ld:
            self.ldbuf.append(data)
        if self.skipping:
            return
        self.buf.append(data)
        if self.a:
            self.a[2].append(data)


def _ld_values(texts):
    """{key: first value} over every JSON-LD object (nested and @graph ones too)."""
    out, todo = {}, []
    for t in texts:
        try:
            todo.append(json.loads(t))
        except ValueError:
            pass
    while todo:
        o = todo.pop(0)
        if isinstance(o, list):
            todo.extend(o)
        elif isinstance(o, dict):
            for k, v in o.items():
                if isinstance(v, (dict, list)):
                    todo.append(v)
                out.setdefault(k, v)
    return out


def _name(v):
    """A JSON-LD author or publisher (a string, an object or a list of them) as plain names."""
    items = v if isinstance(v, list) else [v]
    names = [i.get("name") if isinstance(i, dict) else i for i in items]
    return ", ".join(n for n in names if isinstance(n, str) and n) or None


def read_page(html, base):
    """(text.md body, facts dict, word count) for one HTML page."""
    p = PageParser(base)
    p.feed(html)
    p.flush()
    ld, m = _ld_values(p.ld), p.meta
    # the body is the <article>/<main> blocks when they carry the text; otherwise every block
    inside = [b for b in p.blocks if b[0]]
    body_only = sum(len(b[2].split()) for b in inside) >= 100
    blocks = inside if body_only else p.blocks
    lines, words = [], 0
    for _, tag, text in blocks:
        line = ("#" * int(tag[1]) + " " if tag in HEADINGS else
                "- " if tag == "li" else "> " if tag == "blockquote" else "") + text
        if not lines or lines[-1] != line:
            lines.append(line)
            words += len(text.split())
    host = urllib.parse.urlparse(base).netloc.lower()
    links, seen = [], set()
    for in_body, url, text in p.links:
        if (body_only and not in_body) or not url.startswith("http"):
            continue
        url = fetch.clean_url(url)
        same_site = urllib.parse.urlparse(url).netloc.lower() == host
        if url in seen or (same_site and not url.lower().endswith(".pdf")):  # off-site sources, or own reports
            continue
        seen.add(url)
        links.append({"text": text[:120], "url": url})
    free = ld.get("isAccessibleForFree")
    facts = {
        "title": m.get("og:title") or ld.get("headline") or " ".join(p.title.split()) or None,
        "canonical_url": urllib.parse.urljoin(base, p.canonical or m.get("og:url") or base),
        "site": m.get("og:site_name") or _name(ld.get("publisher")),
        "author": m.get("author") or _name(ld.get("author")),
        "published": m.get("article:published_time") or ld.get("datePublished") or m.get("date")
                     or m.get("citation_publication_date") or m.get("dc.date") or (p.times[0] if p.times else None),
        "modified": m.get("article:modified_time") or ld.get("dateModified"),
        "description": m.get("og:description") or m.get("description"),
        "free_to_read": None if free is None else str(free).lower() == "true",
        "outbound_links": links[:100],
    }
    return "\n\n".join(lines), facts, words


def decode(body, charset):
    """The page as text: the header's charset, else the page's own <meta charset>, else UTF-8."""
    if not charset:
        m = re.search(rb"""charset=["']?([\w-]+)""", body[:4096], re.I)
        charset = m.group(1).decode() if m else None
    try:
        return body.decode(charset or "utf-8", errors="replace")
    except LookupError:  # a charset name Python does not know (utf8mb4, x-user-defined)
        return body.decode("utf-8", errors="replace")


# ---------- documents ----------

def _pdf_date(s):
    """PDF 'D:20190301120000Z' as '2019-03-01'; anything else as it is."""
    m = re.match(r"D:(\d{4})(\d{2})?(\d{2})?", s or "")
    return "-".join(g for g in m.groups() if g) if m else (s or None)


def ocr(images, failed):
    """{image: text} by Windows' built-in OCR. Empty, with the reason in `failed`, when it cannot run."""
    ps = shutil.which("powershell")
    if not ps:
        # shortcut: Windows OCR only; on a Mac, add tesseract or Vision here when a Mac session reads scans
        failed.append("OCR: Windows OCR is not available on this machine")
        return {}
    for i in range(0, len(images), 40):  # batches keep a long scan under Windows' command-line limit
        r = fetch.run([ps, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File",
                       HERE / "ocr.ps1", *images[i:i + 40]], 900)
        if r.returncode:
            failed.append("OCR: " + fetch.why(r))
    out = {}
    for img in images:
        txt = Path(str(img) + ".txt")
        if txt.is_file():
            out[img] = txt.read_text(encoding="utf-8")
    return out


def read_document(data, suffix, failed):
    """(text.md body, facts dict, word count, pages image folder or None). OCR runs on pages with no text."""
    try:
        import fitz  # PyMuPDF; only a document drop needs it
    except ImportError:
        failed.append("document: PyMuPDF is not installed in this Python")
        return "", {}, 0, None
    try:
        doc = fitz.open(stream=data, filetype=suffix.lstrip(".") or "pdf")
    except Exception as e:
        failed.append(f"document: cannot open ({str(e)[-120:]})")
        return "", {}, 0, None
    if doc.needs_pass:
        failed.append("document: password protected")
        return "", {}, 0, None
    texts = [page.get_text("text", sort=True).strip() for page in doc]
    need = [i for i, t in enumerate(texts) if len(t) < MIN_CHARS]
    img_dir = None
    if need:
        img_dir = Path(tempfile.mkdtemp(prefix="intake-pages-"))
        images = []
        for i in need:
            img = img_dir / f"page-{i + 1:03d}.png"
            # 216 dpi, or less for a large page: Windows OCR refuses an image over 10000 px on a side
            dpi = min(216, int(9000 * 72 / max(doc[i].rect.width, doc[i].rect.height, 1)))
            doc[i].get_pixmap(dpi=dpi).save(img)
            images.append(img)
        got = ocr(images, failed)
        done = 0
        for i, img in zip(need, images):
            t = got.get(img, "").strip()
            if t:
                texts[i], done = t, done + 1
        if done < len(need) and got:
            failed.append(f"OCR: no text on {len(need) - done} of {len(need)} pages")
        unread = [i + 1 for i, img in zip(need, images) if img not in got]  # OCR failed; a blank page is read
        need = [i for i, img in zip(need, images) if got.get(img, "").strip()]  # pages that really are OCR text
    else:
        unread = []
    meta = doc.metadata or {}
    facts = {
        "title": meta.get("title") or None,
        "author": meta.get("author") or None,
        "created": _pdf_date(meta.get("creationDate")),
        "modified": _pdf_date(meta.get("modDate")),
        "pages": len(texts),
        "ocr_pages": [i + 1 for i in need],
        "unread_pages": unread,
        "outline": [[lvl, title, page] for lvl, title, page in doc.get_toc()][:200],
    }
    ocr_set = set(need)
    parts = [f"[p. {i + 1}{', OCR' if i in ocr_set else ''}]\n\n{t}" for i, t in enumerate(texts)]
    words = sum(len(t.split()) for t in texts)
    return "\n\n".join(parts), facts, words, img_dir


# ---------- the run ----------

def scrub(v):
    """Every string with URL queries removed; one the credential scan still flags is replaced."""
    if isinstance(v, str):
        v = fetch.clean_text(v)
        return REMOVED if fetch.scan(v) else v
    if isinstance(v, list):
        return [scrub(x) for x in v]
    if isinstance(v, dict):
        return {k: scrub(x) for k, x in v.items()}
    return v


def clean_body(text, failed):
    """text.md with URL queries removed and any line the credential scan flags taken out."""
    lines = fetch.clean_text(text).splitlines()
    flagged = {n for n, _, _ in fetch.scan("\n".join(lines))}
    if flagged:
        failed.append(f"credential scan: {len(flagged)} line(s) taken out of the text")
    return "\n".join(REMOVED if n in flagged else line for n, line in enumerate(lines, 1))


def intake(source, out):
    """Run every step; return the metadata dict (also written to out/metadata.json)."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for old in ["text.md", "metadata.json", *out.glob("original.*")]:  # never leave an earlier run's outputs
        (out / old).unlink(missing_ok=True)
    failed, meta, body, words, img_dir = [], {}, "", 0, None
    local = Path(source).is_file()
    meta["source"] = Path(source).name if local else source  # a file name only: no local path is saved
    if not local and not re.match(r"https?://", str(source), re.I):  # never file://, ftp:// or a typo'd path
        meta.update(evidence=NOTHING, failed=["source: not a file here and not an http(s) link"], words=0)
        meta["source"] = scrub(meta["source"])
        (out / "metadata.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return {**meta, "page_images": None}

    def document(data, suffix):
        nonlocal body, words, img_dir
        (out / f"original{suffix}").write_bytes(data)
        body, facts, words, img_dir = read_document(data, suffix, failed)
        meta.update(facts)
        if not words:
            return NO_TEXT if facts.get("pages") else NOTHING
        if facts.get("unread_pages"):  # never "full" with blank scanned pages in text.md
            return DOC_GAPS
        return DOC_OCR if facts.get("ocr_pages") else DOC

    if local:
        data, suffix = Path(source).read_bytes(), Path(source).suffix.lower()
        meta["retrieved_from"] = "local file"
        if suffix in (".html", ".htm"):
            body, facts, words = read_page(decode(data, None), "")
            meta.update(facts)
            meta["canonical_url"] = facts["canonical_url"] or None
            level = PAGE if words else NOTHING
        elif data[:5] == b"%PDF-":
            level = document(data, ".pdf")
        else:  # shortcut: PDF and HTML only; add Word or EPUB here when Dom drops one
            failed.append(f"unsupported file type: {suffix or 'no suffix'} (PDF and HTML only)")
            level = NOTHING
    else:
        live = get(source, "live page", failed)
        page = None
        if live and is_pdf(live[1], live[3]):
            meta["retrieved_from"] = "live"
            level = document(live[3], ".pdf")
        elif live and live[1] not in TEXT_TYPES:
            failed.append(f"unsupported content type: {live[1]} (PDF and HTML only)")
            level = NOTHING
        else:
            if live:
                page = read_page(decode(live[3], live[2]), live[0])
                if moved_away(source, live[0]):
                    failed.append(f"live page: redirected away from the article, to {fetch.clean_url(live[0])}")
                    page = None  # that text is some other page; it must not stand in as a partial read
                elif page[1]["free_to_read"] is False:
                    failed.append("live page: marked as not free to read (paywall)")
                elif page[2] < THIN:
                    failed.append(f"live page: only {page[2]} words (paywall, block or a script-only page)")
            if page and page[2] >= THIN and page[1]["free_to_read"] is not False:
                meta["retrieved_from"] = "live"
                (body, facts, words), level = page, PAGE
                meta.update(facts)
            else:
                cap = archive_capture(source, failed)
                if cap and is_pdf(cap[2][1], cap[2][3]):
                    meta["retrieved_from"] = f"Wayback capture {cap[1]}"
                    meta["archive_url"] = cap[0]
                    level = document(cap[2][3], ".pdf")  # the evidence line names the capture
                else:
                    archived = read_page(decode(cap[2][3], cap[2][2]), source) if cap else None
                    # an archived paywall stub is no better than the live one
                    if archived and archived[2] >= THIN and archived[1]["free_to_read"] is not False \
                            and archived[2] > (page[2] if page else 0):
                        (body, facts, words), level = archived, ARCHIVED
                        meta.update(facts, retrieved_from=f"Wayback capture {cap[1]}", archive_url=cap[0])
                    elif page and page[2]:
                        (body, facts, words), level = page, PARTIAL
                        meta.update(facts, retrieved_from="live")
                    else:
                        level = NOTHING
    meta["words"] = words
    if body:
        (out / "text.md").write_text(clean_body(body, failed) + "\n", encoding="utf-8")
    meta["evidence"], meta["failed"] = level, failed
    meta = scrub(meta)
    text = json.dumps(meta, indent=2, ensure_ascii=False)
    if fetch.scan(text):  # scrub should have caught it; never write a flagged file
        raise SystemExit("metadata failed the credential scan; nothing written")
    (out / "metadata.json").write_text(text + "\n", encoding="utf-8")
    meta["page_images"] = str(img_dir) if img_dir else None  # printed for the agent, never saved
    return meta


def evidence_line(meta):
    bits = []
    if meta.get("pages"):
        n = len(meta.get("ocr_pages") or [])
        bits.append(f"{meta['pages']} page{'s' * (meta['pages'] != 1)}" + (f", {n} by OCR" if n else ""))
    elif meta.get("words"):
        bits.append(f"{meta['words']} words")
    if str(meta.get("retrieved_from", "")).startswith("Wayback"):
        bits.append("from the " + meta["retrieved_from"])
    extra = f" ({'; '.join(bits)})" if bits else ""
    return f"Evidence: {meta['evidence']}{extra}. Failed: {'; '.join(meta['failed']) or 'none'}."


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("source", help="a link to a page, article or PDF, or a local PDF or HTML file")
    ap.add_argument("--out", help="evidence folder (default: a new temp folder)")
    a = ap.parse_args(argv)
    out = Path(a.out) if a.out else Path(tempfile.mkdtemp(prefix="intake-"))
    meta = intake(a.source, out)
    print(f"Evidence folder: {out}")
    if meta["page_images"]:
        print(f"Page images (temp, not for git): {meta['page_images']}")
    print(evidence_line(meta))
    return 1 if meta["evidence"] == NOTHING else 0


if __name__ == "__main__":
    sys.exit(main())


