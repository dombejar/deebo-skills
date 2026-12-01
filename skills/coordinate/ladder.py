"""Format ladder: the kind of update picks the simplest piece that says it. First name is the default.

    python ladder.py handoff        ->  sequence_diagram swimlanes
    python ladder.py screen_change  ->  screens before_after

Steps 1 and 2 (text, diagrams) stay on the Tower. Step 3 (interactive) goes to an explainer: its own
artifact, linked from the Tower, never held by it. That name prints with `:explainer` after it.
The ladder offers no video: make one only when Dom asks.
Names in CORE are panels the page always draws (A to G); the rest are `extra` kinds in kit.py.
"""
import sys

CORE = {"board", "waffle", "burnup", "screens"}
EXPLAINER = {"interactive"}
LADDER = {
    "status": ["board", "waffle", "burnup"],
    "handoff": ["sequence_diagram", "swimlanes"],
    "why_waiting": ["dependency_map"],
    "screen_change": ["screens", "before_after"],
    "scope_change": ["waterfall"],
    "how_it_works": ["flowchart", "tree", "system_card", "interactive"],
    "explore": ["what_if", "interactive"],
}


def pick(update_type):
    key = str(update_type or "").strip().lower().replace("-", "_").replace(" ", "_")
    if key not in LADDER:
        raise ValueError("unknown update type %r (use one of: %s)" % (update_type, ", ".join(LADDER)))
    return list(LADDER[key])


if __name__ == "__main__":
    try:
        print(" ".join(n + ":explainer" if n in EXPLAINER else n for n in pick(" ".join(sys.argv[1:]))))
    except ValueError as e:
        raise SystemExit("ladder.py: %s" % e)
