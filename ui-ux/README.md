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
| `check` | On every Scan or Probe line, and on no other: the line's number in small letters, such as `i2`. It is the file name in `checks/`. |
| `note` | On a line whose kind changed: what it was and why, as `Was Probe: <reason>`. Ticket 201 is the one place a kind changes. |

`lint.py` reads the file and fails on a bad line: a number used twice, a missing kind, fit or source, a kind not in its `KINDS` list, an unknown field, or a private mark. Run it with `python ui-ux/lint.py`. It also runs in `python -m pytest` and `python scripts/selfcheck.py`.

### Every line has a home

`lint.py` also runs `homes.py` (ticket 201). Each kind of line has a home, and a line has a home when each of its kinds has one:

| Kind | Home |
| --- | --- |
| Ask | A screen question in HQ's `/to-spec` file, `docs/agents/to-spec-extra-questions.md`, as `- A1: <question>?` |
| Rule | The rule block of `skills/ui-ux-rules/SKILL.md`, written by `rules.py --write` |
| Scan, Probe | The check the line names: `checks/<check>.py`, with its half for each kind (`scan_file` or `scan_project`, `measure`), and a bad stand-in of each kind |
| Eye | A reviewer question in `questions.jsonl` |
| Person | The rule file's last part, "A person checks", also written by `rules.py --write` |
| Report check | A script in `skills/coordinate/` that names it, as `UI and UX line T6`. This checks the name only, not what the script does |

The lint fails on a line with a kind that has no home, and names the line. It also fails when a piece holds a line the list does not have, or a line of another kind: a check file, a stand-in folder, the rule file, a coordinate script, a method copy's `Explains rules:` list, or an HQ question. Then it prints the count of lines by kind, and each line whose kind changed, with its note.

The Ask lines are read only when an HQ checkout is found: `$HQ_ROOT`, or a walk up from the folder the lint runs in. Without one, the lint says so and does not fail on them. `scripts/selfcheck.py` never reads HQ, so a stale HQ checkout cannot fail it. A `$HQ_ROOT` that is not a folder is a problem. Each Ask line needs exactly one question with words. HQ's own `shared/screen_questions.py` checks the same file.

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

### From a project's own click tests

A project's own click tests can use the same probe, so they need no rewrite. The click test reaches the state it wants, such as signed in. It saves the browser's storage, then runs `probe.py` on the page it reached:

```
python -I ui-ux/probe.py --app phone --page <url> --state <storage.json> --project-file ui-ux.json --out <result.json>
python ui-ux/check.py --result <result.json>
```

`--state` is a Playwright storage file: cookies and local storage. In Playwright for JavaScript it comes from `context.storageState({path})`. The probe opens the page again at its URL with that storage, so state held only in the page's memory is lost. `probe.py` takes `--line` and `--project-file` too, and its exit code is the check's. `check.py --page ... --save <file>` does the same.

`check.py --result` reads the file and gives the verdict a probe run on that page gives. The house rule and the project file's moves to fail or warn apply when the file is read. The design file's scales, `safe_to_tap` and `jobs` are read while the probe measures, so pass `--project-file` to `probe.py` too. The file keeps them, with a hash of each job's steps in place of any typed words. A reader whose project file gives other values is refused. `--result` can run with `--project`, for the scan. It refuses `--page`, another app, and a `--line` the file did not probe.

