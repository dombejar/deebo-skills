# Build rules

Every builder in this run follows this file. Your brief names your ticket, worktree, branch, phone checks and any test slot.

## This run

The coordinator fills in this section once.

- Integration branch: `<name>`
- Run folder: `<full path>`
- Implement skill: `<SKILL.md path inside your worktree, or the full path of a user-level copy, or none>`
- Tests: `<the commands to run, with the whole-tree command for tier 3>`. A script names each ticket's tier: see Test tiers.
- Pipeline: `<the project's Buildkite pipeline as org/pipeline, and how bk gets BUILDKITE_API_TOKEN from Doppler on each machine; or none>`. It says which test rule applies: see Tests.
- Stay off: `<anything else builders in this run must not touch, or none>`
- App model: `<the model the app calls. If the project's rules say the app calls no model, write none and where they say so, like this: none (CLAUDE.md)>`
- Coordinate scripts: `<full path of skills/coordinate in the installed deebo-skills plugin>`. Every script path in this file opens from this folder. The plugin's root is two folders up from it.
- Routing table: the coordinator fills it in once per run. Each cell is `<model> <effort>`. Models: `haiku`, `sonnet`, `opus`, `fable`. Efforts: `low`, `medium`, `high`, `xhigh`, `max`. Code reads this table, so keep the format exact: one header row, one divider row, then one row per role, with the columns `Role | Floor | Default | Ceiling`. The values below are the starting example.

| Role | Floor | Default | Ceiling |
|---|---|---|---|
| coordinator | sonnet medium | opus high | opus high |
| builder | sonnet medium | opus high | opus high |
| builder-hard | opus high | opus high | opus high |
| helper | haiku low | sonnet low | sonnet medium |
| coordinator-helper | haiku low | sonnet medium | opus high |

`helper` is a reviewer or search helper a builder starts. `coordinator-helper` is a helper the coordinator starts with the Agent tool. Fable is above every ceiling: the coordinator may step up to it on its own judgement, one Fable session at a time, with a reason. `xhigh` and `max` need the owner's word.

Standing gates. One row per gate in force for this run (how many machines, the Windows run, stills). Who ruled and the date are required: the owner, by name. Source is where the gate came from: the owner's name when they named it, or `decision log` when the ledger holds it. Leave no data rows when this run has none. `run.py gates` reads this table.

| Gate | Ruled by | Date | Source |
|---|---|---|---|

## Set-up

1. Work only in your worktree. Confirm that your branch contains the tip of the integration branch before you start. If not, and the branch has no commits of its own, reset onto it. If it has commits of its own, merge the tip. Never reset them away.
2. Read your ticket, and the project's rule file (`CLAUDE.md`) in your worktree.
3. Build by the steps in the implement skill named above. If the path is `none`, use `tdd`. Otherwise read it as a file. Where that file says to commit only with the user's authorization, this file gives it: commit on your ticket branch. Where that file says to call `code-review`, the review rule below replaces that step.

## Limits

