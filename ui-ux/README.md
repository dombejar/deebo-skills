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
| `check` | On every Scan or Probe line: the line's number in small letters, such as `i2`. It is the file name in `checks/`. The file may not exist yet. |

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
python ui-ux/check.py --app phone --line I2 --project <folder>       # one line only
python ui-ux/check.py --list                                         # each check file and its line
```

`--app` is the kind of app: `phone` or `desk`. It can also come from the project file, below. `--app` on the command line wins over the file. With neither, the command refuses. Any other word gets only the lines that fit All, and the first output line says so. Phone pages open at 375 x 812, desk pages at 1440 x 900. With no project file, the output says `no project file` and the house lines apply. Repeat `--page` or `--line` for more. Add `--json` for the same result as JSON. There, `lines` gives each line one record: its result, and its findings, each with its part, value and limit.

What it prints, for example:

```
ui-ux check: app phone (from --app), no project file, house lines
scan: my-app
probe: my-app/index.html at 375x812
I2 warn: style.css:4: transition: all 200ms ease (limit: name each property, never all)
H1 fail: button#close "Close" on my-app/index.html: 30 px (limit: 44 px)
lines: I2 warn, H1 fail
Feel: fail | scan yes | probe yes | fail 1 (H1) | near 0 | not measured 0 | warn 1 (I2) | no project file
```

Each finding names the line, the part (a file and line number, or an element on a page), the measured value and the line's limit. Each line gets one result:

- `pass`: within the limit.
- `near`: just short of the limit. It is not a fail.
- `fail`: past the limit.
- `warn`: past the limit, on a line that warns. It is shown, and it does not block. A line warns when the project file moves it to warn, or when it is a house warn line (below) and the project file does not move it to fail.
- `not measured`: the check could not run, with the reason. It is never a pass.

These are not measured, each with its reason:

- A project with no file the check reads: "no files to scan".
- A file the scan cannot read, or one over 10 MB.
- A page with nothing on it, or one that does not open. The output also says `failed load`.
- Every probe line, when Playwright or Chromium is missing. The scan still runs.
- A check file that does not load, or that sets no `FILES`. The other checks still run.
- A line that needs a scale, when the project has no design file or the design file has no such scale: "no scale".
- A check that breaks, or gives something that is not a good `Finding` for its own line. The faults it gave before that are kept, so a fail stays a fail.

The last line starts with `Feel:`. It goes in a builder's report (line T6). Split it on ` | `. It holds the result, which parts ran, the counts of fail, near, not measured and warn, and the numbers of the failed and warned lines. Its last part says `no project file`, or which lines the project changed, such as `changed J2 to warn`, or `changed none`. Its first word is the worst result, so a count always backs it.

Exit code: 0 for pass, near or warn, 1 for any fail or not measured, 2 when the command refuses.

## The project file

A project keeps one file, `ui-ux.json`, at its repo root. It tells the checks what the project is. The command reads it from the `--project` folder, or from `--project-file <path>`. Every field is optional, and paths are relative to the file:

```
{
  "app": "phone",
  "design_file": "design/tokens.json",
  "icon_family": "Made-up Icons",
  "pictures": ["refs/home.png"],
  "questions": "review/questions.md",
  "lines": {"J2": {"to": "warn", "reason": "Why this project differs."}},
  "safe_to_tap": ["button#send-test"],
  "jobs": [{"name": "Buy socks", "steps": "walk/buy.json", "taps": 4}]
}
```

- `app`: the kind of app. `--app` on the command line wins over it.
- `design_file`: a JSON file that holds `{"scales": {"space": [4, 8, 12, 16], "text": [12, 16, 20]}}`. Each scale is a list of numbers.
- `icon_family`: the one icon family the project uses.
- `pictures`: pictures of screens the project likes, for the reviewer.
- `questions`: the project's own question list for the reviewer.
- `lines`: each line the project changes. `to` is `warn` or `fail`, and `reason` says why. On a house fail line, `fail` only states that on purpose. On a house warn line, `fail` makes it block.
- `safe_to_tap`: controls a probe may tap though they look risky, named as the output names them (`button#send-test`). A probe never taps a control whose words say it sends, posts, pays, orders, deletes or signs out, or one that submits a form with an action. It names each one "not measured: risky control". A made-up stand-in page may allow every tap with `<meta name="ui-ux-stand-in" content="safe to tap">`.
- `jobs`: the app's main jobs, for line A14. `steps` is a steps file in the walkthrough's form, and `taps` is the spec's count of taps for the job; it may sit at the top of the steps file instead. A project file from before `jobs` loads as it did.

The command refuses a project file with an unknown field, a changed line with no reason, a line number the list does not have, or a file it names that does not exist. Each refusal names what is wrong.

## Fail or warn: the house rule

A broken line fails when its `sure` holds C (checked word for word) or R (read in full), holds neither E nor H, and its text has a number; every other broken line warns. `house_result(line)` in `scanlib.py` reads this from `lines.jsonl`. An E marks a part that was not checked, as line A11 says. An H marks a house line, one a house choice or an audit gave: 25 of the 27 H lines say so in `from`.

So of the Scan lines in groups G, H and I, H4, I3 and I5 fail, and the others warn. H1 came first and sets no `HOUSE`; it fails by the rule. I2 sets `HOUSE` and warns, as its text has no number.

The code-search checks for groups G, H and I share `scanlib.py`: it reads CSS rules, markup tags and JS objects out of a file's text. None of these lines needs a project's scale.

