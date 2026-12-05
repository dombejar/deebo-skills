#!/usr/bin/env python3
"""Check a project against the UI and UX list: the scan (code search) and the
probe (a real page in a browser), behind one command.

Usage:
  python ui-ux/check.py --app phone --project <folder>            # scan only
  python ui-ux/check.py --app phone --page <file or url> [...]    # probe only
  python ui-ux/check.py --app desk --project <folder> --page <file or url>
  python ui-ux/check.py --app phone --line I2 --project <folder>  # one line only
  python ui-ux/check.py --list                                    # each check and its line
  python ui-ux/check.py --app phone --page <url> --state <storage.json> --save <result.json>
  python ui-ux/check.py --result <result.json> [--project <folder>]  # a click test's probe run

A project's own click test runs ui-ux/probe.py (the same probe) on the page it
reached and saves a result file; --result reads it and gives the same verdict.

Prints one line per finding, each line's result, and one `Feel:` line for a
builder's report. Exit 0: pass, near or warn. Exit 1: a fail or a line not
measured. Exit 2: refused.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import project as project_file  # noqa: E402
from uiux_core import (  # noqa: E402
    CHECKS_DIR, FAIL, KNOWN_APPS, NOT_MEASURED, WARN, Finding, feel_line, find_checks, line_results,
    load_lines, use_project,
)


def refuse(msg: str) -> int:
    print(f"refused: {msg}", file=sys.stderr)
    return 2


def list_checks(checks, orphans) -> int:
    for c in checks:
        c.load()
        parts = "+".join(p for p in c.parts() if p in c.kinds) or ("broken" if c.error else "none")
        print(f"{c.line} {c.name} {parts} {c.fits}")
    for note in orphans:
        print(note, file=sys.stderr)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Check a project against the UI and UX list.")
    ap.add_argument("--app", help="the kind of app: phone or desk; wins over the project file")
    ap.add_argument("--project-file", help="the project file to read; default: ui-ux.json at the project's root")
    ap.add_argument("--project", help="the project folder to scan")
    ap.add_argument("--page", action="append", default=[], help="a page to probe (file or URL); repeat for more")
    ap.add_argument("--line", action="append", default=[], help="check only this line, such as I2; repeat for more")
    ap.add_argument("--state", help="a storage file (cookies and localStorage) each page opens with")
    ap.add_argument("--save", help="save the probe's result to this file, for a later --result")
    ap.add_argument("--result", help="read a probe result file a click test saved, in place of --page")
    ap.add_argument("--json", action="store_true", help="print JSON instead of text")
    ap.add_argument("--list", action="store_true", help="list each check file and the line it holds")
    ap.add_argument("--checks-dir", default=str(CHECKS_DIR), help=argparse.SUPPRESS)  # for tests
    args = ap.parse_args(argv)

    lines = load_lines()
    checks, orphans = find_checks(lines, Path(args.checks_dir))
    if args.list:
        return list_checks(checks, orphans)

    saved = None
    if args.result:
        if args.page:
            return refuse("pass --result or --page, not both: a result file holds the pages its probe opened")
        from probe import ResultError, read_result
        try:
            saved = read_result(args.result, args.checks_dir)
        except ResultError as exc:
            return refuse(str(exc))
    if args.save and not args.page:
        return refuse("--save needs --page: it saves what the probe finds on the pages")
    if args.state and not args.page:
        return refuse("--state needs --page: the pages open with that storage")
    if args.state and not Path(args.state).is_file():
        return refuse(f"no storage file at {args.state}. A click test saves it with context.storageState().")
    if args.state:
        try:
            if not isinstance(json.loads(Path(args.state).read_text(encoding="utf-8")), dict):
                raise ValueError("it is not a JSON object")
        except (OSError, ValueError) as exc:
            return refuse(f"{Path(args.state).name} is not a storage file: {exc}")
    if args.save and Path(args.save).is_dir():
        return refuse(f"--save {args.save} is a folder: name the result file to write, such as ui-ux-result.json")
    if args.save and not Path(args.save).resolve().parent.is_dir():
        return refuse(f"no folder for {args.save}: make the folder first, then the probe saves the file there")

    project = Path(args.project) if args.project else None
    if project is not None and not project.is_dir():
        return refuse(f"--project {args.project} is not a folder")
    pf_path = project_file.find(project, args.project_file)
    pf = None
    if pf_path is not None:
        try:
            pf = project_file.read(pf_path, lines)
        except project_file.ProjectError as exc:
            return refuse(str(exc))
    use_project(pf)

    if saved is not None:
        name = Path(args.result).name
        for lid in saved["lines"]:
            if lid not in lines:
                return refuse(f"{name} names line {lid}, which lines.jsonl does not hold. "
                              "Run the click test again with this probe.")
        for f in saved["unready"] + saved["findings"]:
            if f.line not in saved["lines"]:
                return refuse(f"{name} holds a finding for line {f.line}, which it says it did not probe. "
                              "Run the click test again, so this probe makes the file.")
        if args.app and args.app.strip().lower() != saved["app"]:
            return refuse(f"{Path(args.result).name} was measured at {saved['app']} size, not {args.app}. "
                          "Run the click test again with that app.")
        if not args.app and pf is not None and pf.app and pf.app != saved["app"]:
            return refuse(f"{Path(args.result).name} was measured at {saved['app']} size, but {pf.path.name} "
                          f"says {pf.app}. Pass --app {saved['app']}, or run the click test again with that app.")
        from probe import project_inputs
        if project_inputs() != saved["project"]:
            here = pf.path.name if pf is not None else "no project file"
            return refuse(f"{Path(args.result).name} was probed with other project values than {here} gives: "
                          "the controls safe to tap, the design file's scales, or the jobs. "
                          "The probe reads them while it measures. "
                          "Run the click test again with this --project-file passed to probe.py.")
        app, app_from = saved["app"], Path(args.result).name
    elif args.app and args.app.strip():
        app, app_from = args.app.strip().lower(), "--app"
    elif pf is not None and pf.app:
        app, app_from = pf.app, pf.path.name
    else:
        return refuse("no kind of app named. Pass --app phone or --app desk, "
                      f'or set "app" in the project file ({project_file.NAME}).')
    if not args.project and not args.page and saved is None:
        return refuse("nothing to check. Pass --project <folder> for the scan, "
                      "--page <file or url> for the probe, or both.")
    if args.line:
        want = {lid.strip().upper() for lid in args.line}
        missing = want - {c.line for c in checks}
        if missing:
            return refuse(f"no check file for line {', '.join(sorted(missing))}")
        checks = [c for c in checks if c.line in want]
        if saved is not None:
            unprobed = sorted(c.line for c in checks if "probe" in c.kinds and c.line not in saved["lines"])
            if unprobed:
                return refuse(f"{Path(args.result).name} did not probe line {', '.join(unprobed)}. "
                              "Run the click test again with that line.")
    if saved is not None:
        # The probe part holds the lines the click test probed; the scan part, any asked.
        checks = [c for c in checks if "probe" not in c.kinds or c.line in saved["lines"]
                  or (project is not None and "scan" in c.kinds)]

    source = (f"project file {pf.path.name}, {pf.changed_text()}" if pf is not None
              else "no project file, house lines")
    if app in KNOWN_APPS:
        first = f"ui-ux check: app {app} (from {app_from}), {source}"
    else:
        first = (f'ui-ux check: app "{app}" (from {app_from}) is neither phone nor desk, '
                 f"so only the lines that fit All apply; {source}")
    used = [c for c in checks if c.applies_to(app)]
    skipped_ids = [c.line for c in checks if not c.applies_to(app)]
    header = [first] + [n for n in orphans]
    if skipped_ids:
        header.append(f"skipped: lines that do not fit app {app}: {', '.join(skipped_ids)}")

    probing = bool(args.page) or saved is not None
    asked_parts = (["scan"] if project is not None else []) + (["probe"] if probing else [])
    findings: list[Finding] = []
    ready = {"scan": [], "probe": []}
    asked: list[str] = []
    unready: list[Finding] = []   # probe lines with no probe to run, as a result file keeps them
    for part in asked_parts:
        part_checks = [c for c in used if part in c.kinds]
        if part == "probe" and saved is not None:
            part_checks = [c for c in part_checks if c.line in saved["lines"]]
        if not part_checks:
            return refuse(f"no {part} check fits app {app}, so nothing would be measured")
        for c in part_checks:
            if c.line not in asked:
                asked.append(c.line)
            if part == "probe" and saved is not None:
                c.load()   # for its HOUSE only: the result file holds what the probe found
                continue
            missing = None
            if not c.load():
                missing = Finding(c.line, NOT_MEASURED, {}, note=c.error)
            elif part not in c.parts():
                missing = Finding(c.line, NOT_MEASURED, {}, note=f"the check holds no {part} yet")
            else:
                ready[part].append(c)
            if missing is not None:
                if part == "probe":
                    unready.append(missing)   # a result file keeps it, though the scan part said it first
                if missing not in findings:
                    findings.append(missing)
    if saved is not None:
        findings += [f for f in saved["unready"] if f.line in asked and f not in findings]

    if project is not None:
        from scan import run_scans
        header.append(f"scan: {project}")
        findings += run_scans(project, ready["scan"])

    failed_loads: list[str] = []
    if args.page:
        from probe import run_probes, save_result, size_text
        header.append(f"probe: {', '.join(args.page)} at {size_text(app)}")
        found, failed_loads = run_probes(args.page, app, ready["probe"], args.state)
        findings += found
        if args.save:
            probed = [c.line for c in used if "probe" in c.kinds]
            save_result(args.save, app, args.page, bool(args.state), probed, unready, found, failed_loads,
                        args.checks_dir)
    elif saved is not None:
        from probe import size_text
        header.append(f"probe: result file {Path(args.result).name} (probe {saved['probe']['version']}, "
                      f"made {saved.get('made', '?')}): {', '.join(saved['pages'])} at {size_text(app)}")
        findings += [f for f in saved["findings"] if f.line in asked]
        failed_loads = saved.get("failed_loads", [])

    # A fail shows as warn, and does not block, on a line the project moved to
    # warn, or on one whose check file sets HOUSE = WARN and the project does
    # not move to fail. A check never gives warn itself.
    house = {c.line: getattr(c.module, "HOUSE", FAIL) for c in used if c.module is not None}
    for f in findings:
        if f.result == FAIL:
            to = pf.changed.get(f.line, {}).get("to") if pf is not None else None
            if (to or house.get(f.line, FAIL)) == WARN:
                f.result = WARN
    results = line_results(findings, asked)
    feel = feel_line(results, scan=project is not None, probe=probing,
                     project=pf.changed_text() if pf is not None else "no project file")

    if args.json:
        print(json.dumps({
            "app": app, "app_from": app_from,
            "project_file": pf.as_dict() if pf is not None else None,
            "project": args.project, "pages": saved["pages"] if saved is not None else args.page,
            "skipped": skipped_ids, "failed_loads": failed_loads,
            # One record per line: its result, and each finding with its part,
            # value and limit. The report check and the older-fault step read this.
            "lines": {lid: {"result": res,
                            "findings": [f.as_dict() for f in findings if f.line == lid]}
                      for lid, res in results.items()},
            "feel": feel,
        }, indent=2))
    else:
        for row in header + failed_loads + [f.text() for f in findings]:
            print(row)
        print("lines: " + ", ".join(f"{lid} {res}" for lid, res in results.items()))
        print(feel)
    return 1 if any(r in (FAIL, NOT_MEASURED) for r in results.values()) else 0


if __name__ == "__main__":
    sys.exit(main())