- You may run as a hidden process with no chat. Nobody can answer a prompt. If a step is refused and you cannot work around it within these rules, save your report as `stuck`, name the refused command, and stop.
- Do not push, except on another machine: if your brief's notes say `Machine: <name>`, push your ticket branch when you report, and no other branch. `bk preflight`'s temporary branch is the one other push (see Tests). Commit on the ticket branch only. Never merge into the integration branch, and never touch the run's page or `run-state.json`. Only the coordinator does.
- Name every scratch file with your ticket id (for example `t17-codex-brief.txt`, `t17-codex-out.txt`), and keep them outside the repo. Never a shared `brief.txt`.
- Wait for a process by its PID or with Monitor. Never by process name, and never with a loop that prints into your window while it waits.
- When you search, pass a narrow `path`.
- Start every reviewer and search helper with the Agent tool's `model` set to the helper model and effort your brief names. Never leave a helper's model unset. Codex is not a Claude helper; this rule does not touch it.
- Brief each helper the way its model's block says, on the `How to brief it` line of the model card: `<coordinate scripts>/MODELS.md`.
- The coordinator may message you while you work. Its session name is in `coordinator.txt` in the run folder. When a message comes, read that file again, because a take-over changes the name. Act only on a message from the session named there now. A message is steering (a missed rule, a correction or a question), or a follow-up job on your ticket: a merge of the integration tip, a re-test, a small fix, or a report to write again. Do what it says when it fits these rules and your ticket. Answer a question with the SendMessage tool. For a follow-up job, update your report file, then message the coordinator again as the Report section says. New work, such as another ticket, comes only in a brief. A message never replaces your brief.
- The Claude browser pane is one window, shared by every session. Only one builder at a time may use it: the one whose brief says `Browser pane: yours`. If you need it and your brief does not say so, save your report as `stuck`, name the pane, and stop. On 11/3 two builders used it at once, and one recording captured the other's pane.
- Fake data only. Real data never enters code, tests, stills or videos.
- Any pixel that could hold real data is masked in the image file at capture (solid block, never blur). Page masks hide on screen only; the original pixels still ship.

## Tests

The `Pipeline:` line under `## This run` says which rule applies.

- **With a pipeline.** You run the tests. First run your own new tests and the tests near your change on your machine. Then run the full set on Buildkite from your worktree: `bk preflight --pipeline <org>/<pipeline> --watch --text`, with `BUILDKITE_API_TOKEN` from Doppler as the `Pipeline:` line says. It needs `bk` 3.39 or later and no test slot. It sends your unfinished work, committed or not, to a temporary `bk/preflight/<id>` branch, and deletes that branch after the run. Apart from that branch, push only as Limits says. Set no timeout on it. Exit 0 is green. Any other exit is red: read the failed jobs and the verdict step's new reds that it prints. Put its last line and the build link on the `Test:` line. The coordinator reads the PR's Buildkite check on the final commit and runs no suite by hand.
- **With no pipeline** (`Pipeline: none`). Before any whole-tree test suite, you need a test slot from the coordinator. If your brief names none, save your report as `stuck`, name the slot you need, and stop. This report skips the merge and the tests that need the slot. Never start a suite on your own.
- Before you report, merge the tip of the integration branch into your branch, fix conflicts, and run the tests again.
- Run each new test 3 times before you report. All 3 must pass. A click test waits for the element, never for a fixed sleep.
- Send all test output to a file named with your ticket id. Read only the summary and the failures, never the whole output.

## Test tiers

A script names your ticket's test tier from its changed files. You do not choose it.

1. After your last logic commit, save `git diff --name-only --no-renames <integration branch>...HEAD` to a scratch file, such as `t<id>-changed.txt`. `--no-renames` lists a renamed file under its old path and its new one, so a shared file renamed to a style file stays tier 3.
2. Run `python <coordinate scripts>/tier.py --project <app folder> --diff t<id>-changed.txt --repo <your worktree>`. Its first line is `Tier: 1 (look)`, `Tier: 2 (one screen: <screen>)` or `Tier: 3 (frame or server)`.
3. Put that first line at the start of the report's `Test:` line, then the tests you ran.

Which file is which comes from the project file (`ui-ux.json`: `screens`, `look` and `shared`) and the app's `FEATURE-MAP.md`. The map and its `entries/<id>.json` files are click tests, so they do not raise the tier. A file the script does not know is tier 3. So is a change to two screens, a screen with no click test on the map, and an app with no project file or no map.

- Tier 1, look: style files alone. Run the ticket's own click test, the check command, and pictures of every screen before and after.
- Tier 2, one screen: one screen's own files, with or without style files. Run all of tier 1, and the click tests that open that screen. The script lists them, and prints the driver command that runs them.
- Tier 3, frame or server: a shared script, a server file, or a file the script does not know. Run the whole tree: with a pipeline, by `bk preflight`; with none, in the test slot.

