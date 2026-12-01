"""fetch_text.py on pages and documents made here: an HTML page, a PDF with text, a PDF with only an image of
text (read by OCR), and the archive fallback with the network faked. Run from HQ:
    python -m pytest skills/content-intake/tests
Nothing touches the network; every file lives in a temp folder that is deleted at the end."""
import gzip
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import fetch_text as ft  # noqa: E402

try:
    import fitz  # PyMuPDF
except ImportError:
    fitz = None

BODY = " ".join(["The survey counted river levels at nine gauges across the valley."] * 30)
PAGE = f"""<html><head><title>Site | River levels</title>
<link rel="canonical" href="/news/river-levels-rise">
<meta property="og:site_name" content="Valley Gazette">
<script type="application/ld+json">{{"@graph": [{{"@type": "NewsArticle", "headline": "River levels rise",
 "datePublished": "2019-03-01", "author": [{{"name": "Ana Field"}}], "isAccessibleForFree": true}}]}}</script>
</head><body><nav>Home Sports Weather</nav>
<article><header><h1>River levels rise</h1></header>
<p>{BODY}</p><h2>What the gauges show</h2>
<ul><li>Gauge 4 rose 12 percent.</li></ul>
<p>See <a href="https://www.usgs.gov/report?utm_source=x">the survey</a>,
<a href="/files/full-report.pdf">our full report</a>, <a href="/sports">sports</a> and
<a href="https://cdn.example.com/v.mp4?sig=abc123&expires=99">a clip</a>.</p></article>
<footer>Copyright Valley Gazette</footer></body></html>"""


def make_pdf(path, lines_per_page, as_image=False):
    """A PDF with one page per list of lines; as_image=True keeps only a picture of the text (no text layer)."""
    doc = fitz.open()
    for lines in lines_per_page:
        page = doc.new_page()
        for i, line in enumerate(lines):
            page.insert_text((72, 100 + 30 * i), line, fontsize=16)
        if as_image:
            pix = page.get_pixmap(dpi=200)
            doc.delete_page(-1)
            doc.new_page().insert_image(fitz.Rect(0, 0, 595, 842), pixmap=pix)
    doc.save(path)


