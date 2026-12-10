---
name: verify-model
description: "When a change touches house chart ticket, the files it covers, the ticket-lifecycle model, or the succession model, run the model check and read the result in plain words. A pass of the succession model is not a proof of #97's code."
---

# Verify the ticket model

Model files live in `$CHARTS_HOME` or `$HQ_ROOT/charts`, not in this skill folder. `$HQ_ROOT` must be an HQ checkout. If neither is set, the checker walks up from the current working directory; if that fails, it errors and names `HQ_ROOT`. The checker is `$SKILL_DIR/verify.py`. For the ticket-lifecycle model (`ticket.tla`, next to house chart `ticket`), run:

```
python -I $SKILL_DIR/verify.py --home "$CHARTS_HOME"
```

Read the result in plain words. A pass covers this model. It does not cover the whole coordinator.

Covered files, from the `coverage` field of chart `ticket` (paths are relative to the HQ checkout, `$HQ_ROOT`):

- `skills/coordinate/page.py`
- `skills/coordinate/STATE.md`

Those are HQ's copies of the two files, which HQ's own check still runs. The chart covers no file in this plugin.

The model files are `ticket.tla`, `ticket.cfg`, and `ticket.trace.json` under the charts home, plus `$SKILL_DIR/verify.py`. A change to a covered file or a model file is the time to run the command.

Last-confirmed commit: `a321c676f2e4dc139409159baed875a2932116b0`

That is the `confirmed` field of `charts/ticket.chart.json`. Run the command. Read the result in plain words. Move that commit when the model still describes the code.

# Verify the succession model

The succession model is `succession.tla` in the charts home. The same command runs it.

```
python -I $SKILL_DIR/verify.py --home "$CHARTS_HOME"
```

Read the result in plain words. A pass checks the design #97 must meet. It is not a proof of #97's code. #97 is not started until this model holds.

Covered file, the prose this model was read against:

- `skills/coordinate/SKILL.md` in this plugin (the coordinate skill's `SKILL.md`). HQ has no copy of it now. The last-confirmed commit below is an HQ commit, from before the file moved here.

The model files are `succession.tla` and `succession.cfg` under the charts home, plus `$SKILL_DIR/verify.py`. A change to that prose or a model file is the time to run the command.

Last-confirmed commit: `9722bf54254906562922a8917ad9ea953a86470f`

That commit is the prose, not #97's code. The model describes the handover, the one owner, and the merge. The Charts line is not this model. #97's code is not written. Do not move this commit onto a #97 commit and call the model a proof of that code. Move it only when the model still describes the prose.