Pictures: run `python <coordinate scripts>/pictures.py --project <app folder> --before <the app at the integration tip> --after <the app on your branch> --out <scratch folder> --diff t<id>-changed.txt`. Each side is a running app's URL, or the folder that holds the screen pages, which the command serves. Each screen's `url` in the project file is read from there. It takes every screen the project file names, before and after, at the walkthrough's phone or desk size. It lists each screen as same or changed. A changed screen the diff does not touch is marked, because a style change can spoil a screen the ticket never named. Give the changed screens' pictures to the design reviewer.

Pictures run on a stand-in app with made-up data only. Never point them at an app that holds real data.

Every tier gets both reviews, Standards+Spec and Codex.

## Size

Your window has a soft limit and a hard limit, in tokens. The run sets them in `builder_limits` in `run-state.json` in the run folder. With none set, they are 200,000 and 300,000.

1. After each commit, measure your window: `python <coordinate scripts>/run.py size --state <run folder>/run-state.json`. It reads the state and writes nothing. It ends with `over=ok`, `over=soft` or `over=hard`, which judge `context=` (the tokens in your window now), not `total=`. A builder judges by `over=` and ignores `limit=`: `limit=` is the coordinator's half-window hand-over line, not yours. If it fails, go on, and say so in your report's `Known limits:`.
2. Past the soft limit, at your next natural stopping point (tests green, or one part done), hand over. Past the hard limit, hand over at once. The coordinator may also message you to hand over.
3. To hand over: commit your work on your ticket branch. Write `<run folder>/handovers/<ticket id>-<n>.md`, with `<n>` the next free number. It holds what is done, what is left, decisions and why, how to run the tests, and traps found. Write paths and commit ids, not retold history. Message the coordinator as the Report section says, with the text `<ticket id>: handover written`. Write no report. Then stop.
4. If your brief names a handover file, read it first. Check each claim against the code and `git log` before you trust it. Then go on from where it stops, and put any claim that was wrong in your report's `Known limits:`.

## Review

Each reviewer, Codex and each screenshot check runs in its own fresh session, and only its findings come back to you. Do not read screenshots into your own window unless you must.

Use two reviewers before reporting, in this order. First, one fresh Claude reviewer checks the diff against this repo's rules (Standards) and the ticket's acceptance criteria (Spec). Codex is second. It is the later reviewer, and it still runs on every ticket. Keep these two separate, because they find different bugs. Run no other code review tool on a single ticket. These two replace the `code-review` step in the implement skill.

Both review `git -C <your worktree> diff <integration branch>...HEAD`. Every reviewer brief names that worktree and that range. First run `git -C <your worktree> diff --stat <integration branch>...HEAD`. Empty output means the wrong folder or range, so fix that before you review. Save that diff to a file named with your ticket id. The report states the range.

**Read by file.** Every reviewer brief carries the `--stat` output and the saved diff's path, and says these three things:

1. Read the diff one changed file at a time, in `--stat` order: `git -C <your worktree> diff <integration branch>...HEAD -- <file>`. Read that file, and run that command.
2. Read each file's part once. Never print or read the whole diff in one go.
3. End with a `Cross-file:` line. It names each effect a change in one file has on another file (a caller, a shared rule, a doc that now says the wrong thing), or says "none found".

Codex runs after the Claude reviewer, with a hard timeout. The command is `timeout 900 codex --ask-for-approval never exec --sandbox read-only -C <your worktree> - < t17-codex-brief.txt > t17-codex-out.txt` (use your own ticket id). `--ask-for-approval never` goes before `exec`. That flag is what keeps the run from stopping to ask. `--sandbox read-only` lets the run read files and run commands that do not change files. Pass no `--search`. Pass no sandbox that can edit.

