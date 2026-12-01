# Chart format

Updated 2026-11-29 · Source: HQ #102, the format Dom approved in #101 (2026-11-27); HQ #111 (the weekly staleness section)

## In one paragraph

A chart is the allowed states and moves of one machine, in a reader's words. It is a small JSON file, a subset of an XState machine, and it lives in the project's own repo next to the code it covers. The Mermaid picture beside it is generated from that file. A person edits the JSON, then renders the picture again.

The file names the files it covers and the commit at which those files were last confirmed to match the chart. It may name guards in words, rules in words, a gate, and a ruling. It holds no actors, no invoked services, and no other runtime behaviour.

A chart holds states, moves and rules in words. It holds no client data and no PHI.

## The file

Name it `name.chart.json`. The picture is `name.chart.md` in the same folder. The example is [widget.chart.json](tests/fixtures/widget.chart.json) and its picture [widget.chart.md](tests/fixtures/widget.chart.md). The example is a made-up lamp, not a house chart.

| Field | Required | What it is |
| --- | --- | --- |
| `id` | yes | Short name of the chart |
| `initial` | yes | The state it starts in |
| `states` | yes | One entry per state |
| `coverage` | yes | Paths of the files this chart covers, relative to the project repo. Empty only on a draft stub |
| `confirmed` | yes, except a stub | The last-confirmed commit: 7 to 40 hex characters |
| `rules` | no | Rules in words. Each has an `id` and a `description` |
| `stub` | no | Words saying this is a draft. A stub with no moves is one final state, and its coverage list may be empty. A stub with moves is a draft of a machine: it names the files it covers and leaves out the last-confirmed commit |
| `description` | no | Words for the whole chart |

A state:

| Field | Required | What it is |
| --- | --- | --- |
| `description` | yes | Words label. Not the state's own name |
| `on` | when it has moves | Moves, keyed by the move's name |
| `type` | only for an ending state | `final` |
| `gate` | no | JSON `true` when a person has to rule before this state. A number is refused |
| `ruling` | no | Words naming the ruling, when there is one |

A move is an object, not a string:

| Field | Required | What it is |
| --- | --- | --- |
| `target` | yes | The state it goes to |
| `description` | yes | Words label. Not the move's own name |
| `guard` | no | The condition, in words. XState can read this string as a guard name |
| `gate` | no | JSON `true` when a person has to rule before this move. A number is refused |
| `ruling` | no | Words naming the ruling |

A name (the chart id, a state, a move, a rule id) is a letter, then letters, digits or underscores. A covered path uses forward slashes and is relative to the repo, such as `skills/coordinate/run.py`.

Any other field is refused. The lint names the field. A state with no way out, and that is not `final`, is a dead end and is refused. A state that no path from `initial` reaches is refused. A chart with no moves is refused, unless it is a stub: one final state, `stub` set to words, and the coverage list may be empty. That stub agrees meaning before the chart is tied to code. A draft of a machine also sets `stub` to words and leaves out `confirmed`. It has moves, a words label on every state and every move, and a coverage list of the files that were read. It is not a last-confirmed commit. A stub that also carries `confirmed` stays the single final state with no moves.

`coverage`, `confirmed`, `rules`, `stub`, `gate` and `ruling` are the bookkeeping. The rest is the XState machine (`id`, `initial`, `states`, each state's `description`, `on` and `type`, each move's `target`, `description` and `guard`). A JavaScript test may pass those machine fields to XState. Stately Studio is not used.

The picture shows each words label, a guard on the move it qualifies, and a gate when the chart marks one. Change the JSON and render again so the picture stays the chart.

## The command

`charts/check.py`:

```
python -I charts/check.py lint [charts...]
python -I charts/check.py lint --root DIR
python -I charts/check.py render CHART
python -I charts/check.py report CHART [--repo DIR]
python -I charts/check.py touched --diff FILE [--root DIR]
python -I charts/check.py handoff CHART [--area FILE ...] [--repo DIR]
python -I charts/check.py registry [--root DIR]
```

`lint` checks the shape. With no chart named, it lints every `*.chart.json` under `--root` (the `charts/` folder, when you run it with no `--root`) and skips a `tests` folder. No charts is a clean result: `no charts`.

