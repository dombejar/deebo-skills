"""The probe: opens each page in a real browser at the app's own size and
hands it to each probe check.

All the page code is here, so moving the probe onto the walkthrough skill
later changes this file only. Playwright is imported inside run_probes, never
at the top: the scan must run on a machine with no browser.
"""
from __future__ import annotations

from pathlib import Path

from uiux_core import NOT_MEASURED, Finding

# The app's own size. An app of another kind gets the desk size.
SIZES = {
    "phone": {"viewport": {"width": 375, "height": 812}, "is_mobile": True, "has_touch": True,
              "device_scale_factor": 2},
    "desk": {"viewport": {"width": 1440, "height": 900}},
}
LOAD_TIMEOUT_MS = 30_000

# A page with nothing on it is a failed load, not a clean page.
HAS_CONTENT = """() => {
  const b = document.body;
  if (!b) return false;
  if ((b.innerText || '').trim()) return true;
  return !!b.querySelector('img, svg, canvas, video, input, button, select, textarea, iframe');
}"""


def page_url(page: str) -> str:
    if "://" in page:
        return page
    return Path(page).resolve().as_uri()


def size_text(app: str) -> str:
    vp = SIZES.get(app, SIZES["desk"])["viewport"]
    return f"{vp['width']}x{vp['height']}"


class PageView:
    """What a probe check may touch: the page's label, the app kind, and evaluate()."""

    def __init__(self, page, label: str, app: str):
        self._page = page
        self.label = label
        self.app = app

    def evaluate(self, js: str, arg=None):
        return self._page.evaluate(js, arg)


def _not_measured(checks, pages, why: str) -> list[Finding]:
    return [Finding(c.line, NOT_MEASURED, {"page": p}, note=why) for p in pages for c in checks]


def run_probes(pages: list[str], app: str, checks) -> tuple[list[Finding], list[str]]:
    """Returns the findings and one note per page that failed to load."""
    if not pages:
        return [], []
    try:
        from playwright.sync_api import sync_playwright
    except ImportError as exc:
        return _not_measured(checks, pages, f"playwright is not installed ({exc})"), []

    findings: list[Finding] = []
    failed: list[str] = []
    try:
        with sync_playwright() as pw:
            try:
                browser = pw.chromium.launch()
            except Exception as exc:
                why = f"no browser: playwright could not start Chromium ({str(exc).splitlines()[0]})"
                return _not_measured(checks, pages, why), []
            try:
                context = browser.new_context(**SIZES.get(app, SIZES["desk"]))
                for label in pages:
                    page = context.new_page()
                    try:
                        try:
                            why = _load(page, page_url(label))
                        except Exception as exc:  # one bad page spoils no other page
                            why = str(exc).splitlines()[0]
                        if why:
                            failed.append(f"failed load: {label}: {why}")
                            findings += _not_measured(checks, [label], "the page failed to load")
                            continue
                        view = PageView(page, label, app)
                        for c in checks:
                            try:
                                findings.extend(c.module.measure(view))
                            except Exception as exc:  # never a pass
                                findings.append(Finding(c.line, NOT_MEASURED, {"page": label},
                                                        note=f"check {c.name} broke: {exc!r}"))
                    finally:
                        page.close()
            finally:
                browser.close()
    except Exception as exc:
        return _not_measured(checks, pages, f"the browser failed ({exc!r})"), failed
    return findings, failed


def _load(page, url: str) -> str:
    """Opens the page. Returns why it failed to load, or "" when it loaded."""
    try:
        resp = page.goto(url, wait_until="load", timeout=LOAD_TIMEOUT_MS)
    except Exception as exc:
        return str(exc).splitlines()[0]
    if resp is not None and resp.status >= 400:
        return f"HTTP {resp.status}"
    try:
        has_content = page.evaluate(HAS_CONTENT)
    except Exception:
        # The page moved on (a redirect) while we looked. Wait for it once.
        page.wait_for_load_state("load", timeout=LOAD_TIMEOUT_MS)
        has_content = page.evaluate(HAS_CONTENT)
    if not has_content:
        return "the page has nothing on it"
    return ""
