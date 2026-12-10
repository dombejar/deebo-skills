# Run state (input to `page.py`)

`python $C/page.py build --state run-state.json --out page.html` (`$C` is the coordinate skill's folder in the plugin, the folder that holds this file)

One JSON object. Every key is optional except where noted; missing keys give an empty section. All text is escaped on output, so write plain text (near-ASD-STE100: short sentences, one idea each). Same state gives a byte-identical page. The page never reads the clock, so put times in the state.

```json
{
  "run":   {"title": "...", "owner": "Dom", "date": "2026-11-03", "sheet": "1 of 1", "updated": "18:40", "checked": "2026-11-03 18:40", "url": "https://claude.ai/artifact/...", "start_commit": "<sha>"},
  "right_now": "One or two sentences. Where the run is, and if anything needs Dom.",
  "needs_you": ["plain string", {"ticket": "t-19", "text": "What Dom must decide."}],
  "phases": {"current": "Build"},
  "gates": [{"id": "G1", "status": "passed", "label": "optional text", "why": "optional text"}],
  "wip_limit": {"sonnet": 2, "opus": 2, "fable": 1},
  "tickets": [
    {"id": "t-24", "title": "...", "state": "building", "owner": "builder-1",
     "blocked_by": ["t-23"], "reason": "only for stuck", "mark": "small",
     "model": "opus", "effort": "high", "role": "builder", "model_reason": "only when above the default",
     "size": 212000, "size_note": "only when no size can be read", "handovers": 1,
     "size_peak": 240000, "tokens": 1800000, "token_sessions": {"<session id or name>": 1800000},
     "fix_rounds": 1, "fix_rounds_fresh": 0, "superseded": 1}
  ],
  "builder_limits": {"soft": 200000, "hard": 300000},
  "progress": {"done": 4, "total": 10,
               "scope_history": [{"label": "11/1", "done": 0, "total": 8}]},
  "stills": [{"image": "media/t-23-s1.png", "ticket": "t-23", "caption": "At most 2 short lines."}],
  "log":    [{"time": "17:10", "text": "..."}],
  "limits": ["text"],
  "parked": [{"item": "text", "reason": "text"}]
}
```

- `run.checked`: the date and time of the coordinator's last check (`YYYY-MM-DD HH:MM`, the coordinator's local clock). Write it with `run.py check` (`--at` gives a time instead of the clock). It shows first in Right now: `Coordinator last checked: Tue 3 Nov, 18:40`. A small script on the page adds the age from the phone's clock, and past 2.5 hours it turns the line red and says: `That is too long: the run may have stopped. Send the coordinator any message to wake it.` The script reads the time in the phone's time zone, so a phone in another zone than the coordinator's computer gets the age wrong. Left out: no line. A value that is not a real date and time fails the build and names `run.checked`.
- `run.updated` shows in the Right now header. `run.sheet` defaults to `1 of 1`. `run.url` and `run.start_commit` are the coordinator's notes, and the page does not show them.
- `needs_you`: the pill `Needs you: N` and the list show only when this has items.
  - The model card check adds one item here: `run.py models --state run-state.json --card MODELS.md --today YYYY-MM-DD --ids <id,id,...>`. `--ids` are the current Haiku, Sonnet, Opus and Fable ids from the `claude-api` skill's Current Models table. The page never reads the clock, so `--today` gives the date.
  - It adds one line when the card's `Checked:` date (the line above its first `## ` block) is more than 30 days before `--today`, or when an id in `--ids` has no block (a `- Id: \`<id>\`` line). The line says what is stale or missing, and that an HQ ticket refreshes the card. The same line already in `needs_you` is not added again.
  - A fresh, complete card writes nothing, not even the page. Refused, with nothing changed: a `--today` or card date that is not a real `YYYY-MM-DD`; a card date after `--today`; a card with no `Checked:` line; a card file that cannot be read; an empty `--ids`.
