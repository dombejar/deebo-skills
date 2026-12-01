---
name: draft-chart
description: "Draft a chart from a named area of code and show Dom the picture in a reader's words, so he can rule on the meaning before the chart is tied to tests."
---

# Draft a chart

Dom names an area of code. Read those files. An area with no files is not a chart. Ask which files he means.

Write one `name.chart.json` beside them, in the format `$SKILL_DIR/FORMAT.md` describes (this skill folder). Chart files themselves live in the target tree (`$CHARTS_HOME`, or `$TARGET_ROOT/charts`, or `$HQ_ROOT/charts`). Every state and every move gets a words label. The coverage list is the files you read. Set `stub` to words and leave out `confirmed`. Where a person has to rule before a state or a move, set `gate` to true and name the `ruling`.

Show the hand-off. Repeat `--area` for each file you read:

```
python -I $SKILL_DIR/check.py handoff CHART --area FILE
```

`render` writes the picture beside the chart when the file is wanted. The hand-off is what you show. It prints the generated Mermaid in a reader's words. Ask Dom to rule on the meaning, then stop.

The draft stays out of the registry, the tests, and CI. A draft that marks a gate is a ruling for Dom. The hand-off says so.


