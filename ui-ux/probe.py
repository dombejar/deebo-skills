"""The probe: opens each page in a real browser at the app's own size and
hands it to each probe check.

All the page code is here, so moving the probe onto the walkthrough skill
later changes this file only.

A project's own click tests use this same file (ticket 195). At the point a
click test wants checked, it saves its cookies and storage and runs:

  python ui-ux/probe.py --app phone --page <url> --state <storage.json> --out <result.json>

The probe opens the page again at that address, with that storage, runs the
probe checks, and saves a result file. `check.py --result <result.json>`
reads it and gives the verdict a probe run on the page gives. A result file
names the probe that made it; one from an older probe is refused.

Playwright is imported inside run_probes, never at the top: the scan must
run on a machine with no browser.

Each check gets a fresh browser context and page of its own, so one check
cannot disturb the next. It gets the real Playwright page: it may tap, wait
for a part, reload, emulate reduced motion, or hold a request with
page.route() and reload, all inside its own file.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

if __name__ == "__main__":   # run on its own by a click test, with python -I
    import sys
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from uiux_core import NOT_MEASURED, Finding, collect

# The app's own size. An app of another kind gets the desk size.
SIZES = {
    "phone": {"viewport": {"width": 375, "height": 812}, "is_mobile": True, "has_touch": True,
              "device_scale_factor": 2},
    "desk": {"viewport": {"width": 1440, "height": 900}},
}
LOAD_TIMEOUT_MS = 30_000
HERE = Path(__file__).resolve().parent
RESULT_FORMAT = 1   # the shape of a result file; raise it when the shape changes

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


def run_probes(pages: list[str], app: str, checks, state: str | None = None) -> tuple[list[Finding], list[str]]:
    """checks: loaded checks with a probe part. state: a storage file (cookies
    and localStorage, as Playwright saves it) each page opens with. Returns
    the findings and one note per page that failed to load."""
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
                        found, why = _probe_one(browser, run, c, state)
                        findings += found
                        if why and not any(f.startswith(f"failed load: {label}:") for f in failed):
                            failed.append(f"failed load: {label}: {why}")
            finally:
                browser.close()
    except Exception as exc:
        return _not_measured(checks, pages, f"the browser failed ({exc!r})"), failed
    return findings, failed


def _probe_one(browser, run: Run, check, state: str | None = None) -> tuple[list[Finding], str]:
    """One check on one page, in a context of its own. Returns (findings, why the load failed)."""
    extra = {"storage_state": state} if state else {}
    context = browser.new_context(**SIZES.get(run.app, SIZES["desk"]), **extra)
    try:
        page = context.new_page()
        try:
            why = _load(page, run.url)
        except Exception as exc:  # one bad page spoils no other page
            why = str(exc).splitlines()[0]
        if why:
            return [Finding(check.line, NOT_MEASURED, {"page": run.label},
                            note="the page failed to load")], why
        found, ran = collect(check, lambda: check.module.measure(page, run))
        if not ran:
            found[-1].part = {"page": run.label}
        return found, ""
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


# --- Result files: the probe run from a project's own click tests ---------------

class ResultError(Exception):
    """A result file that cannot be read as this probe's own."""


def probe_files(checks_dir=None) -> list[Path]:
    """The files whose words make the probe: every Python file of ui-ux (the
    probe, its helpers and anything a check imports), the list and every
    check. A change to any of them makes a new probe."""
    checks = Path(checks_dir) if checks_dir else HERE / "checks"
    return sorted(HERE.glob("*.py")) + [HERE / "lines.jsonl"] + sorted(checks.glob("*.py"))