- `phases.current`: one of `Spec`, `Tickets`, `Build`, `Review`, `Walk`, `Merged`. The roadmap draws the six stations in that order and puts "you are here" on the current one. `Video` is the old name of `Walk`. A state that still holds it builds, and the page shows `Walk`.
- `gates`: ids `G1` (spec approved, after Spec), `G2` (walk passes, after Walk), `G3` (merge go, before Merged). `status` `passed` draws a blue signal; anything else (`waiting`, `failed`) draws a red one. A missing gate counts as waiting.
  - `G2` is written by `run.py walk --state run-state.json --result "<the batch walk's one-line result>"`, never by hand. It sets `status` to `passed` or `failed`, and `why` to the reason in plain words. On a pass it also sets a short `label`, which shows beside the signal: `walk: model call shown` or `walk: app calls no model`. On a fail it drops the label. It adds the result line and the reason to `log`.
  - `G2` passes only when every step passed, the privacy review says `PASS`, and one of these holds: the line names the model that was called, or the `App model` line in the run's `BUILD-RULES.md` (its `This run` section) says `none (<the rule file or ticket that says so>)`. The file is the one beside the state, or the one `--rules <path>` names. A missing file or line, a line outside `## This run`, two such lines, a `none` with no source, any text after the closing bracket, a source that names no file (`CLAUDE.md`) and no ticket (`t-3`, `#198` or `ticket 198`), or a source that is only the coordinator, means the app calls a model.
  - `why`: optional text on any gate. The roadmap's label for screen readers says it after that gate. Refused, with nothing changed: a `--result` that is not in the walk's shape; a model that is neither a name nor `none shown`, such as `unknown`, `unclear` or `not shown`; a `--time` that is not `HH:MM`.