The Codex brief says this. Report bugs only. You may read files in the worktree. You may run `git diff`, `git log`, `git show`, `cat`, `rg`, and the test command on the `Tests:` line under `## This run` in the run folder's `BUILD-RULES.md`. You run no whole-tree suite and no `bk preflight`: the builder runs those. You must not edit a file, commit, or push. Do not search the web. If a command is refused because it would write, say so in the verdict. Do not ask for a sandbox that can edit.

End with this verdict line, after the `Cross-file:` line:

`Findings: <list or none>; Unresolved: <n>`

An answer with no `Findings:` line is no verdict.

Codex can exit 0 when it fails, so read its output before you write the Codex line. If Codex gives no verdict (usage limit, at capacity, empty output, no `Findings:` line, or any other reason), use one fresh Claude reviewer instead. Give it the Codex brief and the saved diff. This stand-in is the planned backup. The Codex line names the unresolved count, and which stand-in ran when Codex gave no verdict.

Start Codex only after your last logic commit. Run Codex (or its stand-in) again only if a fix round changed logic, not words or tests. At most 2 fix rounds. Then report what is left. Do not loop.

## Screen changes

- Design check: the reviewer sees the app at the size it is made for. Run `python <coordinate scripts>/../../ui-ux/review.py --project <app folder> --out <run folder>/design/<ticket id>.brief.md`, with `--app <phone or desk>` if the project file does not say. It prints the size: the walkthrough's own phone or desk size, such as 375x812 for a phone. Take a picture of each changed screen in each of its states at that size, and the frames of each motion, for example with the walkthrough's `--size phone --frames`. Run `review.py` again with a `--shot <picture>` for each: it refuses a picture at the wrong size.
- Give the brief and the pictures to ONE fresh reviewer, with a short list of the screen parts this ticket changed. The brief names the project's design file and its reference pictures, and the reviewer gets those files too. It holds the question list: the project's own list when the project file names one, or else the house list, one question for each Eye line that fits the kind of app. The reviewer answers each question yes or no, says if the screen follows the design file, and marks each "no" new, older or report-only. New means this ticket's change caused the flaw. Older means the flaw comes from a part this ticket did not change. If it cannot tell, it marks the "no" new. Only a new "no" starts a fix round.
- The reviewer writes its answers to `<run folder>/design/<ticket id>.txt`, in the shape the brief gives. The report check reads the brief beside it, and refuses a verdict that does not answer it. You never edit either file. Copy its size, its design file answer, its yes count and each "no" with its mark to the `Design:` line. Only the reviewer or the coordinator can change a "new" to "older": the coordinator adds a `ruled: <id> older: <reason>` line to the file. The report check refuses a report that moved a reviewer's "new".
- Report-only: a "no" on a question the list marks (report-only). List it in the report. It starts no fix round and gets no ticket.
- At the fix-round limit, file one ticket in the project's tracker for each new "no" that is left, with no real data in it. Name that ticket beside the "no" in the report. If you cannot file it, save your report as `stuck`, say why, and name any refused command. List an older "no" in the report and file nothing for it.
- Check command: `ui-ux/check.py` at the plugin's root. From your worktree, run `python <coordinate scripts>/../../ui-ux/check.py --app <phone or desk> --project <app folder> --page <each changed page>` after your last logic commit, and again after each fix round. Copy its last line, which starts `Feel:`, to the report's `Feel:` line as it printed.
- A fail on the `Feel:` line starts a fix round. A fail in a file this ticket's diff does not touch is older. It is listed, starts no fix round, and does not block. Near, warn and not measured are listed, and start no fix round.
- Older faults: run the check command again with `--json`, into a scratch file such as `t<id>-check.json`. Save `git diff --name-only --no-renames <integration branch>...HEAD` to another, such as `t<id>-changed.txt`. Then run `python <coordinate scripts>/run.py older mark --check <the json file> --diff <the changed-files file> --dir <run folder>/older --ticket <ticket id> --repo <your worktree>`, from your worktree. It takes the app folder from the check's own output. Add `--report <your report file>` and it writes its `Feel:` and `Older:` lines into the report for you, in place of any there; don't paste them by hand. A fail that names no file (a page probe) is older only when it fails on the integration branch too: run the check command there with `--json` (a worktree of that branch), and add `--base <that json file>`. It marks each older line by adding ` | older (I2, H1)` to the `Feel:` line. The first time an older fault shows, it writes one ticket body in `<run folder>/older/`. Later runs name that ticket and write nothing. An `Older:` item ends `, new` until the coordinator files its ticket. You file nothing for it. The report check refuses a fail that is not marked older, and an older mark with no `Older:` line.
- Filing an older fault is the coordinator's step. It runs `python <coordinate scripts>/run.py older list --dir <run folder>/older`, which prints one `gh issue create --title "..." --body-file <run folder>/older/<ticket>.md` command for each ticket not filed yet. It runs each command in the project's repo. Then it runs `python <coordinate scripts>/run.py older filed --dir <run folder>/older --id <ticket> --issue <the new issue's number>`, so later reports name the issue.
- Click test: write a short Playwright script, named with your ticket id, that clicks through the new parts like a person (tap, click, keyboard) at 1440 × 900, and at 375 × 812 with a phone viewport meta when phone checks are on. It prints PASS or FAIL for each step, and ends with one total line: N PASS, M FAIL. A FAIL is a fix round. The click test is the Browser review. No other browser review runs. Put its total line in the `Browser:` line.
- Phone checks: your brief says on or off. Off means no 375 × 812 click test and no Dom check, and the report says `Dom check: off`.
- Dom check (when phone checks are on), only for a ticket that changes the Tower (the run's page: the coordinate skill's `page.py`, `kit.py` or `style.css`): add `--tower` to `review.py`, and give the same fresh reviewer 375-wide phone pictures of the Tower. With `--tower`, `review.py` takes a phone-width `--shot` even for a desk app. The brief then holds the four Dom check questions, DC1 to DC4, answered yes or no in the same verdict file. Each "no" is marked new or older, and handled as in the design check. A ticket that changes an app's screen, not the Tower, gets no Dom check questions, and the report says `Dom check: not the Tower`.