`registry` reads `charts/registry.json` in the tree (`--root`, the HQ folder when you run it from HQ). Each row is a project, a path, a tier (0, 1 or 2), an owner, and whether a model exists. It parses every registered chart whose file is in this tree. That file is the path from the tree root, or the same path inside the project folder when that folder is in the tree. A chart whose file is not in this tree is named `not in this tree`. It is not parsed, it is not called fresh, and it does not fail the check. A chart in the tree is still refused for a missing words label, an unreachable state, staleness, or a gate with no ruling. A state or event name that is not in the project's `GLOSSARY.md` is a new term. The check does not invent a synonym. A project with no `GLOSSARY.md` skips the term check. A draft stays out of the registry.

A workspace is a top-level folder with `WORKSPACE.yaml`. It records a written none with a line `charts: none, because ...` (a line that starts with `none`). The check accepts that and does not open a chart file. A workspace with no registered chart and no written none is refused. A registry with no tier 1 or tier 2 chart is clean.

The command writes nothing. The picture path is printed for a chart in this tree. The picture itself is not drawn.

The weekly friction report (`skills/coordinate/friction.py`) reads this registry. It lists each registered chart whose covered files moved since the last-confirmed commit. The line says `updated` when the chart file changed after the latest such move, `bug` when a commit that moved a covered file has a line `Chart: bug` and no later chart edit answered that move, and `still open` otherwise. An earlier chart edit does not answer a later move. A chart that is current is left off. A rename stays covered, including a middle name. A chart whose file is not in this tree is named under `not in this tree`. It is not opened, and it is not listed as not checked. The report prints the project, the chart id and the week. It prints no file contents, and it does not edit a chart.

`render` lints, then writes the picture beside the chart. A bad chart writes nothing.

`report` lints, then prints the coverage and whether the chart is fresh or stale against the last-confirmed commit. Stale means a covered file changed, or was renamed, since that commit. A rename stays covered until the coverage list names the new path. The command reports that and does not edit the chart. A stale chart, or a confirmed commit that is not in the repo, exits non-zero.

`touched` reads a unified diff and lists the charts whose coverage it touches. A renamed covered file counts, under its old path and its new one. A rename that already landed still counts: a later diff that edits the new path touches the chart, until the coverage list names that path. It writes nothing. An empty diff, or a diff that touches no covered file, prints `no charts touched`. A stub may name files and omit the last-confirmed commit; `report` says `stub` and does not look up a commit. A draft with moves is the same for `report`.

`handoff` lints, then prints the chart in a reader's words, the generated Mermaid, and `Rule on the meaning.` State ids stay in the picture and out of the words. It writes nothing: not the picture, not a registry, not a test, and not CI. With no `confirmed`, it prints `draft` and `Leave this draft out of the registry, the tests, and CI.` A state or a move with `gate` true adds `This is a ruling for Dom.` `--area` names the files that were read. Each one has to be a file in the repo, and the set has to match the coverage list. A missing file, a folder, or a different list is refused and nothing is written. The default repo is the chart's repo.

A missing file, an empty file, a file that is not JSON, an unknown field, an unreachable state, or a dead end that is not final is refused. The exit code is non-zero and nothing is written. A bad argument does the same.

`python -I check.py` runs this `lint`, then `registry`, with the other HQ lints, and on a full run it also runs the ticket model and the succession model. The start-of-session hook runs that lint only. Staleness of a chart you name yourself is `report`. Staleness of a registered chart is `registry`.

## The ticket model

House chart `ticket` has a checked model beside it: `ticket.tla`, `ticket.cfg`, and a made-up stand-in trace `ticket.trace.json`. `python -I charts/verify.py` runs TLC and returns one exit code. The pull request check runs that command. Java and TLC are what the check uses. The verify skill says when to run it, and when the chart's last-confirmed commit may move.

## The succession model

`succession.tla` checks the moment two coordinators are alive, and merge order into the integration branch, including a builder on another machine. The same command runs it. A pass checks the design #97 must meet. It is not a proof of #97's code. HQ #113.


