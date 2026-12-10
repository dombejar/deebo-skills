---
name: magician-mistakes-playbook
description: >-
  Use before briefing, reviewing, merging, or reporting on a coordinate run, and when a
  past coordinate or review miss might be repeating.
---
# Magician mistakes playbook

Real misses from production coordinate and review work. Each item is what happened, the rule it produced, and the check to run. Dates are America/Chicago (CT, UTC-6). Where the repo does not confirm a detail, this file says "per The Fool handoff" and does not invent one. No PHI.

## 1. A usage-limit Codex run counted as a clean review — PR #142

**What happened.** PR #142 (HQ #87) opened 12:20 AM CT, 2026-11-30, on head `c0f210e`. At 12:20 AM CT Codex posted that code-review usage limits were reached, so there was no real review of that head. The PR was otherwise green and mergeable. A later `@codex review` at 6:54 PM CT on the same head found no issues, and the PR merged as `1f6bb19` at 6:57 PM CT. The miss was treating the first, limit-failed run as a clean review.

**Rule.** A usage limit, timeout, empty output, or missing findings line is no verdict. Merge only with a receipt that names the reviewer, the head SHA, the findings, and the unresolved count.

**Check.** Read the receipt comment on the current head. If the only Codex (or other reviewer) output is a usage-limit or capacity message, the review is not done.

## 2. Reviewer brief said "do not run commands" — #72, fixed

**What happened.** Issue #72, filed 11:14 AM CT, 2026-11-18. `BUILD-RULES-template.md` told the builder to brief Codex with "Report bugs only. Do not run commands." Codex read that as "do not open files," had no other way to read the diff, and returned no verdict. On one 2026-11-18 run, about 11 of 15 Codex calls failed this way. The builder then ran a Claude stand-in, so the ticket got one Claude reviewer twice. Pasting the diff into the brief did work and found real bugs.