The page checks for touch and motion share `probelib.py`. H2 and H3 are page checks at phone size: the gap between tappable parts, and the text size of fields. H4, I1, I3, I8 and I10 have a probe half beside their scan half. H4 presses each part a person taps and slides off before letting go, so nothing is clicked. It compares the part's look before and while pressed. I1, I3, I8 and I10 tap each part that may open something, such as a menu button, and read each motion the browser runs: its element, properties and declared time. I8 taps again, or presses Escape, to close. I10 opens the page as a device that asks for less motion. A motion a script draws frame by frame is not seen. With `--page`, a line that has no probe half yet is "not measured: the check holds no probe yet". A clean stand-in folder for a line with both halves runs its probe only when its name starts with `clean-page`.

The page checks for a screen's structure, A7 to C20 in groups A to C, also use `probelib.py`. A12, A15, B3, B7, B8, C14, C15 and C20 only look, scroll or resize the window. A7, A14, B9, C10, C17 and C18 act on the page: they tap, follow a link, type or send a form. Before each tap they ask ticket 189's guard (`probelib.guard`, which uses `probe_kit.py`'s list and the project's `safe_to_tap`). A part that sends, pays or deletes is not tapped: it is "not measured: risky control". They also stop every request that could change something (`probelib.block_writes`). A14 replays each job and prints its tap count beside the spec's, as "3 taps, spec 4"; a higher count is named. A2 and B2 are Scan lines only.

`markup.py`: the tag reader for groups A to D, P and Q; `scanlib.py`: the CSS and tag reader for G to I.

## The design review

`review.py` makes the brief for the one fresh design reviewer, fitted to the app:

```
python ui-ux/review.py --project <folder> [--app phone|desk] [--shot <png>]... [--tower] [--out <file>]
```

- The size is the walkthrough's own phone or desk size, read from `skills/walkthrough/walkthrough.py`. Each `--shot` must be a PNG at that width, or 2 or 3 times it.
- The brief names the project file's design file and reference pictures, so the reviewer gets them.
- The design file question (T3) is asked only when there is a design file, and the reference pictures question (A20) only when there are reference pictures. A question the pictures cannot settle is marked (report-only).
- Write the brief to `<run folder>/design/<ticket id>.brief.md`. The reviewer writes its verdict beside it, `<ticket id>.txt`, and `run.py report` checks the verdict against the brief.
- The questions are the project's own list when the project file names one: each line that ends with `?`, as Q1, Q2 and on. Otherwise they come from `questions.jsonl`, the house list: one question for each Eye line that fits the kind of app. The house list names no person.
- `--tower` adds the four Dom check questions, DC1 to DC4, for a ticket that changes the Tower. A ticket that changes an app's screen gets none. With `--tower`, a phone-width `--shot` is taken even for a desk app.
- A project question is a line that ends with `?`, after any list marker, `>` or bold. A question wrapped over two lines is read as its last line only.

`lint.py` also reads `questions.jsonl`: it fails when an Eye line has no question, or a question is on a line that is not an Eye line.

## How to add a check

Every line with a Scan or a Probe already names its check in `lines.jsonl`: line I2 names `i2`. To add a check, add two things. You edit no shared file.

1. Add `checks/<line in small letters>.py`, such as `checks/k10.py`. The tests and the command find it by its name. It may hold any mix of these:
   - `FILES`, the file endings it reads, and `scan_file(path, text)`. The scan calls it once for each such file.
   - `scan_project(files)`. The scan calls it once, with `(path, text)` for every file of the project.
   - `measure(page, run)`. The probe calls it for each page, with a fresh Playwright page of its own. `run.label` is the page, `run.app` the kind of app. The check may tap, wait, reload, emulate reduced motion or hold a request, all inside its own file.

   A check that needs a scale calls `scale("space")` from `uiux_core.py`. It gets the steps from the project's design file. With none, the line is "not measured: no scale" for it. Even a check's own `except Exception` does not hide that. No house check reads a scale yet: the checks for J1, J2, K4, N2 and O8 come later.

   A check sets `HOUSE = house_result(LINE)`, from `scanlib.py`, when its line may be a house warn line. Its file still gives `fail`, never `warn`: the command turns the fails of a house warn line into warns. A check with no `HOUSE` is a house fail line, as H1 is.

   Each one yields a `Finding` for each fault. A scan finding has `part={"file": path, "line": n}`. A probe finding has `part={"page": run.label, "element": ...}`. Use `judge(value, limit, near)` from `uiux_core.py` to get pass, near or fail.
2. Add `tests/standins/<name>/` with two kinds of folder:
   - `bad/`, or `bad-<case>/`: a small made-up page that breaks the line, and `expect.json`. It holds `kind` (`scan` or `probe`), `app`, and the `part` and `value` the output must name, and may add `limit`. A house warn line adds `"result": "warn"`.
   - `clean/`, or `clean-<case>/`: a small made-up page that keeps the line. The tests run each part of the check on it, at each kind of app the line fits.

The scan never imports Playwright. Import it in a probe check only inside `measure`. The page code lives in `probe.py` only.

## Tests

`python -m pytest ui-ux/tests` runs them. The tests serve the stand-in folders from a small local web server, so a probe check can hold a request with `page.route()`. Tests that open Chromium are marked `browser`. On a machine with no browser, run `python -m pytest ui-ux/tests -m "not browser"`.