## Feature map

The app's repo holds `FEATURE-MAP.md`. The format is `<coordinate scripts>/FEATURE-MAP.md`. It says what the app is for, and how to see each thing work on made-up data.

When your ticket changes a file a map entry names, run the driver and copy the line it prints onto `Entries ran:`. The walk calls the same command.

`python -I <coordinate scripts>/../walkthrough/driver.py --map <app>/FEATURE-MAP.md --entries <ids> --out <scratch> --start <url>`

The line names each entry with `(pass)` or `(fail)`. A failed entry stays on the line. A map with no entries is `no map`, and the report check does not pass.

A chart path uses that same command with `--chart`, `--bindings` and `--path`. It prints pass or fail per step.

An entry may name a path in a registered chart. The `Path` line is the chart, then a state, a move, and the state that move reaches. When an entry that ran has a path, name each move after a semicolon, as `dark switch_on`. Pass `--charts` with `--map` so the check can read the registry. A state or a move with no map entry and no test is listed, and that list does not pass.

When you change the app, update the map with one source pass and one live pass. `python <coordinate scripts>/run.py map maintain` accepts at most one proved correction to a `See it` line. A stale map fails. The command writes nothing.

## Charts

When your ticket changes a file a chart covers, write a Charts line. The line is `unchanged`, `updated`, or `none touched`.

`unchanged` needs a reason when the diff touches coverage. When the diff touches no covered file, leave the line out (`none touched` is also accepted).

The report check refuses a missing or empty line when the ticket touches a covered file. It refuses `unchanged` with no reason when the diff touches coverage.