class Pages(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="t61-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_local_page_keeps_structure_dates_and_outbound_links(self):
        src = self.tmp / "river.html"
        src.write_text(PAGE, encoding="utf-8")
        meta = ft.intake(src, self.tmp / "out")
        text = (self.tmp / "out" / "text.md").read_text(encoding="utf-8")
        self.assertEqual(meta["evidence"], ft.PAGE)
        self.assertIn("# River levels rise", text)
        self.assertIn("## What the gauges show", text)          # a section to cite
        self.assertIn("- Gauge 4 rose 12 percent.", text)
        self.assertNotIn("Home Sports Weather", text)           # site chrome is left out
        self.assertNotIn("Copyright", text)
        self.assertEqual(meta["published"], "2019-03-01")
        self.assertEqual(meta["author"], "Ana Field")
        self.assertEqual(meta["site"], "Valley Gazette")
        self.assertEqual(meta["canonical_url"], "/news/river-levels-rise")
        urls = [link["url"] for link in meta["outbound_links"]]
        self.assertIn("https://www.usgs.gov/report", urls)      # tracking query stripped
        self.assertNotIn("/sports", " ".join(urls))             # the site's own pages are not sources
        saved = (self.tmp / "out" / "metadata.json").read_text(encoding="utf-8")
        self.assertEqual(ft.fetch.scan(saved + text), [])      # no signed link survives
        self.assertNotIn("sig=", saved + text)

    def test_moved_away_catches_a_dropped_slug_but_not_a_short_link(self):
        self.assertTrue(ft.moved_away("http://old.example/features/the-real-story-of-2016/",
                                      "https://news.example/politics"))
        self.assertFalse(ft.moved_away("https://a.example/engineering/building-effective-agents",
                                       "https://a.example/research/building-effective-agents"))
        self.assertFalse(ft.moved_away("https://bit.ly/3xYz", "https://somewhere.example/long-article-name"))
        self.assertFalse(ft.moved_away("https://bit.ly/ab-cd", "https://news.example/2019/03/river"))
        self.assertFalse(ft.moved_away("https://news.google.com/rss/articles/CBMiQWh0dHBzOi8vd3d3LmV4YW1wbGU",
                                       "https://paper.example/2019/03/river-levels-rise"))
        self.assertFalse(ft.moved_away("https://a.example/news/12345-river-levels", "https://a.example/news/river-levels"))
        self.assertFalse(ft.moved_away("https://a.example/news/caf%C3%A9-prices-rise", "https://a.example/café-prices-rise"))
        self.assertTrue(ft.moved_away("https://a.example/news/caf%C3%A9-prices-rise", "https://a.example/"))

    def test_form_wrapped_page_and_odd_charset_still_read(self):
        src = self.tmp / "aspnet.html"
        src.write_bytes(PAGE.replace("<body>", "<body><form id='aspnetForm'>").replace("</body>", "</form></body>")
                        .encode("utf-8"))
        meta = ft.intake(src, self.tmp / "out")
        self.assertEqual(meta["evidence"], ft.PAGE)
        self.assertGreater(meta["words"], 300)
        latin = '<html><head><meta charset="iso-8859-1"></head><body><p>Caf\xe9 prices rose.</p></body></html>'
        self.assertIn("Café", ft.decode(latin.encode("latin-1"), None))
        self.assertIn("prices", ft.decode(b"<p>prices</p>", "utf8mb4"))  # unknown name: no crash


def fake_web(routes):
    """http_get stand-in: the first route whose key is in the URL answers; anything else is a 404."""
    def get(url, timeout=30):
        for key, (status, ctype, body, final) in routes.items():
            if key in url:
                return final or url, status, ctype, "utf-8", body
        return url, 404, "", None, b""
    return get


class ArchiveFallback(unittest.TestCase):
    URL = "https://paper.example/2019/03/river-levels-rise"

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="t61-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_with(self, routes):
        with unittest.mock.patch.object(ft, "http_get", fake_web(routes)), \
                unittest.mock.patch.object(ft, "ARCHIVE_WAIT", 0):
            return ft.intake(self.URL, self.tmp / "out")

    def test_blocked_page_is_read_from_the_archive_and_labelled(self):
        cdx = json.dumps([["timestamp", "original"], ["20190302101500", self.URL]]).encode()
        meta = self.run_with({
            "cdx/search": (200, "application/json", cdx, None),
            "web.archive.org/web/20190302101500id_/": (200, "text/html", PAGE.encode(), None),
            "paper.example": (403, "", b"", None),
        })
        self.assertEqual(meta["evidence"], ft.ARCHIVED)
        self.assertEqual(meta["retrieved_from"], "Wayback capture 2019-03-02")
        self.assertIn("web.archive.org/web/20190302101500/", meta["archive_url"])
        self.assertIn("live page: HTTP 403", meta["failed"])
        self.assertIn("from the Wayback capture 2019-03-02", ft.evidence_line(meta))
        self.assertIn("## What the gauges show", (self.tmp / "out" / "text.md").read_text(encoding="utf-8"))

    def test_gzipped_archive_copy_is_unpacked_and_a_broken_one_is_not_read(self):
        # the Internet Archive can send a capture still gzipped; read as text, it is junk that passes as words
        cdx = json.dumps([["timestamp", "original"], ["20190302101500", self.URL]]).encode()
        routes = {"cdx/search": (200, "application/json", cdx, None),
                  "web.archive.org/web/20190302101500id_/": (200, "text/html", gzip.compress(PAGE.encode()), None),
                  "paper.example": (403, "", b"", None)}
        meta = self.run_with(routes)
        self.assertEqual(meta["evidence"], ft.ARCHIVED)
        self.assertIn("## What the gauges show", (self.tmp / "out" / "text.md").read_text(encoding="utf-8"))
        routes["web.archive.org/web/20190302101500id_/"] = (200, "text/html", gzip.compress(PAGE.encode())[:60], None)
        meta = self.run_with(routes)
        self.assertNotEqual(meta["evidence"], ft.ARCHIVED)
        self.assertIn("archive copy: compressed and could not be unpacked", meta["failed"])
        # a small gzip that unpacks past the cap is refused, not read into memory whole
        routes["web.archive.org/web/20190302101500id_/"] = (200, "text/html", gzip.compress(PAGE.encode()), None)
        with unittest.mock.patch.object(ft, "MAX_BYTES", 1500):
            meta = self.run_with(routes)
        self.assertIn("archive copy: larger than 0 MB unpacked, not read", meta["failed"])

    def test_rate_limited_archive_is_tried_once_more(self):
        calls = []
        cdx = json.dumps([["timestamp", "original"], ["20190302101500", self.URL]]).encode()

        def get(url, timeout=30):
            calls.append(url)
            if "cdx/search" in url:
                return url, 200, "application/json", "utf-8", cdx
            if "id_/" in url:
                return (url, 429, "", None, b"") if calls.count(url) == 1 else (url, 200, "text/html", "utf-8",
                                                                                 PAGE.encode())
            return url, 403, "", None, b""
        with unittest.mock.patch.object(ft, "http_get", get), unittest.mock.patch.object(ft, "ARCHIVE_WAIT", 0):
            meta = ft.intake(self.URL, self.tmp / "out")
        self.assertEqual(meta["evidence"], ft.ARCHIVED)

    def test_thin_page_with_no_capture_is_partial(self):
        thin = b"<html><body><article><p>Subscribe to keep reading.</p></article></body></html>"
        meta = self.run_with({
            "cdx/search": (200, "application/json", b"[]", None),
            "paper.example": (200, "text/html", thin, None),
        })
        self.assertEqual(meta["evidence"], ft.PARTIAL)
        self.assertIn("archive: no capture", meta["failed"])

    def test_archived_paywall_stub_does_not_count_as_archived_text(self):
        stub = b"<html><body><article><p>Subscribe now to keep reading this story today.</p></article></body></html>"
        cdx = json.dumps([["timestamp", "original"], ["20190302101500", self.URL]]).encode()
        meta = self.run_with({
            "cdx/search": (200, "application/json", cdx, None),
            "id_/": (200, "text/html", stub, None),
            "paper.example": (200, "text/html", b"<html><body><p>Subscribe.</p></body></html>", None),
        })
        self.assertEqual(meta["evidence"], ft.PARTIAL)

    def test_archive_lookup_error_page_is_a_failure_not_a_crash(self):
        meta = self.run_with({
            "cdx/search": (200, "text/html", b"<html>Service unavailable</html>", None),
            "paper.example": (403, "", b"", None),
        })
        self.assertEqual(meta["evidence"], ft.NOTHING)
        self.assertIn("archive lookup: reply was not JSON", meta["failed"])

    def test_non_http_source_is_refused(self):
        meta = ft.intake("file:///etc/passwd", self.tmp / "out")
        self.assertEqual(meta["evidence"], ft.NOTHING)
        self.assertTrue((self.tmp / "out" / "metadata.json").is_file())

    def test_redirect_to_a_section_page_is_not_the_article(self):
        front = f"<html><body><main><p>{BODY}</p></main></body></html>".encode()
        meta = self.run_with({
            "cdx/search": (200, "application/json", b"[]", None),
            "paper.example": (200, "text/html", front, "https://other.example/politics"),
        })
        self.assertEqual(meta["evidence"], ft.NOTHING)              # never the section page's text
        self.assertFalse((self.tmp / "out" / "text.md").exists())
        self.assertTrue(any("redirected away" in f for f in meta["failed"]))


@unittest.skipUnless(fitz, "PyMuPDF not installed")
class Documents(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="t61-"))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_text_pdf_keeps_the_original_and_page_markers(self):
        src = self.tmp / "report.pdf"
        make_pdf(src, [["Page one says the river rose."], ["Page two says the gauges held."]])
        meta = ft.intake(src, self.tmp / "out")
        text = (self.tmp / "out" / "text.md").read_text(encoding="utf-8")
        self.assertEqual(meta["evidence"], ft.DOC)
        self.assertEqual((meta["pages"], meta["ocr_pages"]), (2, []))
        self.assertIn("[p. 2]\n\nPage two says the gauges held.", text)
        self.assertEqual((self.tmp / "out" / "original.pdf").read_bytes(), src.read_bytes())

    def test_scan_page_ocr_cannot_read_makes_the_level_partial(self):
        src = self.tmp / "mixed.pdf"
        make_pdf(src, [["Page one has a real text layer."]])
        scan = self.tmp / "scan.pdf"
        make_pdf(scan, [["Page two is only a picture."]], as_image=True)
        doc = fitz.open(src)
        doc.insert_pdf(fitz.open(scan))
        doc.save(self.tmp / "both.pdf")
        with unittest.mock.patch.object(ft, "ocr", lambda images, failed: {}):  # OCR ran and read nothing
            meta = ft.intake(self.tmp / "both.pdf", self.tmp / "out")
        self.assertEqual(meta["evidence"], ft.DOC_GAPS)                  # never "full document text"
        self.assertEqual((meta["unread_pages"], meta["ocr_pages"]), ([2], []))
        shutil.rmtree(meta["page_images"], ignore_errors=True)
        # OCR ran and found nothing: a blank page, read; the document is not marked partial for it
        with unittest.mock.patch.object(ft, "ocr", lambda images, failed: {img: "" for img in images}):
            meta = ft.intake(self.tmp / "both.pdf", self.tmp / "out2")
        self.assertEqual((meta["evidence"], meta["unread_pages"]), (ft.DOC, []))
        shutil.rmtree(meta["page_images"], ignore_errors=True)

    def test_other_file_types_are_refused_not_misread(self):
        src = self.tmp / "notes.docx"
        src.write_bytes(b"PK\x03\x04 not a pdf")
        meta = ft.intake(src, self.tmp / "out")
        self.assertEqual(meta["evidence"], ft.NOTHING)
        self.assertFalse(list((self.tmp / "out").glob("original.*")))
        with unittest.mock.patch.object(ft, "http_get", fake_web(
                {"files.example": (200, "application/vnd.ms-excel", b"\xd0\xcf\x11\xe0", None)})):
            meta = ft.intake("https://files.example/sheet.xls", self.tmp / "out2")
        self.assertEqual(meta["evidence"], ft.NOTHING)
        self.assertTrue(any("unsupported content type" in f for f in meta["failed"]))

    @unittest.skipUnless(os.name == "nt" and shutil.which("powershell"), "Windows OCR only")
    def test_scanned_pdf_is_read_by_ocr_and_says_so(self):
        src = self.tmp / "scan.pdf"
        make_pdf(src, [["Quarterly report for the river survey", "Water levels rose 12 percent."]], as_image=True)
        self.assertEqual(fitz.open(src)[0].get_text().strip(), "")  # truly no text layer
        r = subprocess.run([sys.executable, "-I", HERE.parent / "fetch_text.py", src, "--out", self.tmp / "out"],
                           capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=300)
        meta = json.loads((self.tmp / "out" / "metadata.json").read_text(encoding="utf-8"))
        text = (self.tmp / "out" / "text.md").read_text(encoding="utf-8")
        self.assertEqual(meta["evidence"], ft.DOC_OCR)
        self.assertEqual(meta["ocr_pages"], [1])
        self.assertIn("[p. 1, OCR]", text)
        self.assertIn("river survey", text.lower())
        self.assertIn("Evidence: document text, partly or wholly by OCR (1 page, 1 by OCR)", r.stdout)
        shutil.rmtree(r.stdout.split("Page images (temp, not for git): ")[1].splitlines()[0], ignore_errors=True)


if __name__ == "__main__":
    unittest.main()


