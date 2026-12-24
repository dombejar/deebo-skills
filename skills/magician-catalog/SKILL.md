---
name: magician-catalog
description: >-
  Use when briefing a builder, picking the skill for a ticket type, or
  checking that a report and merge receipt are complete.
---
# Magician catalog

Name the skill in the builder brief. Do not invent a standing gate. Always set **model** and **effort** on every session (coordinator, builder, reviewer, and every helper). A helper started with the Agent tool and no model is a miss.

This plugin (`deebo-skills`) holds Dom-authored skills. pstack and Matt Pocock skills should be installed from their own plugins, not copied into this repo.

- Dom-authored skills in this plugin live under `skills/<name>/SKILL.md`: `coordinate`, `walkthrough`, `draft-chart`, `drawing-set`, `verify-model`, `content-intake`, `claude-accounts`, `box`, `ui-ux-rules`, `local-gpu-audio-transcription`, `magician-catalog`, and `magician-mistakes-playbook`.
- Matt Pocock skills (including `to-spec`, `to-tickets`, `tdd`, `diagnosing-bugs`, `code-review`, `improve-codebase-architecture`, `research`, `handoff`) come from the `mattpocock-skills` plugin. Only a person can start `to-spec`, `to-tickets`, `improve-codebase-architecture` and `handoff`; an agent cannot call them with the Skill tool. When a brief names one, give the full path of its `SKILL.md` to read. Extra questions that an HQ fork added stay in the target tree's docs, not in this plugin.
- pstack skills come from the official pstack plugin. Keep this plugin's `/coordinate` skill and the model ladder. Still excluded: `/interrogate`, `/arena`, and panels.
- Chart commands are vendored here: `$SKILL_DIR/check.py` in `draft-chart`, `$SKILL_DIR/verify.py` in `verify-model`. Chart files themselves stay in `$CHARTS_HOME` or `$HQ_ROOT/charts`. `$HQ_ROOT` must be an HQ checkout. Walkthrough runs `$SKILL_DIR/driver.py` in `walkthrough`.