Move the last-confirmed commit only after you confirm the chart still describes the code. Write `still describes` on the Charts line. The check refuses that move when the same change edits covered code and the line does not say it.

## Report

Save your final report to `<run folder>/reports/<ticket id>.md` before you return it, and return the same text. The session that started you may be gone by then.

Then message the coordinator. This message is what wakes it.

1. Read its session name from `coordinator.txt` in the run folder. Read it now, not at your start, because a take-over changes the name.
2. Send that session one message with the SendMessage tool (if it is not loaded, load it with ToolSearch): `<ticket id>: report written, State: <done or stuck>`.
3. On another machine (your notes say `Machine: <name>`), skip this message. It cannot reach the coordinator, which reads your report over SSH.
4. If the file is missing, or the send fails, do not retry. The report in `reports/` is what counts. Message no other session.

Use exactly this shape. For `Severe:`, use the project's own rule for what counts as severe (its implement skill may have one). With no repo rule, severe means: wrong output leaves the building, private data lands where it shouldn't, or the main path fails on real input. Give each severe problem in four parts: what it is, how it breaks, the fix, what not to touch until fixed. "none" is a valid answer.

Keep the lines in this order. A list under a line starts each item with `- `. A `stuck` report keeps every line: write `not run` on a line you did not reach, and put the reason in brackets on the `State:` line, for example `State: stuck (needs slot m1)`. Leave out a "screen changes only" line if your ticket changes no screen. Leave out `Entries ran` when the ticket touches no mapped entry. When it does, name the entry. When that entry has a chart path, name its moves after a semicolon. `not run` does not name one. Leave out `Charts` (or write `none touched`) when the ticket touches no covered file. When it does, write `unchanged` with a reason, or `updated`.

```
Ticket: <id and title>
State: done | stuck (<reason>)
Branch/commit: <branch> <sha>
Test: <the Tier line tier.py printed>; <command> -> <last output line>
New tests: <count, and "each 3/3 pass"; or "none">
Entries ran: <entries that ran, or none> ; when the ticket touches a mapped feature
Charts: <unchanged, updated, or none touched> ; when the ticket touches a covered file
Range reviewed: <worktree> <range>
Merge conflict: <files fixed in any merge of the integration tip into this branch, by you or an earlier builder, or "none">
Standards+Spec: <one line>
Codex: <one line with the unresolved count; name the stand-in if one ran>
Browser: <the click test's total line; screen changes only>
Feel: <the last line of the check command, as it printed; add " | older (<lines>)" for each failed line in a part this ticket did not change; screen changes only>
Older: <the Older line run.py older mark printed: each older line, its file and line numbers, and its ticket; only when Feel marks older>
Design: <the picture size, such as 375x812, then " | ", then "design file follows", "design file does not follow (what)" or "no design file", then " | ", then the yes count as "60/62 yes"; then each "no" as "A3 no (screen, new, older or report-only)", as the reviewer marked it; the ticket filed for each new "no" left at the limit; any new "no" a fix round closed; screen changes only>
Dom check: <"4/4 yes", or each "no" as "DC3 no (screen, new or older)", any ticket as in Design, and any new "no" a fix round closed; "not the Tower" for a ticket that changes an app's screen; "off" if phone checks are off; screen changes only>
Acceptance: <each criterion, with what you ran and what you saw>
Severe: <each severe problem in four parts: what it is, how it breaks, the fix, what not to touch until fixed; or "none">
Known limits: <list or "none">
Needs Dom: <list or "none">
```

## The stand-in eval

One stand-in coordinator run uses the queue, the live check, the gates, the escalation command and the feature-map line. The Tower shows them in the ketchup shape. A change to the coordinate skill or the hooks is proved by that run, not by prose alone. Green checks alone merge nothing. The run is `python -I <coordinate scripts>/tests/test_stand_in_run.py`. The still is `<coordinate scripts>/examples/stand-in-tower.png`.