A result file names the probe that made it: a format number and a version. The version is a hash of every Python file in `ui-ux`, the list and the checks. A file from an older probe is refused, and the refusal says so: its checks differ, so its verdict could too. Run the click test again to make a new file. `tests/clicktest/` holds a stand-in click test in Node's test runner.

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
  "jobs": [{"name": "Buy socks", "steps": "walk/buy.json", "taps": 4}],
  "screens": {"note": {"url": "note.html", "files": ["site/note.html", "site/note.js"]}},
  "look": ["site/*.css"],
  "shared": ["site/frame.js", "server.py"]
}
```

- `app`: the kind of app. `--app` on the command line wins over it.
- `design_file`: a JSON file that holds `{"scales": {"space": [4, 8, 12, 16], "text": [12, 16, 20]}}`. Each scale is a list of numbers. The checks of T9 read the scales `space`, `text`, `radius`, `duration` (in ms) and `z`. The file may also name colors and shadows, which the project file does not read: `"colors": {"brand": "#0a7a5c", "ink": {"light": "#1a1a2e", "dark": "#f2f2f5"}}` and `"shadows": {"card": "0 2px 4px rgba(26, 26, 46, 0.12)"}`.
- `icon_family`: the one icon family the project uses.
- `pictures`: pictures of screens the project likes, for the reviewer.
- `questions`: the project's own question list for the reviewer.
- `lines`: each line the project changes. `to` is `warn` or `fail`, and `reason` says why. On a house fail line, `fail` only states that on purpose. On a house warn line, `fail` makes it block.
- `safe_to_tap`: controls a probe may tap though they look risky, named as the output names them (`button#send-test`). Before a probe taps or presses a control, it asks the guard: `uiuxRisky` in `probe_kit.py`, through `probe_kit.controls` or `probelib.guard`. The guard calls a control risky when its words, id, name or type say send, post, publish, submit, pay, buy, purchase, order, checkout, check out, delete, remove, sign out, log out or unsubscribe. It also calls risky a submit button of a form that has an action. A risky control is not tapped or pressed: it is "not measured: risky control", unless `safe_to_tap` lists it. A made-up stand-in page may allow every tap with `<meta name="ui-ux-stand-in" content="safe to tap">`.
- The write block: every probe that taps, presses, hovers, types, moves the focus (Tab or `focus()`) or sends a form first calls `probelib.block_writes`. For the rest of that check, the browser stops each request whose method is not GET, HEAD or OPTIONS, in the whole browser context. So a control the guard lets through, or one `safe_to_tap` or the stand-in meta allows, still writes nothing. `ui-ux/tests/test_probe_fence.py` holds the two fences to this, and checks that each check file that acts, and each shared helper that acts, calls `block_writes`.
- `jobs`: the app's main jobs, for line A14. `steps` is a steps file in the walkthrough's form, and `taps` is the spec's count of taps for the job; it may sit at the top of the steps file instead. A project file from before `jobs` loads as it did.