Issue labels for triage, when the target tree uses them: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`. No PHI in any issue, PR, or report.

## Ticket type to skill

| Ticket type | Skill to name in the brief | Where it lives | Report must show |
|---|---|---|---|
| Spec | `to-spec` | mattpocock-skills (extra questions, if any, live in the target tree's docs) | Tracker issue URL; Unusual Input answers for empty input, pictures, and something we don't know; `ready-for-agent` |
| Tickets / breakdown | `to-tickets` | mattpocock-skills (same extra-questions note) | Ticket URLs; blocking edges; answer to "Does this touch a shared core layer or a locked list?"; `ready-for-agent`. Do not close the parent. |
| Bug / diagnose | `diagnosing-bugs` | mattpocock-skills | Repro on made-up data; cause; PR URL and head SHA if a fix ships; tests run; check status; reviewer receipt if merged |
| Feature build | `tdd` (the default when the run's implement skill is `none`); also run the feature-map driver when the ticket touches a mapped entry | mattpocock-skills `tdd`; this plugin's `walkthrough/driver.py` for map and chart-path entries | PR URL; head SHA; tests run (each new test 3/3); check status; `Entries ran` / `Charts` lines when they apply; reviewer receipt; `decisions.md` row if a ruling landed |
| Refactor / architecture | `improve-codebase-architecture` | mattpocock-skills | PR URL; head SHA; tests run; check status; reviewer receipt; any `decisions.md` ruling |
| Review | Every ticket gets the two reviewers in the build rules: a fresh Claude reviewer (Standards+Spec), then Codex, which runs second on every ticket. Merge reviewer: other pool, under the merge rule below. For an X/Cursor build, name Matt `code-review` in a fresh Claude session. For a Claude build, use Grok or Cursor `agent --mode ask`. | Build rules (`skills/coordinate/BUILD-RULES-template.md`); Matt `code-review`; Cursor `agent --mode ask`; Grok. | Receipt on the PR: reviewer, head SHA, findings, unresolved count, and a verdict. No receipt, no merge. |
| Statechart | `draft-chart`; hand off with `python -I $SKILL_DIR/check.py handoff`. pstack statechart skill | this plugin, `skills/draft-chart/` | Chart path; hand-off output; the operator's ruling (a gate is a ruling); `decisions.md` row when the ruling is standing. Draft stays out of the registry, tests, and CI. |
| Verification | `verify-model` (runs `python -I $SKILL_DIR/verify.py --home "$CHARTS_HOME"`); walkthrough / feature-map checks still use `driver.py`. pstack verification skills; keep `verify.py` and `driver.py` as what they run | this plugin, `skills/verify-model/` and `skills/walkthrough/driver.py` | Command output in plain words; which model ran; last-confirmed commit if moved; a succession-model pass is not a proof of implementation code |
| Research | `research` | mattpocock-skills | Path of the findings file; each claim sourced; no PHI |
| Handoff | Matt `handoff`. A `/coordinate` run also keeps `handoff.md` in the run folder from the start | mattpocock-skills `handoff`; this plugin's `/coordinate` | Handoff path; in-flight ticket, branch, worktree, PID, model, and effort; no ask that the operator keep a window open |
| Coordinator multi-ticket run | `/coordinate` | this plugin, `skills/coordinate/` (`run.py`, `BUILD-RULES-template.md`, `MODELS.md`, `START-SIZE.md`, `STATE.md`) | Tower is current (commands, not hand-typed); stand-in eval when the skill or hooks changed; each ticket's report plus, at merge, the merge receipt below. Green checks alone merge nothing. |

pstack can replace or wrap ketchup / escalation, `/correct` and `/reflect` (keep `friction.py` as the data source), verification and statechart skills (keep `driver.py`, `check.py`, and `verify.py` as what they run), `/unslop` and `/technical-writing`, principles as skills, and builder briefs that open with `/poteto-mode`. Name the pstack skill in the brief when you use it.

Live identity and rulings stay in the target tree: `decisions.md`, account and machine profiles, house charts, and run state. Locate them with `$HQ_ROOT` (an HQ checkout) or `$CHARTS_HOME` for chart files. If neither is set, scripts walk up from the current working directory; a failed HQ lookup is a clear error that names `HQ_ROOT`. They never walk up from their own file path. After that HQ lookup, `charts/check.py` and `machines/check.py` may also fall back to the copies vendored in this plugin, so a skill can still load the checker when the checkout has the data files but not those scripts. `page.house_chart()` falls back to a `ticket.chart.json` beside `page.py`, as a last resort for a builder on another machine. `chartline.py`, `friction.py`, and walkthrough `driver.py` fall back to the vendored `draft-chart/check.py`. `friction.py` does not error when no HQ checkout is found: the weekly report still prints, and the charts section ends with `registry not read`.

## Merge rule

Squash with a head-SHA guard, only when the PR is still on that head, and every item below holds:

1. Check green, or no Actions, and that is noted.
2. `mergeable_state` clean.
3. One fresh-context reviewer that did not write the code, from the **other** usage pool:
   - Claude build → Grok, or Cursor `agent --mode ask`
   - X/Cursor build → fresh Claude `code-review`
4. Verdict posted on the PR as a receipt. The receipt names the reviewer, the head SHA, the findings, and the unresolved count.
5. Every finding is fixed with a test and a reply that names the fix SHA.

A usage limit, a timeout, empty output, or a missing findings line is **no verdict**. Do not merge on it. Do not treat a later summary that rewrites a failed run as a clean review of that head.

The operator's word stays the merge gate on a shared branch. Green checks alone merge nothing (`decisions.md`).

## What every merge report names

- PR URL
- Head SHA (the one just reviewed)
- Tests run, and their result
- Check status (green, or no Actions, noted)
- Reviewer receipt: reviewer, SHA, findings, unresolved count
- `decisions.md` ruling, when the change records one
