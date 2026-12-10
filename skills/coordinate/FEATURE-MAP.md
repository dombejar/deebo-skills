# Feature map

Updated 2026-12-10 · Source: HQ #95 (spec #84); HQ #112 (a path in a registered chart); HQ #98 (the driver); HQ #100 (a pasted report); HQ #233 (commands open from the plugin)

## In one paragraph

A feature map says what an app is for, and how to see each thing work, on made-up data. It is a plain-words file named `FEATURE-MAP.md` in the app's repo. A builder's report names the entries that ran. When the app changes, one source pass and one live pass update the map, and that update is at most one proved correction. A stale map does not pass. The builder and the walk both run the `walkthrough` skill's `driver.py` (HQ #98).

The file holds no client data and no PHI. The names in it are made up.

In the commands below, `$C` is the coordinate skill's folder in the installed deebo-skills plugin: the folder that holds this file. The walkthrough skill sits beside it, at `$C/../walkthrough`.

## The file

The stand-in for tests is [tests/fixtures/stand-in-app/FEATURE-MAP.md](tests/fixtures/stand-in-app/FEATURE-MAP.md). It is a made-up board, not a house app.

```
# Feature map

What it is for: A made-up board. A person signs in and reads a short note.

## sign-in

See it: Open the board as Test Person 01 and see Welcome, Test Person 01.
Touches: app/sign_in.py
Data: Test Person 01

## page-numbers

See it: Open the three-page note and see Page 1 of 3.
Touches: app/note.py
Data: three pages of the word sample
```

`What it is for` is one line, in plain words. Each entry is a `##` id (a letter, then letters, digits or hyphens), then three lines, in this order:

| Line | What it is |
| --- | --- |
| `See it` | How a person sees this thing work |
| `Touches` | The app files this entry covers. A plain path such as `app/sign_in.py`. No `./` and no `..`. Several paths are separated by spaces |
| `Data` | The made-up data the entry uses. Not a real name |
| `Path` | Optional. A walk in one registered chart. The chart id, then a state, a move, and the state that move reaches. The same again for the next move. It uses the chart's own names |

A file with `What it is for` and no entries is an empty map. The check says `no map` and does not pass.

## A path in a chart

`Path` is optional. The stand-in is [tests/fixtures/stand-in-lamp/](tests/fixtures/stand-in-lamp/). It is a made-up lamp, not a house chart. The chart is registered in that folder's `charts/registry.json`.

```
## light

See it: Switch the lamp on and see it lit.
Touches: src/lamp.py
Data: a made-up lamp
Path: lamp dark switch_on lit
```

`lamp` is the chart. The walk starts at `dark`, takes `switch_on`, and ends at `lit`. A path that is not that walk, or that names a chart the registry does not list, is refused. Pass `--charts` with `--map` when any entry has a `Path` line. The check reads the registry. It does not invent a second map.

## The report line

`Entries ran:` names the entries this ticket ran, in the report shape. An entry may add `(pass)` or `(fail)`. When an entry that ran has a `Path`, the line also names each move, after a semicolon. A move is the state it starts from and the move's name.

```
Entries ran: light (pass); dark switch_on
```

- The ticket touches a mapped entry: the line is required, and it names that entry. A missing or empty line is refused.
- The entry has a path: the line names that path's moves. A missing move is refused. A move the path did not exercise is refused.
- The ticket touches nothing in the map: leave the line out, or write `none`.
- The map has no entries: the line says `no map`. The check still does not pass.

States and moves with no map entry and no test are listed. A test is a `test_*.py` file that names the chart and the state, and for a move also names the state it starts from. That list is not a pass.

The check reads an `Entries ran` line even when the run's copy of the rules was made before that line was in the shape.

`python -I $C/run.py report --file <report> --rules <BUILD-RULES.md> --map <FEATURE-MAP.md> --diff <ticket diff> [--charts <repo>]`

`--map` and `--diff` go together. Add `--charts` when the map names a path, or when the repo has a registered chart. The command writes nothing. A path change is not the one proved correction.


## The driver

