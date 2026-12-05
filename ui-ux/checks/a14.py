"""Line A14: The spec counts the taps for each main job. The click test counts them again.

A page check. The main jobs come from the project file's "jobs" list: each
has a name, a steps file in the walkthrough's form, and the spec's count of
taps ("taps", in the job or at the top of its steps file). The check opens
the page, does each job's steps as a person would, and counts the taps it
took: each click and each tap step is one. Each job's count is printed
beside the spec's, as "Buy socks ... 5 taps, spec 4"; a count higher than
the spec's is named.

Not measured: no project file or no jobs in it; a job with no spec count
("no spec count", with the click test's own count); a step that cannot be done, which names the
job and the step. Each job starts at the page the check was given.
Steps: goto (a url, from the page), click, tap, fill, press, expect, wait
and gone, found by role and name, by text, or by selector, as in the
walkthrough.

It asks ticket 189's guard before each tap: a step on a part that sends,
pays or deletes is not done, and the job is "not measured: risky control";
a project lists such a part in safe_to_tap when the tap is safe. Requests
that would change something are stopped (probelib.block_writes).
"""
from __future__ import annotations

from urllib.parse import urljoin

import probelib
from probe_kit import risky_finding
from scanlib import house_result
from uiux_core import FAIL, NOT_MEASURED, PASS, Finding, jobs

LINE = "A14"
HOUSE = house_result(LINE)
STEP_MS = 5000
TAPS = ("click", "tap")


def _locate(page, step):
    if "role" in step:
        return page.get_by_role(step["role"], name=step.get("name")).first
    if "text" in step:
        return page.get_by_text(step["text"], exact=True).first
    if "selector" in step:
        return page.locator(step["selector"]).first
    raise ValueError("the step names no role, text or selector")


def _do(page, step) -> str:
    """Does one step that is not a tap. Returns why it could not be done, or ""."""
    kind = step["do"]
    try:
        if kind == "goto":
            page.goto(urljoin(page.url, step.get("url", "")), wait_until="load", timeout=STEP_MS)
        elif kind == "fill":
            _locate(page, step).fill(str(step.get("value", "")), timeout=STEP_MS)
        elif kind == "press":
            page.keyboard.press(step["key"])
        elif kind in ("expect", "wait"):
            page.get_by_text(step["text"]).locator("visible=true").first.wait_for(timeout=STEP_MS)
        elif kind == "gone":
            page.get_by_text(step["text"]).locator("visible=true").first.wait_for(state="detached", timeout=STEP_MS)
    except Exception as exc:
        return str(exc).splitlines()[0]
    probelib.settle(page)
    return ""


def measure(page, run):
    found = jobs()
    if not found:
        why = "no project file" if found is None else "no jobs in the project file"
        yield Finding(LINE, NOT_MEASURED, {"page": run.label}, note=why)
        return
    probelib.block_writes(page)
    home = page.url
    for job in found:
        page.goto(home, wait_until="load")
        probelib.settle(page)
        part = {"page": run.label, "element": job.name}
        taps, stopped = 0, False
        for i, step in enumerate(job.steps, 1):
            if step["do"] in TAPS:
                try:
                    loc = _locate(page, step)
                    loc.wait_for(state="visible", timeout=STEP_MS)
                except Exception:
                    yield Finding(LINE, NOT_MEASURED, part, note=f"step {i} ({step['do']}) found nothing to tap")
                    stopped = True
                    break
                name, why = probelib.guard(loc)
                if why:
                    yield risky_finding(LINE, run, {"name": f"{name} (job {job.name}, step {i})", "risky": why})
                    stopped = True
                    break
                try:
                    (loc.tap if step["do"] == "tap" else loc.click)(timeout=STEP_MS)
                except Exception:
                    yield Finding(LINE, NOT_MEASURED, part, note=f"step {i} ({step['do']}) could not tap {name}")
                    stopped = True
                    break
                taps += 1
                probelib.settle(page)
            else:
                why = _do(page, step)
                if why:
                    yield Finding(LINE, NOT_MEASURED, part, note=f"step {i} ({step['do']}) could not be done: {why}")
                    stopped = True
                    break
        if stopped:
            continue
        if job.taps is None:
            yield Finding(LINE, NOT_MEASURED, part, note=f"no spec count; the click test counts {taps} taps")
        else:
            yield Finding(LINE, FAIL if taps > job.taps else PASS, part, f"{taps} taps, spec {job.taps}",
                          f"at most {job.taps} taps, as the spec counts")
