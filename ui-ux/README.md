# The UI and UX list

`lines.jsonl` holds the 248 lines of the UI and UX list, one JSON record per line, in the list's own order (P13 comes before P12, as in the list). Later work reads it: the house rule file, a code scan, a browser probe, a reviewer's question list.

Each record:

| Field | What it holds |
| --- | --- |
| `id` | The line's number, such as `A1`. Its letter is its group. |
| `group`, `group_name` | The group, A to T, and its name. |
| `text` | The line's words, copied exactly. |
| `kinds` | One or more of: Ask, Rule, Scan, Probe, Eye, Person, Report check. |
| `fits` | All, Phone or Desk. |
| `from` | The source, as the list writes it. |
| `sure` | One or more marks: R, C, F, E, H. |
| `check` | Optional: the name of the check that holds a Scan or Probe line. It is the file name in `checks/`. |

`lint.py` reads the file and fails on a bad line: a number used twice, a missing kind, fit or source, a kind not in its `KINDS` list, an unknown field, or a private mark. Run it with `python ui-ux/lint.py`. It also runs in `python -m pytest` and `python scripts/selfcheck.py`.

## The check command

`check.py` checks a project against the list. It has two parts behind one command:

- The scan searches the code. It needs no browser and no AI, only Python's standard library.
- The probe opens each page in Chromium at the app's own size and measures it. It needs Playwright.

Run it from the repo root:

```
python ui-ux/check.py --app phone --project <folder>                 # scan only
python ui-ux/check.py --app phone --page <file or url>               # probe only
python ui-ux/check.py --app desk --project <folder> --page <file or url>
python ui-ux/check.py --list                                         # each check and its line
```

`--app` is the kind of app: `phone` or `desk`. With no `--app`, the command refuses. Any other kind gets only the lines that fit All, and the output says what was skipped. Phone pages open at 375 x 812, desk pages at 1440 x 900. There is no project file yet, so the output says `no project file` and the house lines apply. Repeat `--page` for more pages. Add `--json` for the same result as JSON.

What it prints, for example:

```
ui-ux check: app phone, no project file, house lines
scan: my-app
probe: my-app/index.html at 375x812
I2 fail: style.css:4: transition: all 200ms ease (limit: name each property, never all)
H1 fail: button#close "Close" on my-app/index.html: 30 px (limit: 44 px)
lines: I2 fail, H1 fail
Feel: fail | fail 2 (I2, H1) | near 0 | not measured 0
```

Each finding names the line, the part (a file and line number, or an element on a page), the measured value and the line's limit. Each line gets one result:

- `pass`: within the limit.
- `near`: just short of the limit. It is not a fail.
- `fail`: past the limit.
- `not measured`: the check could not run, with the reason. It is never a pass.

A page with nothing on it, or one that does not open, is a `failed load`. Its probe lines are `not measured`. The command then never passes. A file the scan cannot read, or one over 10 MB, makes its lines `not measured` too. With no Playwright or no Chromium, each probe line is `not measured` and the scan still runs.

The last line starts with `Feel:`. It goes in a builder's report (line T6). It gives the counts of fail, near and not measured, and the numbers of the failed lines.

Exit code: 0 for pass or near, 1 for any fail or not measured, 2 when the command refuses.

## How to add a check

One check is one file in `checks/`. The file name is the check's name. You edit no shared list.

1. Add `checks/<name>.py`. Set `LINE` to the line it holds, such as `"I2"`.
   - A scan sets `FILES` (the file endings it reads) and defines `scan_file(path, text)`. It yields a `Finding` for each fault, with `part={"file": path, "line": n}`.
   - A probe defines `measure(page)`. `page.evaluate(js)` runs script in the page. `page.app` is the kind of app and `page.label` the page. It yields a `Finding` for each fault, with `part={"page": page.label, "element": ...}`.
   - Use `judge(value, limit, near)` from `uiux_core.py` to get pass, near or fail.
2. Set `"check": "<name>"` on that line in `lines.jsonl`.
3. Add `tests/standins/<name>/`: a small made-up page that breaks the line, and `expect.json` with the line, `kind` (`scan` or `probe`), `app`, and the part and value the output must name. The tests find it by itself.
4. Make sure `tests/clean/` still gives no finding.

The scan files must never import Playwright. The page code lives in `probe.py` only.

## Tests

`python -m pytest ui-ux/tests` runs them. Tests that open Chromium are marked `browser`. On a machine with no browser, run `python -m pytest ui-ux/tests -m "not browser"`.