**Fixed.** 2026-12-01, by [HQ #147](https://github.com/dombejar/hq/pull/147) and [deebo-skills #2](https://github.com/dombejar/deebo-skills/pull/2). Codex stays the later reviewer, after the fresh Claude reviewer. The call is `timeout 900 codex --ask-for-approval never exec --sandbox read-only -C <worktree> -`. The brief lets Codex read files in the worktree and run `git diff`, `git log`, `git show`, `cat`, `rg`, and the test command on the `Tests:` line under `## This run` in the run folder's `BUILD-RULES.md`. It must not edit, commit, or push. It ends with `Findings: <list or none>; Unresolved: <n>`. No `Findings:` line is no verdict, and the Claude stand-in still runs.

**Rule.** A reviewer brief must let the reviewer read the diff. Do not brief a ban on running or executing commands. Codex is still the later reviewer.

**Check.** The Codex command in `skills/coordinate/BUILD-RULES-template.md` puts `--ask-for-approval never` before `exec` and uses `--sandbox read-only`. The brief requires the `Findings:` line. "Could not read files" or "no verdict" fails the check.

## 3. Grok short path plus timeout — #81

**What happened.** Issue #81, filed 3:02 AM CT, 2026-11-24, still open, from the first real Grok review (HQ #78, 2026-11-24). Grok Build did review an 11-file diff (5 of 6 findings real, about 20.5 minutes). The call in the build rules first failed because `--prompt-file` was a short name: with `--cwd`, `grok` looks for it inside the worktree (`Failed to read 't78-grok-brief.txt'`). Then the 15-minute limit stopped it while it was still working. A resume of the same session finished the review.

**Rule.** Give Grok the brief by its full path, and keep output files outside the repo. The time limit is a hang guard, not a pass mark. If the limit stops Grok, resume the same session once before counting no verdict. Set effort on purpose. A timeout is no verdict.

**Check.** The Grok command used a full-path brief. If the log shows a timeout, look for one resume of that session and a real findings line. A first-call timeout with no resume is no verdict.

## 4. A merge was promised before review — PR #122

**What happened.** Per The Fool handoff, a merge was promised on PR #122 before review. What the repo shows: PR #122 (also HQ #87 work) opened 3:06 AM CT, 2026-11-28. Codex finished a review with findings on `978a907` by 3:08 AM CT. The PR merged at 7:02 AM CT as `235528b` (head `868eaf8`). The PR thread has no written promise to merge before review.

**Rule.** Do not promise, schedule, or start a merge until the merge rule in `magician-catalog` is met on the current head. Never tell Dom a PR is ready to merge while review is still running or has findings left.

**Check.** Before any "ready to merge" line: receipt on this head, checks green (or no Actions, noted), `mergeable_state` clean, unresolved count zero.

## 5. Coordinator at 351k on 11/11, and a 178k start on 11/17 — #71

**What happened.** Issue #71, filed 1:41 AM CT, 2026-11-18, asked Dom to rule on the coordinator's handover limit, then a fixed number. SKILL.md and PR #142 record the evidence: the 11/11 production coordinator reached `context=351360` on the top model with no limit applied; the 11/17 client-project coordinator started at `context=178467` before any run work, which left 71,533 under that old fixed number. It later reached `context=223415` with no ticket merged. #142's later measure (2026-11-29, `claude-me`, Opus high): 34,565 with no connectors vs 68,629 with them; 81,543 vs 115,607 after the four start reads. Dom ruled on 2026-12-01 (HQ PR 149): the limit is half the running model's context window, 500,000 on Opus 5.5's 1M window. The plugin's `run.py` printed no limit until HQ #232.

**Rule.** Start lean (HQ #87). Hand over when `context=` reaches the `limit=` that `run.py size` prints: half your model's window. Do not start #97, and do not change the half-window rule, on your own. Keep summaries in the main window (`run.py digest`), not full report files. Measure before proposing a new number.

**Check.** First command of a coordinator session: `python skills/coordinate/run.py size`. Save the start size. If `context=` is already at `limit=` or more on take-over, another handover cannot help; record that and do not silently drop the rule without writing it down. If it prints `limit=none`, the model id is not in `run.py`'s table: write that in `limits` too.

## 6. 355 of 516 helpers had no model set — #84, #49, #66

**What happened.** HQ #84 records the count: before the 11/11 routing rule, about 355 of 516 helper starts on a large production run had no model; after it, 13 of 359. The rule worked for builders. The remaining unset ones were helpers started by the Agent tool, which the start script cannot gate. `BUILD-RULES-template.md` now says: start every reviewer and search helper with `model` and effort set; never leave a helper's model unset.

**Rule.** Set model and effort on every session, including every Agent-tool helper.

**Check.** The brief, the start command, and the in-flight handoff line all name model and effort. A helper start with no model is a miss. `friction.py` counts "helper starts with no model."

## 7. Closing the window killed background builders — 11/17

**What happened.** `skills/coordinate/SKILL.md` records a dry run on a closed Windows Terminal window: a background subagent and a builder started by the shell tool both stopped, and no report appeared. A stand-in started by `start-builder.ps1` lived on. The same section dates the messages-both-ways rule to Dom, 2026-11-17, HQ #50. Per The Fool handoff, the closed-window miss was on 11/17. Real tickets now start through the script, but the skill still says no real ticket has yet lived through a closed window.

**Rule.** Start builders so they outlive the window (`start-builder.ps1` on Windows, or a method tested with a closed window). Do not close the coordinator window to "hand over" while a shell-started or background subagent is in flight. Keep `handoff.md` current from the start of the run so a window that closes loses nothing. Never ask Dom to keep a window open.

**Check.** Each in-flight builder has a PID from the start script, a log path, and a line in `handoff.md`. If the start method was a background subagent, the next coordinator must restart that ticket.

## 8. A hand-typed Tower went stale — #84

**What happened.** HQ #84 (from the 11/11 production run): the Tower's lists had no command, so the coordinator edited the state file by hand. The coordinator said the machine panel "is typed by hand, so it goes stale." Dom caught it: the Tower machines were not updated to show what was running.

**Rule.** Change Tower lists only through `run.py` commands (queue, needs-you, parked, slots, live check, gates). A hand edit of `run-state.json` or a typed panel is a miss. The Tower must be true without Dom asking.

**Check.** After each wake, run `python skills/coordinate/run.py check --state run-state.json`, rebuild, and republish. The machine and in-flight rows match live PIDs.

## 9. The "two Macs" gate Dom never ruled on — #84

**What happened.** HQ #84: a "both Macs clean" gate came from the coordinator's own habit, wrapped into a yes/no that Dom answered "Yes." A day later Dom asked why two Macs were required and said he did not remember making that a standing rule. On 11/12 the coordinator's table showed the second Mac matched the first every time. Only the second Mac run had proof of no added value, and it is a gate that needs a ruling, not a silent habit.

**Rule.** A standing gate needs Dom's ruling, with who ruled and the date, in the run's gates table and in `decisions.md`. A gate whose only source is the coordinator is refused. Do not hide a new standing rule inside a yes/no.

**Check.** `run.py gates` against `BUILD-RULES.md`. Every row has a ruler and a date. Source is `Dom` or `decision log`.

## 10. Using Dom as the status line — #84

**What happened.** HQ #84: "Dom is the status line." He asked "where we at," "whats the word," and "is this live" about 25 times in production sessions, and three times in a row on 11/24 in a deck-build run ("why is it not live yet"). The answer was often already knowable from the Tower, or was a wait on someone outside.

**Rule.** Status lives on the Tower and in the ketchup-shaped note, not in a question to Dom. A live claim needs a recorded check. A wait on someone outside is named on the Tower, with who and since when.

**Check.** The note or needs-you line is decidable alone: the call, the recommendation, the evidence, the risk, and a link or still. It opens with what waits, or says nothing does. You did not ask Dom a status question you could answer from the Tower.

## 11. Asking Dom trivial questions — #84

**What happened.** HQ #84 quotes Dom on 11/24 (a team workspace): he should not be asked things that are straightforward. About 20 such prompts in production sessions. Shared rules now say what an agent decides alone, and what must go to Dom: merge or push to a shared branch, money, messages to other people, scope, and anything near the PHI wall.

**Rule.** Decide the straightforward things. Put an item in front of Dom only with one of those reasons, plus a recommendation he can answer in one word. Never pause the run on a question that does not block the next step.

**Check.** Each question to Dom names why it needs him and the recommended answer. If it has no such reason, decide it yourself and log it.

## 12. `auth status` named the wrong account — #67

**What happened.** Issue #67, filed 12:13 PM CT, 2026-11-17, closed 12:55 AM CT, 2026-11-18, merged as `cb12d3c`. On 2026-11-17, `python -I accounts/check.py live` failed for a team account on the PC because that account's `auth status` named a different team org than the one the live window was on. Dom opened new windows for the team account; `/status` in the live windows showed the expected team. The session that ran the check first told Dom the sessions were on the wrong org. That was wrong: it trusted `auth status` / the cached config file over the live window.

**Rule.** Check an account with `python -I accounts/check.py live <name>`. Do not tell Dom the account is wrong from `auth status` alone when a new window's `/status` disagrees. Record the live check; do not invent a cause.

**Check.** For a named account, run `python -I accounts/check.py live <name>`. If it fails, confirm in a fresh launcher window before reporting a wrong sign-in.

## 13. Touching the dirty `C:\Users\db122\HQ` checkout — use worktree `HQ-wt-98`

**What happened.** Per The Fool handoff, agents touched the dirty main checkout at `C:\Users\db122\HQ` instead of a worktree. The repo supports the caution: HQ's README names that path as the PC home, builders must work only in their own worktree (`BUILD-RULES-template.md`), and PR #142 noted the PC link check fails because account skill links still point at `C:\Users\db122\HQ\skills`, which that run was told not to retarget. The exact worktree name `HQ-wt-98` is per The Fool handoff; it is not named in the issues searched.

**Rule.** Never edit, commit, or reset `C:\Users\db122\HQ` when it is dirty. Work in the assigned worktree (for that miss, `HQ-wt-98`). Confirm the branch contains the integration tip before you start. Do not retarget PC skill links unless the ticket says to.

**Check.** `git status` and `git -C <worktree> rev-parse --show-toplevel` before the first write. The toplevel is the worktree, not the dirty main checkout.

## 14. `pr_url` / Closes links auto-closed tasks too soon

**What happened.** Per The Fool handoff, `pr_url` links auto-closed tracked tasks on merge before follow-ups were done. GitHub closes an issue when a merged PR body contains `Closes #N` (PR #142 itself uses `Closes #87`). Parent issues such as #84 and #101 have stayed open after their sub-issues were done, which is the safer pattern for a parent that still needs a close-out.

**Rule.** Do not put `Closes #N` or a tracker `pr_url` that auto-closes on a parent, a tracking issue, or any ticket that still has follow-up work. Close those by hand after the follow-ups, with a comment. A child ticket may close itself when its own work is truly done.

**Check.** Before merge, read the PR body for `Closes`, `Fixes`, and `Resolves`. Remove any that would close a ticket that still has work.

## 15. Off-topic drift

**What happened.** Per The Fool handoff, runs drifted off-topic. A verified nearby miss is in HQ #84: on 11/04, in a design-direction session, Dom said "Stop. I don't think you understood what I was saying and jumped the gun."

**Rule.** Stay on the ticket in the brief. New work, including another ticket, comes only in a new brief. A steering message may correct the current ticket; it does not change the job. If the request is unclear, stop and restate it; do not jump ahead.

**Check.** The report's ticket id, the branch, and the diff match the brief. Anything outside that is in `Needs Dom` or a new ticket, not shipped in this PR.
