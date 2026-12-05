"""Line E7: a broken picture is flagged. So is an error in the console.

The probe opens the page again while it listens to the console. Each error the
page logs, and each error a script throws, is named, with its first words. Then
each shown picture that did not load is named, read through the same helper as
O8's probe (probelib.pictures). Writes are blocked while the page opens again,
and the error a blocked write logs is left out.
"""
from __future__ import annotations

from probe_kit import fresh
from probelib import WRITES_OK, block_writes, pictures
from scanlib import house_result
from uiux_core import FAIL, Finding

LINE = "E7"
HOUSE = house_result(LINE)
MOST = 8
WORDS = 100
LIMIT_PICTURE = "every picture loads"
LIMIT_CONSOLE = "no error in the console"


def measure(page, run):
    block_writes(page)
    errors, fenced = [], set()
    page.on("console", lambda m: errors.append((m.text, (m.location or {}).get("url", ""))) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append((str(e), "")))
    # A write the fence stopped logs an error of its own: that one is the probe's doing, not the page's.
    page.on("requestfailed", lambda r: fenced.add(r.url) if r.method not in WRITES_OK else None)
    fresh(page, run)  # open the page again, now listening from the start
    found, broken = 0, []
    for p in pictures(page):
        if p["broken"] and found < MOST:
            found += 1
            broken.append(p["src"])
            yield Finding(LINE, FAIL, {"page": run.label, "element": p["name"]},
                          f'did not load: "{p["src"]}"', LIMIT_PICTURE)
    seen = set()
    for text, where in errors:
        if where in fenced and "ERR_FAILED" in text:
            continue
        if fenced and "Failed to fetch" in text:
            continue   # the page's own write, stopped by the fence, threw
        if where.split("?")[0].endswith("/favicon.ico"):
            continue   # the browser asks for it, not the page
        if where and any(src and where.split("?")[0].endswith(src.split("?")[0].lstrip("./")) for src in broken):
            continue   # the broken picture, named above
        first = " ".join(text.split())[:WORDS]
        if first in seen or found >= MOST:
            continue
        seen.add(first)
        found += 1
        yield Finding(LINE, FAIL, {"page": run.label, "element": "console"},
                      f"an error in the console: {first}", LIMIT_CONSOLE)