- `screens`, `look` and `shared`: which file is which, for the test tier (`skills/coordinate/tier.py`, ticket 200). Each screen names the page that shows it (`url`, from the app's start URL or the folder that holds the pages) and its own files. `look` lists style files, and `shared` lists frame and server files. A path may hold `*`, which matches any text. A file in two screens counts as shared. A file in none of these lists is unknown, and an unknown file is test tier 3. `skills/coordinate/pictures.py` takes a picture of each screen before and after.

The command refuses a project file with an unknown field, a changed line with no reason, a line number the list does not have, or a file it names that does not exist. Each refusal names what is wrong.

## Fail or warn: the house rule

A broken line fails when its `sure` holds C (checked word for word) or R (read in full), holds neither E nor H, and its text has a number; every other broken line warns. Every line of groups J (space) and K (type) warns, by the owner's ruling of 12/4, and so do L2, L17, R2 and R3, by the same day's ruling. A project file can still move any of them to fail. The access floors, such as E6 (200% text), contrast (L3 and R5) and tap size, still fail. `house_result(line)` in `scanlib.py` reads this from `lines.jsonl`. An E marks a part that was not checked, as line A11 says. An H marks a house line, one a house choice or an audit gave: 25 of the 27 H lines say so in `from`.

So of the Scan lines in groups G, H and I, H4, I3 and I5 fail, and the others warn. H1 came first and sets no `HOUSE`; it fails by the rule. I2 sets `HOUSE` and warns, as its text has no number.

The code-search checks for groups G, H and I share `scanlib.py`: it reads CSS rules, markup tags and JS objects out of a file's text. None of these lines needs a project's scale.

The page checks for touch and motion share `probelib.py`. H2 and H3 are page checks at phone size: the gap between tappable parts, and the text size of fields. H4, I1, I3, I8 and I10 have a probe half beside their scan half. H4 presses each part a person taps and slides off before letting go, so nothing is clicked. It compares the part's look before and while pressed. I1, I3, I8 and I10 tap each part that may open something, such as a menu button, and read each motion the browser runs: its element, properties and declared time. I8 taps again, or presses Escape, to close. I10 opens the page as a device that asks for less motion. A motion a script draws frame by frame is not seen. With `--page`, a line that has no probe half yet is "not measured: the check holds no probe yet". A clean stand-in folder for a line with both halves runs its probe only when its name starts with `clean-page`.

The page checks for a screen's structure, A7 to C20 in groups A to C, also use `probelib.py`. A12, A15, B3, B7, B8, C14, C15 and C20 only look, scroll or resize the window. A7, A14, B9, C10, C17 and C18 act on the page: they tap, follow a link, type or send a form. Before each tap they ask ticket 189's guard (`probelib.guard`, which uses `probe_kit.py`'s list and the project's `safe_to_tap`). A part that sends, pays or deletes is not tapped: it is "not measured: risky control". They also stop every request that could change something (`probelib.block_writes`). A14 replays each job and prints its tap count beside the spec's, as "3 taps, spec 4"; a higher count is named. A2 and B2 are Scan lines only.

The Probe lines of groups P, Q and S (ticket 193) press keys and read where the focus goes, and read tables. They share the key, focus and color helpers at the end of `probelib.py`, and tap only what probe_kit's risky-control guard allows.

Ticket 204 built scan checks for type, color and shadow: J3, K9's scan half, K10, K11, K13, L16, M2, M3, M4, M7, M14 and R1. They read CSS rules through `scanlib.style_rules`. It gives each rule with its variables read through, and with the other rules for the same selector. `scanlib.shadow_layers` splits a box-shadow into its layers in px, and `typed_shadows` reads each shadow once, where its numbers are typed. M7 compares shadow drops by kind of part, in the line's order, and names a part that floats above a kind the line puts higher. L16 reads the markup for a fill set on one class or id.
- Q1 presses Tab through the page and lays a picture of each part without focus against one with focus. No change is no visible ring. An outline under 2 px, or under 3 to 1 against the color behind it, fails too. The browser's own ring passes.
- Q2 names a focused part that sits wholly under a fixed or sticky bar. Q3 opens each dialog a button opens: the focus must move in, Tab must stay in, Escape must close it, and the focus must go back to the button.
- Q4, Q5 and Q6 press the keys of a grid, a search-and-pick field and a tab set. Q9 presses Enter in a field and Ctrl+Enter in a text box; the submit is stopped before it leaves the page. Q5 and Q9 never press Enter in a form whose own button looks risky, and S4 never ticks a risky row checkbox: each is "not measured: risky control". A form that needs values before it submits is "not measured" in Q9.
- Q10 lays the page out 320 px wide (400% zoom of a 1280 px screen) and names the part that makes it scroll sideways. S10 does the same at 1280, 1440 and 1920 wide.
- S1 scrolls each tall table past its header, and each wide one past its first column. S4 reads a pick table's checkboxes and ticks one row to look for the batch bar. S5 reads cut column titles, and S8 reads row heights.
- P7 opens the page again, listening for an alert box, and looks for a modal alert. P9 taps for a notice and reads its close button, how long it stays, and whether a second one stacks. P11's probe half and P13 hover each part with a hover note. Q8's probe half submits each form empty, and an error the page shows must be announced.

Ticket 205 built 8 lines no other ticket built. Its four probes tap and press nothing, and each blocks writes first.
- D6 gives each short label (a button, tab, menu item, nav link, form label or column title) 40% more text, one at a time. It names a label whose longer text is cut, runs out of its box, or makes the page scroll sideways.
- E2 opens the page again, holding each request its scripts make: something must show it is loading. Then it makes those requests fail: something must show they failed. A page with no such request is not judged.
- E4 names text drawn past the edge of its box, and a number or date that its box cuts. Other text may end in an ellipsis.
- E7 opens the page again while it listens to the console, and names each error and each picture that did not load. It reads pictures through `probelib.pictures()`, as O8's probe does.
- The scans: F12 names a search whose key handler sends a request with no debounce or timer, or with a wait under 100 ms. O6 names a button that holds only an icon and has no name. S7 names a number column, or its header, that does not align right. S9 names a table of one or two columns, and a table's toolbar with more than five actions.

`markup.py`: the tag reader for groups A to D, P and Q; `scanlib.py`: the CSS and tag reader for G to I.

The page checks for spacing and type (the Probe lines of groups J and K, and C21 and E6) share `layoutlib.py`. It reads each part's visible box and how each text is set. A gap is measured from one visible edge to the next, not from a hidden box, as line J12 says. A part's visible edge is its border box when it shows an edge: a border, a background, a shadow, or a part the browser draws. Otherwise it is the edge of what it holds that shows. Text's edge is its line box: each drawn line, as tall as its line height, as a design tool shows a text box. The body text size is the size most characters are set in, outside headings and buttons. J1 reads the project's "space" scale from its design file: with none, J1 is "not measured: no scale". A page stand-in folder may hold a `ui-ux.json` and its design file; the stand-in test passes it with `--project-file`. J1 has both halves in one `j1.py`: 186's scan (`scan_project`) and this page check (`measure`). Its page stand-ins are named `bad-page*` and `clean-page*`, as for 190's lines.

## Values from the design file

T9 and the Scan halves of J1, J2, N2, L15 and L1 share one reader in `scanlib.py`, `value_sites()`. It reads every value a project types: CSS rules and `<style>` blocks, `style="..."` attributes, JSX and Vue style objects, SVG `fill` and `stroke` attributes, and Tailwind classes that type a value in brackets, such as `p-[13px]`. A CSS variable is read through to each of its definitions, in each theme, and a raw value is named where it is typed: `--gap-odd: 10px (for gap)`. A definition used many times is one finding. A definition no rule uses is not read. Text in comments, strings and `url()` is never a value, and the design file is never read as code.

- J1 (warn, as every J line): a margin, padding, scroll margin or gap off the space scale. J2 (warn): a top, right, bottom, left or inset off the space scale; off-screen text, at -999px or less, is left out. A comment on the same line that notes an exception, such as `/* exception: centres the dot */`, leaves the value out of both.
- N2 (warn): a border radius off the radius scale. A pill or a circle, 999px or more or a %, is left out.
- L15 (warn): a raw color. A color typed in a rule is raw even when the design file has it, as it cannot follow a theme; the finding names the design file's name for it. A color in a variable's definition is raw only when the design file does not name it, among its colors or inside one of its shadows.
- L1 (warn): an opaque pure black or pure white: in hex, a name, `rgb()`, `hsl()`, `hwb()`, `lab()`, `lch()`, `oklab()`, `oklch()` or `color(srgb ...)`, and the Tailwind classes such as `text-black`. A color with any see-through in it is not pure. L1 needs no design file.
- T9 (warn): every value, by its kind: a gap or position on the space scale, a text size on the text scale, a corner on the radius scale, a motion time on the duration scale, a z-index on the z scale, a shadow from the design file's shadows through a variable, and a color as L15 reads it. A kind whose scale the design file lacks is not measured, once, when the code types a value of that kind; the other kinds still run. A motion time of 1ms or less, as in a reduced-motion reset, is no motion. A z-index of 1 or -1 orders a part against its neighbour and is left out; any other z-index keeps its sign.

Zero, keywords such as `inherit`, `currentColor` and `none`, `%`, `em`, viewport units and math such as `calc()` are left out. So is a variable read inside `calc()`, as in `calc(var(--unit) * 4)`: it is a factor, not a step. So is a hairline `-1px` gap or position, as in a screen-reader-only rule or a border overlap. A color function with a variable inside it, such as `hsl(var(--background))` or `rgb(0 0 0 / var(--alpha))`, is not a typed color. A variable's name keeps its case: `--Gap` is not `--gap`. Markup inside a `<script>` or a JS string is not read. A length in rem is read at 16 px. With no design file, every one of these lines but L1 is not measured.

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

   A check that needs a scale calls `scale("space")` from `uiux_core.py`. It gets the steps from the project's design file. With none, the line is "not measured: no scale" for it. Even a check's own `except Exception` does not hide that. A check that needs the whole design file, its colors and shadows too, calls `design()`, which is not measured the same way. J1, J2, N2, L15 and T9 need the design file (below), and L1 reads its colors when there is one; K4 and O8 do not read it yet.

   A check sets `HOUSE = house_result(LINE)`, from `scanlib.py`, when its line may be a house warn line. Its file still gives `fail`, never `warn`: the command turns the fails of a house warn line into warns. A check with no `HOUSE` is a house fail line, as H1 is.

   Each one yields a `Finding` for each fault. A scan finding has `part={"file": path, "line": n}`. A probe finding has `part={"page": run.label, "element": ...}`. Use `judge(value, limit, near)` from `uiux_core.py` to get pass, near or fail.
2. Add `tests/standins/<name>/` with two kinds of folder:
   - `bad/`, or `bad-<case>/`: a small made-up page that breaks the line, and `expect.json`. It holds `kind` (`scan` or `probe`), `app`, and the `part` and `value` the output must name, and may add `limit`. A house warn line adds `"result": "warn"`.
   - `clean/`, or `clean-<case>/`: a small made-up page that keeps the line. The tests run each part of the check on it, at each kind of app the line fits.

The scan never imports Playwright. Import it in a probe check only inside `measure`. The page code lives in `probe.py` only.

## Tests

`python -m pytest ui-ux/tests` runs them. The tests serve the stand-in folders from a small local web server, so a probe check can hold a request with `page.route()`. Tests that open Chromium are marked `browser`. On a machine with no browser, run `python -m pytest ui-ux/tests -m "not browser"`.
