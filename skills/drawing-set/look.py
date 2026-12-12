"""Look at a built drawing set page the way Dom will: desktop, phone and dark mode.

python look.py PAGE.html --out SHOTS_DIR [--chrome PATH]

For each mode it screenshots every sheet (figure.sheet) and the top of the page, then prints PASS or
FAIL with the reasons: a script or console error, or the page itself scrolling sideways (a wide sheet
must scroll inside its own frame). Exit code 1 if any mode fails. Open the screenshots and look for
overlapping labels and clipped text yourself: no script can judge those.

Fonts come from Google Fonts. If they can't be reached, that is said once and is not a failure.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

MODES = (("desktop", 1320, 900, "light"), ("phone", 390, 844, "light"), ("dark", 1320, 900, "dark"))
FONT_HOSTS = ("fonts.googleapis.com", "fonts.gstatic.com")


def look(page_file, out, chrome=None) -> int:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("look.py needs Playwright for Python: pip install playwright", file=sys.stderr)
        return 2
    page_file, out = Path(page_file).resolve(), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    failed = 0
    fonts_missing = False
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=chrome) if chrome else p.chromium.launch()
        for name, w, h, scheme in MODES:
            phone = w < 500
            ctx = browser.new_context(viewport={"width": w, "height": h}, color_scheme=scheme, is_mobile=phone, has_touch=phone)
            pg = ctx.new_page()
            errors = []
            font_fail = []

            def on_console(msg):
                if msg.type != "error":
                    return
                if any(f in (msg.location or {}).get("url", "") for f in FONT_HOSTS):
                    font_fail.append(msg.location["url"])  # a font that could not load is noted, not failed
                    return
                errors.append("console error: %s" % msg.text[:200])

            pg.on("pageerror", lambda e: errors.append("script error: %s" % str(e)[:200]))
            pg.on("console", on_console)
            pg.on("requestfailed", lambda r: any(f in r.url for f in FONT_HOSTS) and font_fail.append(r.url))
            pg.goto(page_file.as_uri())
            pg.evaluate("document.fonts.ready.then(() => true)")
            fonts_missing = fonts_missing or bool(font_fail)
            m = pg.evaluate("({iw: innerWidth, sw: document.documentElement.scrollWidth, sheets: document.querySelectorAll('figure.sheet').length})")
            problems = list(errors)
            if m["sw"] > m["iw"]:
                problems.append("the page scrolls sideways (%dpx wide in a %dpx window)" % (m["sw"], m["iw"]))
            if not m["sheets"]:
                problems.append("no sheets on the page")
            pg.screenshot(path=str(out / ("%s-top.png" % name)))
            sheets = pg.locator("figure.sheet")
            for i in range(m["sheets"]):
                sheets.nth(i).screenshot(path=str(out / ("%s-%d.png" % (name, i + 1))))
            print("%s %s %dx%d: %s" % ("FAIL" if problems else "PASS", name, w, h,
                                       "; ".join(problems) or "%d sheets and tables, no errors, no sideways page scroll" % m["sheets"]))
            failed += bool(problems)
            ctx.close()
        browser.close()
    if fonts_missing:
        print("note: Google Fonts could not be reached, so the screenshots use fallback fonts")
    print("screenshots: %s" % out)
    return 1 if failed else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("page", help="the built page, such as out/index.html")
    ap.add_argument("--out", required=True, help="folder for the screenshots")
    ap.add_argument("--chrome", help="a Chromium to use when Playwright's own is not installed")
    a = ap.parse_args(argv)
    return look(a.page, a.out, a.chrome)


if __name__ == "__main__":
    sys.exit(main())