- `tickets[].state`: `to_build`, `building`, `review`, `done`, `stuck`. Any other value is an error (the build fails). `stuck` tickets get their own red column and show `reason`.
- `tickets[].machine`: optional text, the machine profile name of a builder on another machine (HQ #40, "Builders on another machine" in `SKILL.md`). The card says `builder-3 on studio`, and the builder's line on the roadmap `builder-3 · studio`. Set it with `run.py ticket ... --machine studio`; `--machine ""` clears it. Not text fails the build.
- `tickets[].owner`: the builder name. One branch line per distinct owner. With more than 4 owners, the owners whose tickets are all done share one grey Done line under the live lines (first 10 drawn, then "+n more"), and a "Live now" line above the map names the live tickets. Tickets with no owner wait on a dotted spur at the Tickets station (first 5 shown, then "+n more").
- `tickets[].model`, `effort`, `role`, `model_reason`: the model and effort the ticket's builder runs on, the role the pick was checked against, and why the pick is above the role's default. Write them with `run.py ticket --model <m> --effort <e> [--role <r>] [--model-reason <text>] [--doms-word]`, never by hand.
  - The check reads the routing table in the run's `BUILD-RULES.md` (its `This run` section): the file beside the state, or the one `--rules <path>` names. The state holds no copy of the table. A table outside `## This run` does not count, and the section must hold exactly one.
  - Models, lowest first: `haiku`, `sonnet`, `opus`, `fable`. Efforts: `low`, `medium`, `high`, `xhigh`, `max`. A pick is above another when its model is higher, or the model is the same and the effort is higher.
  - `role` defaults to `builder`, or to `builder-hard` for a ticket marked hard.
  - Refused, with nothing changed: a model or effort not in those lists; a role not in the table; a pick below the role's floor; a pick above the role's default with no `--model-reason`; a pick above the role's ceiling, unless it is `fable` with a reason, or `--doms-word` is given; `xhigh` or `max` without `--doms-word`; a ticket marked hard on any role but `builder-hard`; `--mark hard` with no new pick on a ticket whose pick is on another row; a step up that skips a model on the ladder (sonnet to fable skips opus), unless `--doms-word` is given. A pick below the default needs no reason. A first pick, a step down, a new effort on the same model, and a move up to the row's floor model (a ticket newly marked hard) are not steps up.
  - A new pick drops the old `model_reason`. A `ticket` call with no `--model` keeps the pick as it is.
  - `run.py pick --rules <BUILD-RULES.md> --model <m> --effort <e> [--role <r>] [--model-reason <text>] [--doms-word]` runs the same table check with no state, and writes nothing. `start-builder.ps1` calls it, so a start and a `ticket` call refuse the same picks. It has no state, so it cannot check the mark or the one-model step.
  - `run.py picks --state run-state.json` prints every ticket's pick as a run sheet `table` block (Model, Effort, Ticket, Why), lowest model first, with tickets that have no model last. Why is `model_reason`, else `marked <mark>`.
- `tickets[].mark`: `small` or `hard`, or left out. Write it with `run.py ticket --mark small|hard`, and clear it with `--mark none`. Any other value fails the build. A ticket marked small may start on its row's floor (SKILL.md). A ticket marked hard picks on the `builder-hard` row. A state with no mark builds and checks as before. The card does not show the mark.
  - The card shows `Model: <model>, <effort> effort`, and `Why: <model_reason>` when there is one. A ticket with no `model` shows neither.
- Builder size (HQ #23, "Builder size" in `SKILL.md`):
  - `builder_limits`: the soft and hard token limits for one builder's window. Left out: 200,000 and 300,000. Both must be whole numbers above 0, and soft no more than hard, or the build fails and names `builder_limits`.
  - `tickets[].size`: the tokens in the builder's window at the last measure. Write it with `run.py size --worktree <builder's worktree> --state run-state.json --id <ticket id>`, never by hand. The command reads the newest session transcript in that worktree's project folder, records its `context=`, and prints `over=ok`, `over=soft` or `over=hard`. It also prints `limit=`, `model=` and `window=`: the coordinator handover limit, half that model's context window. Only an exact known id has a window. Any other id prints `limit=none`. `--state` still prints `over=ok`, `over=soft` or `over=hard` from the builder limits. The builder size is still recorded. With `--state` and no `--id`, it only prints, and writes nothing. A builder uses that form on itself, with no `--worktree`.
  - `tickets[].size_note`: the stand-in where no size can be read, for example `1 h 40, 210 tool uses`. Write it with `run.py ticket ... --size-note "<text>"`. An empty note clears it. A size and a note replace each other.
  - `tickets[].handovers`: how many times a fresh builder took over from a handover file. `run.py ticket ... --handover` adds one and clears `size` and `size_note`.
  - The run's numbers (HQ #240): what later runs judge the limits, the starting effort and the fix-round rule by. They live only in the state, so a coordinator take-over keeps them, and no take-over step clears them. Write them only with these commands. `run.py numbers --state run-state.json` prints them for every ticket as a run sheet `table` block, and writes nothing.
    - `size_peak`: the largest `size` ever recorded on the ticket, over every builder. `run.py size ... --id` keeps it, and `--handover` and `--size-note` leave it.
    - `token_sessions` and `tokens`: each builder session's total tokens (`total=`), by name, and their sum. `run.py size ... --id` writes the measured session under its transcript's name, so a second measure, by this coordinator or the next, replaces it and never counts it twice. For a builder with no transcript to read, such as a subagent, record its total from the Agent result: `run.py ticket ... --tokens <n> --session <builder name>`. The same name again replaces.
    - `fix_rounds`: `run.py ticket ... --fix-round` adds one each time findings go back to a builder. Add `--fresh-builder` when a fresh builder took the round, and `fix_rounds_fresh` counts it too (audit R8).
    - `superseded`: old reports in `reports/old/`. `run.py ticket ... --supersede` moves `reports/<id>.md` to `reports/old/<id>-<n>.md` with the next number, and sets the count from the files there, so a move made by hand still counts. No report, or `--supersede` with a move to `done`, is refused and nothing moves.
    - All of them must be whole numbers, 0 or more, and `token_sessions` an object of names to whole numbers, or the build fails and names the field. The card does not show them.
  - The card shows `Size: 212,000 tokens`, then `, over the soft limit (200,000)` past the soft limit. Past the hard limit it shows `TOO BIG Size: ..., over the hard limit (300,000)` in red. With no size it shows `Size: <size_note>`. It shows `Handovers: n`, and from 2 on adds `Too big: split it next time`. No size, no note and no handover: nothing shows. `size` and `handovers` must be whole numbers, 0 or more, and `size_note` text, or the build fails.
- `blocked_by`: ticket ids, or one id; shown as "waits on ...".
- `wip_limit`: limit for the Building column. The page flags it red when more tickets are building than the limit. Stuck tickets do not count as building.
  - It may instead be one limit per model: `{"haiku": 2, "sonnet": 2, "opus": 2, "fable": 1}`. Keys are only those four models, and each value is a whole number (0 or more). Anything else fails the build. A missing `fable` means 1 (Dom 11/11: one Fable session at a time). Another missing model has no limit.
  - With one limit per model, the Building column shows one row per model, `<model> <n> / limit <limit>`, lowest model first. A model over its limit shows red, and so does the column count. The line under the board names each model over its limit. A building ticket with no `model` counts in a `no model` row. A whole-number `wip_limit` draws one line under the board, `Work in progress: <n> of <limit> building`, red past the limit.
  - `run.py ticket --state-value building` refuses, with nothing changed, a ticket whose model already has as many tickets building as its limit. It also refuses a ticket with no model, or a model not in the list above; give `--model` and `--effort` in the same call. A ticket that is already building does not count against itself. A whole-number limit refuses nothing.
- `progress`: whole project, not just this run. `base_done` is the done count from before this run; `run.py progress` sets it once and then keeps `done = base_done + this run's done tickets`. `scope_history` is oldest first, one point per check-in; the burnup draws done as a line and scope as a step line. Without it the page draws one point from `done` and `total`. The waffle grid shows up to 100 squares (1 square = n tickets above that).
- `stills[].image`: a relative path only, published beside the page with the Artifact `files` map. No URLs: Artifact pages block outside media, so any URL, absolute path or `..` fails the build and names the field. A still with no `image` shows "no image".
- `stills[].ticket`: the id of a ticket in `tickets`. Panel E (Screens) draws one card per ticket that has stills (its id and title, then its stills, numbered from 1). An id that is not in `tickets` fails the build and names the field. A still with no `ticket` goes in a last card, "Other screens". No stills at all: one line, no empty frame. Every picture on the page (stills, `annotated_screenshot`, `before_after`) opens full size on click, tap or Enter; click, Enter or Esc closes it. Masks stay on in the full view. The caption is the alt text. The page has no video slot; a video is an explainer (below).
- `log`: oldest first, as the coordinator appends. The page shows it newest first.
- `limits` and `parked`: what "done" leaves out, and what Dom asked for that waits, with the reason.

## Explainers: `explainers` (HQ #18)

Optional list. Each is a card that links to an explainer: its own artifact, kept after the run, never holding status. The Tower links it and does not hold it. See "The Tower and explainers" in `SKILL.md`.

```json
"explainers": [{"ticket": "t-23", "image": "media/x-1.png", "title": "How the preview works", "line": "A 40 second video.", "url": "https://claude.ai/artifact/..."}]
```

- `ticket`: the id of a ticket in `tickets`, or leave it out for a run-wide explainer. An unknown id fails the build and names `explainers[n].ticket` (n counts from 0).
- `url`: required. Must be a claude.ai artifact link (`https://claude.ai/artifact/...` or `https://claude.ai/code/artifact/...`). Anything else fails the build and names `explainers[n].url`.
- `image`: a relative media path, the same rules as `stills[].image` (a bad one names `explainers[n].image`). No image shows "no image". The picture opens full size like any other.
- `title` and `line`: the card's title and one short line.
- Where it shows: in Panel E (Screens). A ticket's explainers sit at the top of that ticket's card, above its stills. A ticket with explainers and no stills still gets its card. Run-wide explainers sit in their own card at the top of the panel. The link opens in a new tab.

## The run sheet (input to `sheet.py`, HQ #37)

Not part of the run state. One JSON file per sheet, written by hand from the run records. Steps: "The run sheet" in `SKILL.md`. Sample: `tests/sheets/fake-run.json` and `examples/sample-sheet.html`.

```json
{
  "title": "...", "run_date": "2026-11-03", "as_of": "2026-11-03 18:40", "written_by": "Claude",
  "tower": "https://claude.ai/artifact/...",
  "sources": ["run-state.json", "reports/t-23.md", "handoff.md"],
  "proven": ["A test or a run showed this."],
  "traced": ["Someone read the code for this. Nothing ran."],
  "check": {"by": "Reviewer", "at": "18:55", "fixed": 1, "hash": "<from sheet.py hash>"},
  "panels": [{"title": "...", "meta": "optional", "span": "s12", "blocks": [{"kind": "lead", "text": "...", "caption": "optional"}]}]
}
```

- Required: `title`, `as_of`, `written_by`, `sources`, `proven`, `traced`, `panels`. `proven` or `traced` may be empty, but not both. The page never reads the clock, so `as_of` holds the time.
- `sources`: the run records, each by its path from the run folder. A source with `.jsonl` anywhere in it is refused, because that is a session log.
- `check`: leave it out until someone other than the writer has checked the facts. Then `by`, `at`, `fixed` (a whole number) and `hash` are all required. `hash` is what `python $C/sheet.py hash --sheet <file>` prints: a hash of the sheet without `check`. If anything else in the sheet changes, the hash no longer matches and the build is refused. A `by` equal to `written_by` is refused. With no `check`, the page says it is a draft, and the render check fails it.
- `tower`: optional. It must be a claude.ai artifact link.
- `panels`: 1 to 25, lettered from A in order. The proof panel ("What was proven") comes after them and is always there. `span` is `s12` (default), `s7` or `s5`. Put `s7` and `s5` side by side in pairs.
- `blocks`: each one has a `kind`, either from this table or any kit kind with its `data` (table below), plus an optional `caption`, drawn under it. A kit diagram keeps its natural size or smaller. On a phone, it gets a swipe hint only when it is wider than its box. A `timeline` holds up to 10 milestones here, and it draws as a list on a phone. The never-use guard holds.

| kind | shape |
|---|---|
| `lead` | `{"text"}`: one large sentence. |
| `text` | `{"text"}` |
| `tally` | `{"items": [{"value", "label", "bad"?}]}`: counts. `bad` draws the number in red. |
| `steps` | `{"items": [{"text", "bad"?}]}`: a numbered list. `bad` draws the number in red. |
| `list` | `{"items": ["text"]}` |
| `needs` | `{"items": ["text"]}`: a ruling the reader must make, with the Tower's red bar. |
| `table` | `{"heads": ["text"], "rows": [["text"]]}`: each row has one cell per head. |

The scan refuses an email address, a computer user path (`C:\Users\<name>\`, `/Users/<name>/`, `/home/<name>/`) and the known key shapes (for example `sk-...`, `AKIA...`, `ghp_...`, a JWT, a private key header, `password=...`, `SECRET_KEY=...`, `Authorization: Basic ...`). It checks every text in the file and the built page, and it never prints the value.

## Test slots: `slots` (HQ #19)

Optional list, one object per test machine: `{"machine": "m1", "running": ["full suite, t-24"], "waiting": ["t-25 full suite"]}`. The Right now panel draws one line per slot. No slots: nothing shows. `running` holds at most one suite, because a machine runs one suite at a time. More than one is refused and the error names `slots[n]`. Put the rest in `waiting`. See "Test slots" in `SKILL.md`.

## Kit panels: `extra` (HQ #12)

Optional list of `{"kind": "...", "title": "...", "data": {...}}`. Each draws as its own panel after G, lettered H, I, J ... (up to 19, so up to Z). Same house style and tokens as the core. A rule break stops the build with an error that names the panel (`extra[3] (limit_bars): ...`); the old page file stays. Wide drawings scroll sideways in their own box. Sample using every piece: `tests/states/kit.json` and `examples/kit-page.html`. Code: `kit.py`.

Media paths (`image`, `before`, `after`) must be relative (`shots/a.png`, no `..`). Artifact pages block media from other sites, so a URL is refused. Masks are solid blocks drawn over the picture; they hide it on screen only. If the hidden part is secret, blank it in the image file itself before you publish. Positions (`x`, `y`, `w`, `h`) are percent of the image, 0 to 100.

| kind | data shape | rule baked in |
|---|---|---|
| `tree` | `{"root": {"label", "note"?, "done"?, "children"?: [node]}}` | At most 4 levels deep. |
| `annotated_screenshot` | `{"image", "alt", "callouts": [{"x","y","text"}], "masks"?: [{"x","y","w","h","label"}]}` | Numbered callouts with a list. Masks are solid blocks, never blur. |
| `status_table` | `{"rows": [{"item", "ok": true/false, "note"?}]}` | `ok` must be a real true/false. Shows ✓ pass / ✗ fail (a word, not colour alone). |
| `comparison_table` | `{"rows": [{"item", "old", "new"}]}` | Old and new both required; draws old → new and marks changed or same. |
| `limit_bars` | `{"bars": [{"label", "value", "max", "unit"?, "max_source"}]}` | Refused without `max_source`. The page prints "Max from: ...". Over the max turns red. |
| `timeline` | `{"milestones": [{"label", "date", "done"?}]}` | Date text required. The first not-done one is marked "next". Even spacing, not to scale. |
| `flowchart` | `{"steps": [{"label", "note"?}]}` | Fixed process only: 2 to 10 steps in a row. |
| `sequence_diagram` | `{"parties": ["Dom","Coordinator"], "messages": [{"from","to","text"}]}` | 2 to 5 parties. Every message must name two different listed parties. |
| `state_diagram` | `{"states": ["to_build","building"], "current"?, "moves": [{"from","to","label"?}]}` | 2 to 7 states. Every move must join two different listed states. |
| `dependency_map` | `{"nodes": [{"id","label"?,"state"?}], "edges": [["before","after"]]}` | More than 8 nodes: not drawn; the panel says "Too many to draw, see board". A loop is refused. |
| `swimlanes` | `{"lanes": ["Dom","Builder"], "steps": [{"lane","text"}]}` | One lane per party; each step must sit in a listed lane. |
| `before_after` | `{"before", "after", "alt", "highlights"?: [{"x","y","w","h"}], "masks"?: [...]}` | Masks are solid blocks on both images. Highlights draw on both. |
| `sparkline` | `{"items": [{"label", "values": [n,...], "unit"?}]}` | Always drawn inline right after its number (the last value). At least 2 values. |
| `waterfall` | `{"start": {"label","value"}, "steps": [{"label","delta"}], "end"?: {"label","value"}}` | If `end.value` is given it must equal start plus the deltas. Adds blue "+n", drops red "−n". |
| `slope_chart` | `{"left"?, "right"?, "items": [{"label","a","b"}]}` | Exactly two points per item, one shared scale. |
| `what_if` | `{"label", "input": {"type":"slider","min","max","step","value","unit"?} or {"type":"select","options":[{"label","value"}],"value"}, "formula": "10 / x", "output": {"label","unit","decimals"}}` | Formula may use only `x`, numbers, `+ - * /` and brackets. The build works out the answer for every slider step (2 to 400 steps, value on a step) or option, so a formula that fails at any step fails the build. The page shows the result at rest, and plain JS looks up the answer when the control moves (no eval, no network). |
| `gantt` | `{"today": "2026-11-03", "bars": [{"label","start","end","done"?}], "milestones"?: [{"label","date"}]}` | Refused unless every date is a real `YYYY-MM-DD`. Draws a red today line and milestone diamonds. `today` comes from the data (the page never reads the clock). |
| `small_multiples` | `{"unit"?, "scale"?: {"min","max"}, "panels": [{"label","values":[n,...]}]}` | One scale for every panel. A panel that carries its own `min`, `max`, `unit`, `scale` or `axis` is refused, and so is a value outside the shared scale. |
| `system_card` | `{"system": {"name","note"?}, "users": [{"name","note"?}], "outside": [{"name","note"?}]}` | C4 level 1: one box (`system` is one object), up to 5 users and 5 outside systems. |

### Never-use guard

A `kind` of one of these is refused and the build fails with the replacement named (case, spaces and `-` do not matter; `pie chart` counts as `pie`):

| refused | use instead |
|---|---|
| `pie`, `donut` | waffle (the Progress panel) |
| `sankey` | `state_diagram` |
| `treemap`, `sunburst`, `circle_packing` | `tree` |
| `radar`, `word_cloud` | `status_table` |
| `stream_graph`, `dual_axis` | `small_multiples` |
| `3d` | the flat 2D version of the same piece |
| `burndown` | burnup (the Progress panel) |

An unknown `kind` is also an error.

### Format ladder (`ladder.py`)

`python $C/ladder.py <update type>` prints the pieces to use, simplest first. In code: `ladder.pick("handoff")`.

| update type | pieces |
|---|---|
| `status` | board, waffle, burnup (core panels C and D) |
| `handoff` | `sequence_diagram`, then `swimlanes` |
| `why_waiting` | `dependency_map` |
| `screen_change` | Screens panel (core panel E: stills per ticket), then `before_after` |
| `scope_change` | `waterfall` |
| `how_it_works` | `flowchart`, `tree`, `system_card`, then an interactive page (an explainer) |
| `explore` | `what_if`, then an interactive page (an explainer) |

Steps 1 and 2 (text, diagrams) stay on the Tower. Step 3 (interactive) goes to an explainer; `ladder.py` prints it with `:explainer`. The ladder offers no video: make one only when Dom asks.
