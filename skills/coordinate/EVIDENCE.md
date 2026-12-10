# Evidence behind the coordinate rules

Nobody reads this file at the start of a run. It holds the dated measurements and incidents that `SKILL.md` used to carry beside its rules (HQ #243). Each heading names the rule it backs; the rule itself, with one clause of reason, stays in `SKILL.md`. What the start costs is measured in `START-SIZE.md`.

## Start lean (`SKILL.md` section 1, HQ #87)

On 2026-11-29 a fresh window on `claude-me`, Opus at high, measured `context=68629` with that account's connectors and `context=34565` with none. After reads of `SKILL.md`, `STATE.md`, `MODELS.md` and `BUILD-RULES-template.md`, those windows were `context=115607` and `context=81543`. The reads cost 46,978 either way (`START-SIZE.md`).

Terminal start: that start measured `context=34565`, and `context=81543` after the four start reads. On Opus 5.5 (1M window, so a handover limit of 500,000) that leaves 418,457 for the run.

App start, with only `claude-artifacts` on: that app window was not measured on 2026-11-29.

## What a closed window stops (`SKILL.md` section 2)

In a dry run on a closed Windows Terminal window, a background subagent and a builder started by your shell tool both stopped, and no report ever appeared. A stand-in builder started by `start-builder.ps1` lived on: it committed, ran a subagent and wrote its report in the run folder. Real tickets run this way since then, but no real ticket has yet lived through a closed window.

## Messages, both ways (`SKILL.md` section 2; Dom, 2026-11-17, HQ #50)

- Evidence, 2026-11-17. All stand-ins ran on Haiku at low effort, and each builder stand-in was started by this script.
  - The test: the builder showed in the list about 30 seconds after its start. A message sent while it slept was read at its next tool round. The file it asked for appeared 25 seconds after the send. Its last message woke the idle coordinator at most 8 seconds after the send.
  - Step 4, a dry run with a second coordinator in its own window: it wrote its name with `check --session`. Its message to the running builder was acted on 12 seconds after the send. A message from the first coordinator, read after the take-over, was refused, as the rule says. The builder's last message went to the new name. It woke the new coordinator 4 seconds after the send, after 3.5 minutes idle.
  - An earlier round of that dry run failed. The builder judged a message by the name it had read before the take-over, and refused the new coordinator. Then the auto-mode check refused its last message to that coordinator ("Unsanctioned Communication"). So the build rules tell a builder to read `coordinator.txt` again for each message.
- Not tested: a coordinator whose window is closed; a session in another permission mode, which holds a peer message for its user's approval (builders and coordinators here run in auto mode); a long real build. A builder on another machine was tested: messages do not reach it (`BOX-BUILDERS.md`). The auto-mode check passed each send that matched the rules, but it judges each send on its own, so a send can still be refused. The report in `reports/` covers that case.

## One builder at a time in the Claude browser pane (`SKILL.md` section 2)

On 2026-11-03 two builders used the pane at once, and one builder's recording captured the other's pane.

## Keep summaries in your main window (`SKILL.md` section 2, HQ #87)

On the 2026-11-17 client-project run, `run.py digest` showed 8,609 of 77,967 bytes. Two runs' numbers are in `START-SIZE.md`, section 6.

## Hand over at half your model's context window (`SKILL.md` section 10)

The 2026-11-11 production run's coordinator reached `context=351360` on the top model with no limit applied. Dom first set a fixed 250k limit (2026-11-11, HQ #49), then half the window (2026-12-01, HQ #71).

## Pasted report: what is not built (`REPORT-CHECK.md`)

Slack, an inbox, and a subscription are a later ticket. Benny and Cursor Slack automations stay uninstalled.

## Every tier gets both reviews (`BUILD-RULES-template.md`, Test tiers)

One house ruling let a past run skip the second review, and it covered that run only.