The builder and the walk both run one command (HQ #98):

```
python -I $C/../walkthrough/driver.py --map FEATURE-MAP.md --entries sign-in,page-numbers --out <out dir> --start <url>
```

Walkthrough map mode calls that command. It does not keep a second runner.

Each entry has `entries/<id>.json` beside the map, in the walkthrough steps format. The driver adds an expect for the words after `and see`. A fill uses the entry's made-up data.

A mask is a solid black block (`--mask X Y W H`), and so is any element marked `data-wt-mask`. The words are checked first. The block is painted before the screenshot.

The command prints one line, `Entries ran:`, with `(pass)` or `(fail)` on each named entry. A failed entry stays on the line, and the next entry still runs. Exit 0 when all passed, 1 when one failed, 2 when the input was bad.

An entry with a `Path` names that path's moves after a semicolon. A map with no entries prints `Entries ran: no map` and does not pass.

The stand-in board is [tests/fixtures/stand-in-app/](tests/fixtures/stand-in-app/). Its page is [site/index.html](tests/fixtures/stand-in-app/site/index.html). Client apps are not in this command.

The same command runs a chart path. `--chart` is the chart file, `--bindings` maps each event to one click or one fill, and `--path` is the chart, then a state, a move, and the state it reaches. The report is pass or fail per step. A fill uses the made-up strings in the bindings file. Masks stay solid black blocks. The stand-in chart and bindings sit beside the stand-in board. HQ #114.

```
python -I $C/../walkthrough/driver.py --chart board.chart.json --bindings bindings.json --path "board closed sign_in welcome read reading" --out out --start http://127.0.0.1:9/
```

## A pasted report

The coordinator runs this when Dom pastes a report. HQ #100. The command calls the driver above. It does not open a browser.

```
python -I $C/paste.py --map FEATURE-MAP.md --paste report.txt --out <scratch>
```

It matches the paste to entries on this map. It writes `repro.json` (those entries' steps, including the expect the driver adds) and `ticket.md`. File the ticket with `gh issue create --body-file`. The builder runs the driver command in the ticket.

An empty paste is refused. A paste that matches no entry is refused. A paste that looks like PHI is refused: a member id, a social security number, a date of birth, a diagnosis, census data, an email address, a key, or a computer user path. A refusal writes nothing. The message names the kind of match, not the text.

## The maintenance pass

When a mapped file changes, the builder does one source pass and one live pass, then updates the map by at most one proved correction. A correction is a new `See it` line for one entry. The source pass names it. The live pass saw that entry pass on the map's made-up data. No second correction in the same pass.

The source pass is one file. One block per entry the diff touches, and a blank line between blocks. `Read` names the touched files. A file that was only edited has to still be in the app. A renamed file is read at its new path: `Read` may name the old path or the new one, and the old path does not have to still be there. `Correction` is `none`, or the new `See it` sentence.

```
Entry: sign-in
Read: app/sign_in.py
Correction: Open the board as Test Person 01 and see Signed in.
```

The live pass is one file, in the same shape. `Result` is `pass` or `fail`. `Data` is the entry's made-up data. `Saw` is what showed.

```
Entry: sign-in
Result: pass
Saw: Signed in, Test Person 01
Data: Test Person 01
```

The builder puts the one new `See it` sentence into `FEATURE-MAP.md`. Then:

```
python -I $C/run.py map maintain --map <new map> --was <map before> --diff <app diff> --source <source pass> --live <live pass> --app <app repo>
```

- Nothing mapped changed, and the map is the same: `map fresh`.
- Mapped files changed, every touched entry was proved, and no `See it` line changed: `map holds`.
- One `See it` line changed, and both passes prove that sentence: `map updated: <entry>`.
- The source pass names a new sentence and the map still has the old one: `stale map`. The pass fails.
- A touched entry has no pass, the live result is not `pass`, or the map changes more than that one line: the pass fails.
- An empty map: `no map`. It does not pass.

The command writes nothing. A refused pass does not edit the map.

`python -I $C/run.py map check --map <FEATURE-MAP.md>` reads the shape and writes nothing. `map ok` means the map has entries. `no map` does not pass.


