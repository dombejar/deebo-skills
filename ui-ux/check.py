#!/usr/bin/env python3
"""Check a project against the UI and UX list: the scan (code search) and the
probe (a real page in a browser), behind one command.

Usage:
  python ui-ux/check.py --app phone --project <folder>            # scan only
  python ui-ux/check.py --app phone --page <file or url> [...]    # probe only
  python ui-ux/check.py --app desk --project <folder> --page <file or url>
  python ui-ux/check.py --list                                    # each check and its line

Prints one line per finding, each line's result, and one `Feel:` line for a
builder's report. Exit 0: pass or near. Exit 1: a fail or a line not
measured. Exit 2: refused.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from uiux_core import (  # noqa: E402
    FAIL, KNOWN_APPS, NOT_MEASURED, CheckError, feel_line, find_checks, line_results, load_lines,
)


def refuse(msg: str) -> int:
    print(f"refused: {msg}", file=sys.stderr)
    return 2


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Check a project against the UI and UX list.")
    ap.add_argument("--app", help="the kind of app: phone or desk")
    ap.add_argument("--project", help="the project folder to scan")
    ap.add_argument("--page", action="append", default=[], help="a page to probe (file or URL); repeat for more")
    ap.add_argument("--json", action="store_true", help="print JSON instead of text")
    ap.add_argument("--list", action="store_true", help="list each check and the line it holds")
    args = ap.parse_args(argv)

    lines = load_lines()
    try:
        checks = find_checks(lines)
    except CheckError as exc:
        return refuse(str(exc))

    if args.list:
        for c in checks:
            print(f"{c.line} {c.name} {c.kind} {c.fits}")
        return 0

    if not args.app or not args.app.strip():
        return refuse("no kind of app named. Pass --app phone or --app desk. "
                      "There is no project file to name it.")
    if not args.project and not args.page:
        return refuse("nothing to check. Pass --project <folder> for the scan, "
                      "--page <file or url> for the probe, or both.")
    project = Path(args.project) if args.project else None
    if project is not None and not project.is_dir():
        return refuse(f"--project {args.project} is not a folder")

    app = args.app.strip().lower()
    # Today the kind of app comes as an argument. A later project file adds
    # the design file, the icon family and the lines the project changes.
    project_file = None
    used = [c for c in checks if c.applies_to(app)]
    skipped_checks = [c.line for c in checks if not c.applies_to(app)]
    skipped = ""
    if app not in KNOWN_APPS:
        skipped = ("lines that fit only Phone or Desk; "
                   + (f"with a check: {', '.join(skipped_checks)}" if skipped_checks else "none has a check yet"))
    elif skipped_checks:
        skipped = f"lines that fit only the other kind of app: {', '.join(skipped_checks)}"

    findings = []
    asked: list[str] = []
    header = [f"ui-ux check: app {app}, no project file, house lines"]
    if skipped:
        header.append(f"skipped: {skipped}")

    empty_parts = False
    scans = [c for c in used if c.kind == "scan"]
    if project is not None and not scans:
        header.append(f"scan: no scan line fits app {app}; nothing measured")
        empty_parts = True
    if project is not None:
        from scan import run_scans
        header.append(f"scan: {project}")
        findings += run_scans(project, scans)
        asked += [c.line for c in scans]

    probes = [c for c in used if c.kind == "probe"]
    failed_loads: list[str] = []
    if args.page:
        from probe import run_probes, size_text
        header.append(f"probe: {', '.join(args.page)} at {size_text(app)}")
        if not probes:
            header.append(f"probe: no probe line fits app {app}; nothing measured")
            empty_parts = True
        found, failed_loads = run_probes(args.page, app, probes)
        findings += found
        asked += [c.line for c in probes]

    results = line_results(findings, asked)
    incomplete = bool(failed_loads) or empty_parts
    feel = feel_line(results, incomplete)

    if args.json:
        print(json.dumps({
            "app": app, "project_file": project_file, "project": args.project, "pages": args.page,
            "skipped": skipped, "failed_loads": failed_loads, "lines": results,
            "findings": [f.as_dict() for f in findings], "feel": feel,
        }, indent=2))
    else:
        for row in header + failed_loads + [f.text() for f in findings]:
            print(row)
        print("lines: " + (", ".join(f"{lid} {res}" for lid, res in results.items()) or "none"))
        print(feel)
    return 1 if incomplete or any(r in (FAIL, NOT_MEASURED) for r in results.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
