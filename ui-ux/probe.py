"""The probe: opens each page in a real browser at the app's own size and
hands it to each probe check.

All the page code is here, so moving the probe onto the walkthrough skill
later changes this file only. Playwright is imported inside run_probes, never
at the top: the scan must run on a machine with no browser.

Each check gets a fresh browser context and page of its own, so one check
cannot disturb the next. It gets the real Playwright page: it may tap, wait
for a part, reload, emulate reduced motion, or hold a request with
page.route() and reload, all inside its own file.
"""
from __future__ import annotations

from dataclasses import dataclass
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


@dataclass
class Run:
    """What a probe check knows besides its page."""

    label: str   # the page as the builder named it
    url: str     # the URL the page was opened at
    app: str     # the kind of app: phone, desk or another word


def page_url(page: str) -> str:
    if "://" in page:
        return page
    return Path(page).resolve().as_uri()


def size_text(app: str) -> str:
    vp = SIZES.get(app, SIZES["desk"])["viewport"]
    return f"{vp['width']}x{vp['height']}"


def _not_measured(checks, pages, why: str) -> list[Finding]:
    return [Finding(c.line, NOT_MEASURED, {"page": p}, note=why) for p in pages for c in checks]


def run_probes(pages: list[str], app: str, checks) -> tuple[list[Finding], list[str]]:
    """checks: loaded checks with a probe part. Returns the findings and one
    note per page that failed to load."""
    if not pages or not checks:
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
                for label in pages:
                    run = Run(label, page_url(label), app)
                    for c in checks:
                        found, why = _probe_one(browser, run, c)
                        findings += found
                        if why and not any(f.startswith(f"failed load: {label}:") for f in failed):
                            failed.append(f"failed load: {label}: {why}")
            finally:
                browser.close()
    except Exception as exc:
        return _not_measured(checks, pages, f"the browser failed ({exc!r})"), failed
    return findings, failed


def _probe_one(browser, run: Run, check) -> tuple[list[Finding], str]:
    """One check on one page, in a context of its own. Returns (findings, why the load failed)."""
    context = browser.new_context(**SIZES.get(run.app, SIZES["desk"]))
    try:
        page = context.new_page()
        try:
            why = _load(page, run.url)
        except Exception as exc:  # one bad page spoils no other page
            why = str(exc).splitlines()[0]
        if why:
            return [Finding(check.line, NOT_MEASURED, {"page": run.label},
                            note="the page failed to load")], why
        try:
            return list(check.module.measure(page, run)), ""
        except Exception as exc:  # never a pass
            return [Finding(check.line, NOT_MEASURED, {"page": run.label},
                            note=f"check {check.name} broke: {exc!r}")], ""
    finally:
        context.close()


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
