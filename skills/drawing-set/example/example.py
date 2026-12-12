"""A worked drawing set with made-up content: a neighbourhood tool library that lends tools to members.

Copy this file next to the job that needs a drawing set, replace the figures with the source's own,
and run it: python example.py OUT.html
A copy outside the skill folder finds drawing.py through DRAWING_SET_DIR, set to the skill folder
($SKILL_DIR): DRAWING_SET_DIR="$SKILL_DIR" python example.py OUT.html
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path


def skill_dir() -> Path:
    """The drawing-set skill folder: DRAWING_SET_DIR, else the folder above this file when it still sits in the skill."""
    env = os.environ.get("DRAWING_SET_DIR")
    here = Path(__file__).resolve().parent.parent
    d = Path(env) if env else here
    if not (d / "drawing.py").is_file():
        sys.exit("drawing.py not found in %s: set DRAWING_SET_DIR to the drawing-set skill folder ($SKILL_DIR)" % d)
    return d


sys.path.insert(0, str(skill_dir()))
from drawing import Doc, Pair, Section, Sheet, Svg, interface_table, page, seq, write  # noqa: E402


def fig_block():
    g = Svg(1000, 430, "System block diagram. Members ask for a tool through the app or at the desk. "
                       "The loan planner checks the shelf and returns a list of changes. Only the ledger writer "
                       "writes loans. Reminders and shelf labels come out the other side.")
    g.text(24, 34, "1.0 INPUTS", "m b")
    g.text(330, 34, "2.0 TO 3.0 THE LIBRARY", "m b")
    g.text(760, 34, "4.0 OUTPUTS", "m b")
    g.rect(310, 46, 370, 350, "bd")
    g.text(320, 64, "LIBRARY SERVER", "m")
    g.box(24, 80, 200, 52, "1.1", "Member app", "asks for a tool")
    g.box(24, 170, 200, 52, "1.2", "Front desk", "hands out, takes back")
    g.box(24, 300, 200, 52, "1.3", "Owner", "approves odd requests", cls="bx acc")
    g.box(340, 110, 300, 56, "2.0", "Loan planner", "returns a list of changes")
    g.box(340, 240, 300, 56, "3.0", "Ledger writer", "the only part that writes loans", cls="bx heavy")
    g.box(760, 80, 210, 52, "4.1", "Reminder texts", "two days before due")
    g.box(760, 190, 210, 52, "4.2", "Shelf labels", "out, back, in repair")
    g.box(760, 300, 210, 52, "4.3", "Ledger", "every loan, kept for a year")
    g.line([(224, 106), (340, 130)]); g.tag(282, 112, "I-01")
    g.line([(224, 196), (340, 150)]); g.tag(282, 178, "I-02")
    g.line([(490, 166), (490, 240)], "heavy"); g.tag(490, 203, "I-03")
    g.line([(340, 280), (224, 326)], "acc"); g.tag(282, 300, "I-04", "acc")
    g.line([(224, 336), (340, 290)], "acc dash")
    g.line([(640, 255), (760, 106)]); g.tag(700, 182, "I-05")
    g.line([(640, 268), (760, 216)]); g.tag(700, 240, "I-06")
    g.line([(640, 282), (760, 326)]); g.tag(700, 304, "I-07")
    return g.out()


IFT = [
    ("I-01", "1.1 Member app", "2.0 Loan planner", "A request: which tool, which day.", "Each request"),
    ("I-02", "1.2 Front desk", "2.0 Loan planner", "A tool handed out or taken back, by barcode.", "Each scan"),
    ("I-03", "2.0 Loan planner", "3.0 Ledger writer", "A list of changes: open, extend or close a loan.", "Each request"),
    ("I-04", "3.0 Ledger writer", "1.3 Owner", "A request it can't place, such as a tool out for repair.", "When it happens"),
    ("I-05", "3.0 Ledger writer", "4.1 Reminder texts", "Member, tool and due date.", "Daily at 9 AM"),
    ("I-06", "3.0 Ledger writer", "4.2 Shelf labels", "The tool's new state.", "Each change"),
    ("I-07", "3.0 Ledger writer", "4.3 Ledger", "The loan row.", "Each change"),
]


def fig_ffbd():
    g = Svg(1000, 300, "Functional flow block diagram of one loan. A request arrives and is checked. A free tool "
                       "is lent and later returned. A tool that is out is queued for its return. An odd request waits on the owner.")
    BW, BH, AY = 120, 58, 90

    def fb(x, y, num, who, l1, l2, acc=False):
        c = " acc" if acc else ""
        g.rect(x, y, BW, BH, "bx" + c)
        g.rect(x, y, BW, 18, "fill" + c)
        g.text(x + 6, y + 13, f"{num} {who}", "m onfill")
        g.text(x + BW / 2, y + 35, l1, "", "middle")
        g.text(x + BW / 2, y + 50, l2, "", "middle")

    def junc(cx, cy, t):
        g.raw(f'<circle cx="{cx}" cy="{cy}" r="16" class="bx"/>')
        g.text(cx, cy + 4, t, "m b", "middle")

    fb(16, AY - BH / 2, "1.0", "MEMBER", "Asks for", "a tool")
    g.line([(136, AY), (170, AY)])
    fb(170, AY - BH / 2, "2.0", "PLANNER", "Check the", "shelf")
    g.line([(290, AY), (324, AY)])
    junc(340, AY, "OR")
    g.line([(356, AY), (400, AY)]); g.text(362, AY - 8, "free", "s")
    fb(400, AY - BH / 2, "3.0", "WRITER", "Open the", "loan")
    g.line([(520, AY), (554, AY)])
    fb(554, AY - BH / 2, "4.0", "DESK", "Hand the", "tool out")
    g.line([(674, AY), (708, AY)])
    fb(708, AY - BH / 2, "5.0", "MEMBER", "Bring it", "back")
    g.line([(828, AY), (862, AY)])
    fb(862, AY - BH / 2, "6.0", "WRITER", "Close the", "loan")
    g.line([(340, AY + 16), (340, 140)], head=False)
    g.line([(340, 140), (220, 140), (220, 180)]); g.text(226, 162, "out", "s")
    fb(160, 180, "2.1", "PLANNER", "Queue for", "the return")
    g.line([(340, 140), (430, 140), (430, 200)], "acc"); g.text(384, 133, "odd", "s acc", "middle")
    fb(400, 200, "2.2", "OWNER", "Approve or", "refuse", acc=True)
    g.line([(490, 200), (490, AY + BH / 2)], "acc"); g.text(496, 165, "approved", "s acc")
    return g.out()


def fig_loan_states():
    g = Svg(600, 330, "Loan lifecycle. A loan starts Requested. The desk moves it to Out. The member brings it back "
                      "and it is Closed. A loan past its due date is Late until it comes back. The owner can write a tool off.", minw=560)
    w, h = 96, 38
    g.raw('<circle cx="78" cy="28" r="5" class="fill"/>')
    g.line([(78, 33), (78, 70)])
    g.tag(112, 50, "APP")
    g.state(30, 70, w, h, "Requested")
    g.line([(126, 89), (230, 89)]); g.tag(178, 74, "DESK")
    g.state(230, 70, w, h, "Out")
    g.line([(326, 89), (450, 89)]); g.tag(388, 74, "DESK")
    g.state(450, 70, w, h, "Closed", final=True)
    g.line([(278, 108), (278, 190)], "acc"); g.tag(278, 150, "CLOCK", "acc")
    g.state(230, 190, w, h, "Late", "bx acc")
    g.line([(326, 209), (498, 209), (498, 108)]); g.tag(412, 209, "DESK")
    g.line([(230, 209), (126, 209), (126, 268)], "acc"); g.tag(170, 209, "OWNER", "acc")
    g.state(78, 268, w, h, "Written off", "bx acc", final=True)
    for i, (t, what, cls) in enumerate((("APP", "the member app", ""), ("DESK", "a scan at the desk", ""), ("CLOCK", "the due date passed", "acc"))):
        g.tag(300, 262 + i * 24, t, cls)
        g.text(330, 266 + i * 24, what, "s")
    return g.out()


def fig_tool_states():
    g = Svg(600, 330, "Tool states. A tool is On the shelf or Out. The desk can send a broken tool to In repair, "
                      "and the owner retires one that can't be fixed.", minw=560)
    w, h = 110, 38
    g.raw('<circle cx="85" cy="28" r="5" class="fill"/>')
    g.line([(85, 33), (85, 70)])
    g.state(30, 70, w, h, "On the shelf")
    g.line([(140, 80), (400, 80)]); g.tag(270, 80, "DESK")
    g.line([(400, 98), (140, 98)]); g.tag(270, 98, "DESK")
    g.state(400, 70, w, h, "Out")
    g.line([(65, 108), (65, 200)]); g.tag(65, 150, "DESK")
    g.state(30, 200, w, h, "In repair")
    g.line([(115, 200), (115, 108)]); g.tag(115, 150, "DESK")
    g.line([(140, 219), (400, 219)], "acc"); g.tag(270, 219, "OWNER", "acc")
    g.state(400, 200, w, h, "Retired", "bx acc", final=True)
    g.text(30, 290, "Broken tools come back through the desk like any return.", "s")
    return g.out()


def fig_reminder():
    lanes = [(90, ["Ledger", "writer"], 0), (290, ["Text", "service"], 0), (490, ["Member"], 0), (690, ["Owner"], 1)]
    items = [("self", 0, 80, "1", "9 AM: loans due", "in two days", 1),
             ("msg", 0, 1, 140, "2", "reminder"),
             ("msg", 1, 2, 178, "3", "text: due Friday"),
             ("frame", 30, 204, 760, 316, "[text bounced]"),
             ("msg", 1, 0, 250, "4a", "bounced"),
             ("msg", 0, 3, 290, "5a", "call the member", "acc")]
    return seq(800, 336, lanes, items, "Sequence for a reminder. The ledger writer finds loans due in two days and "
                                       "sends each member a text. If a text bounces, the owner is asked to call.", lw=130)


def build() -> str:
    doc = Doc(prefix="EX-TL", title="Tool library, review set", rev="A", date="2026-01-15")
    return page(
        heading="A tool library that lends itself",
        lede="A made-up example. Members borrow tools from a neighbourhood library. One planner decides, one writer keeps the ledger, "
             "and the owner only hears about the odd cases.",
        doc=doc,
        questions=[("Late fees: charge them, or only remind?", "The source never says. This set draws reminders only."),
                   ("Written off: who decides?", "Drawn as the owner. The source names no one.")],
        sections=[
            Section("1.0 SYSTEM", "How it fits together", "Orange is only used for things waiting on the owner.", [
                Sheet("System block diagram", fig_block(), "Everything flows one way. Inputs feed the planner. The planner returns a list of "
                      "changes, and only the ledger writer applies them. The dashed box is the library's one server."),
                interface_table(IFT),
            ]),
            Section("2.0 FLOW", "How a loan moves", "One loan from request to return, then one worked example.", [
                Sheet("One loan, functional flow", fig_ffbd(), "A functional flow block diagram (FFBD) shows the steps in order and who does "
                      "each one. OR means one path is taken. Orange is the only place a loan waits on the owner."),
                Sheet("Sequence: a reminder", fig_reminder(), "Read top to bottom. Each column is one part, and each arrow is one hand-off."),
            ]),
            Section("3.0 STATES", "What state a thing can be in", "A state machine shows each state, and what moves a thing to the next one.", [
                Pair(Sheet("Loan lifecycle", fig_loan_states(), "Tags name who fires each move. The clock is the only thing that fires on its own.", wide=False),
                     Sheet("Tool states", fig_tool_states(), "Only the owner can retire a tool. Repairs go through the desk.", wide=False)),
            ]),
        ],
        foot="Made-up content, to show the skill's library. Drawing numbers and dates are invented.",
    )


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build the example drawing set.")
    ap.add_argument("out", help="where to write the page, such as out/index.html")
    a = ap.parse_args(argv)
    print(write(a.out, build()))


if __name__ == "__main__":
    main()