def probe_version(checks_dir=None) -> str:
    """This probe's name: the first 12 hex digits of a hash over its files."""
    h = hashlib.sha256()
    for f in probe_files(checks_dir):
        h.update(f.name.encode() + b"\0" + f.read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest()[:12]


def project_inputs() -> dict:
    """What the probe checks read from the project file while they measure:
    the controls safe to tap, the design file with its scales, and the jobs
    line A14 replays. A result file keeps it, so a reader with other values
    is refused."""
    from uiux_core import design_path, jobs, safe_to_tap
    design = design_path()
    digest = None
    if design is not None and Path(design).is_file():
        digest = hashlib.sha256(Path(design).read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:12]
    # A job's steps can hold typed words, such as a test login: keep a hash, never the words.
    replayed = [{"name": j.name, "taps": j.taps,
                 "steps": hashlib.sha256(json.dumps(j.steps, sort_keys=True).encode()).hexdigest()[:12]}
                for j in jobs() or []]
    return {"safe_to_tap": sorted(safe_to_tap()), "design_file": digest, "jobs": replayed}


def save_result(path, app: str, pages: list[str], state: bool, lines: list[str],
                unready: list[Finding], findings: list[Finding], failed: list[str], checks_dir=None) -> None:
    """Writes what the probe found, before the project file or the house rule
    moves any fail to warn: the check that reads it applies them."""
    data = {"probe": {"format": RESULT_FORMAT, "version": probe_version(checks_dir)}, "app": app, "pages": pages,
            "state": state, "lines": lines, "project": project_inputs(),
            "unready": [f.as_dict() for f in unready],
            "findings": [f.as_dict() for f in findings], "failed_loads": failed,
            "made": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}
    Path(path).write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def read_result(path, checks_dir=None) -> dict:
    """A result file made by this probe, with its findings as Finding objects.
    Raises ResultError, saying why, for a missing or broken file, or one made
    by an older probe."""
    p = Path(path)
    if not p.is_file():
        raise ResultError(f"no result file at {path}")
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        made_by = data.get("probe") if isinstance(data, dict) else None
    except (OSError, ValueError) as exc:
        raise ResultError(f"{p.name} is not a result file: {exc}") from None
    if not isinstance(data, dict) or "findings" not in data:
        raise ResultError(f"{p.name} is not a result file: it holds no findings")
    version = probe_version(checks_dir)
    again = "Run the click test again, so this probe makes the file."
    fmt = made_by.get("format") if isinstance(made_by, dict) else None
    if not isinstance(fmt, int) or fmt < RESULT_FORMAT:
        raise ResultError(f"{p.name} comes from an older probe: its result format is "
                          f"{fmt if fmt is not None else 'none'}, "
                          f"and this probe ({version}) reads format {RESULT_FORMAT}. {again}")
    if fmt > RESULT_FORMAT:
        raise ResultError(f"{p.name} comes from a newer probe (result format {fmt}); "
                          f"this probe ({version}) reads format {RESULT_FORMAT}. Update this copy of ui-ux.")
    if made_by.get("version") != version:
        raise ResultError(f"{p.name} comes from an older probe, or another copy of it: it was made by probe "
                          f"{made_by.get('version')}, and this is probe {version}. "
                          f"Its checks differ, so its verdict could too. {again}")
    shapes = {"app": str, "pages": list, "lines": list, "project": dict, "unready": list, "findings": list,
              "failed_loads": list}
    for key, kind in shapes.items():
        if not isinstance(data.get(key), kind):
            raise ResultError(f"{p.name} is not a result file: its {key} is missing or not a {kind.__name__}")
    for key in ("pages", "lines", "failed_loads"):
        if not all(isinstance(x, str) for x in data[key]):
            raise ResultError(f"{p.name} is not a result file: its {key} hold something that is not words")
    try:
        data["unready"] = [Finding(**f) for f in data["unready"]]
        data["findings"] = [Finding(**f) for f in data["findings"]]
    except TypeError as exc:
        raise ResultError(f"{p.name} is not a result file: a finding is not whole ({exc})") from None
    from types import SimpleNamespace
    from uiux_core import _bad_finding
    for f in data["unready"] + data["findings"]:
        # Only what a check could give: the house rule and the project file decide warn, never the file.
        why = (f"a finding with line {f.line!r}, not words" if not isinstance(f.line, str)
               else _bad_finding(SimpleNamespace(line=f.line), f))
        if why:
            raise ResultError(f"{p.name} is not a result file: it holds {why}")
    return data


def main(argv=None) -> int:
    """The probe on its own, as a click test runs it: probe the pages and save
    a result file. The same as check.py --page ... --save <file>."""
    import argparse
    import sys
    ap = argparse.ArgumentParser(description="Probe pages, as a click test does, and save a result file.")
    ap.add_argument("--app", help="the kind of app: phone or desk")
    ap.add_argument("--page", action="append", default=[], required=True, help="a page to probe; repeat for more")
    ap.add_argument("--state", help="a storage file the click test saved (cookies and localStorage)")
    ap.add_argument("--out", required=True, help="the result file to write")
    ap.add_argument("--line", action="append", default=[], help="probe only this line; repeat for more")
    ap.add_argument("--project-file", help="the project file to read")
    args = ap.parse_args(argv)
    sys.path.insert(0, str(HERE))
    import check
    fwd = [a for page in args.page for a in ("--page", page)] + ["--save", args.out]
    fwd += [a for line in args.line for a in ("--line", line)]
    for flag, value in (("--app", args.app), ("--state", args.state), ("--project-file", args.project_file)):
        if value:
            fwd += [flag, value]
    return check.main(fwd)


if __name__ == "__main__":
    raise SystemExit(main())
