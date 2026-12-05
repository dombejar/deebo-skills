#!/usr/bin/env python3
"""The design review brief (ticket 196): what the one fresh design reviewer gets, fitted to the app.

    python ui-ux/review.py --project <app folder> [--app phone|desk] [--project-file F]
                           [--shot <png>]... [--tower] [--out <brief file>]

It reads the project file (ui-ux.json, as project.py reads it): the kind of app, the design file, the reference
pictures and the project's own question list. --app on the command line wins over the file.

- Size: the walkthrough's own sizes (skills/walkthrough/walkthrough.py SIZES), phone or desk. Each --shot must
  be a PNG at that width, or at 2 or 3 times it. A picture of each state and the frames of each motion go in.
- Questions: the project's own list when it names one (each line that ends with "?", as Q1, Q2 ...).
  Otherwise the house list, ui-ux/questions.jsonl: one question for each Eye line that fits the kind of app.
  The design file question (T3) is asked only when there is a design file, and the reference pictures
  question (A20) only when there are reference pictures.
- --tower: the ticket changes the Tower, so the four Dom check questions are added (DC1 to DC4). The Tower's
  pictures are phone size, so a phone-width --shot is taken too, even for a desk app.

It writes nothing but the brief. Standard library only.
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import project as projectfile  # noqa: E402

LINES = HERE / "lines.jsonl"
QUESTIONS = HERE / "questions.jsonl"
WALK = HERE.parent / "skills" / "walkthrough" / "walkthrough.py"
FALLBACK = {"phone": (375, 812), "desk": (1440, 900)}
SCALES = (1, 2, 3)  # a screenshot may be taken at deviceScaleFactor 1, 2 or 3
# The four questions for a ticket that changes the Tower. They name no person: the reader is the run's owner.
TOWER = (
    "In 5 seconds, can the run's owner say where the run is and whether they must act?",
    "Is every word plain, with no term the owner would not know?",
    "Does it look tidy and finished?",
    "Can every picture and its words be read on the phone?",
)
MARKER = re.compile(r"^\s*(?:>\s*)?(?:[-*+]\s+|\d+[.)]\s+)?")
BOLD = re.compile(r"^(\*\*|__)(.+)\1$")


class BriefError(Exception):
    """The brief cannot be made. The command refuses, with this text."""


def sizes() -> dict:
    """The walkthrough's phone and desktop sizes, read from its SIZES line without importing it."""
    try:
        tree = ast.parse(WALK.read_text(encoding="utf-8"))
        found = next(ast.literal_eval(n.value) for n in tree.body
                     if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "SIZES")
        return {"phone": tuple(found["phone"]), "desk": tuple(found["desktop"])}
    except (OSError, SyntaxError, StopIteration, KeyError, TypeError, ValueError):
        return dict(FALLBACK)


def _rows(path: Path) -> list:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


NEEDS = {"T3": "design_file", "A20": "pictures"}  # a question about a file the reviewer has only when the project names it


def house_questions(app: str, has=()) -> list:
    """(id, question, report only) for each Eye line that fits this kind of app. A question in NEEDS is asked only
    when the project has that file: has holds "design_file", "pictures" or both."""
    fits = {r["id"]: r["fits"] for r in _rows(LINES)}
    want = {"All", app.capitalize()}
    return [(q["line"], q["question"], bool(q.get("report_only"))) for q in _rows(QUESTIONS)
            if fits.get(q["line"]) in want and NEEDS.get(q["line"], "") in ("",) + tuple(has)]


def project_questions(path: Path) -> list:
    """(id, question, False) for each line of the project's list that ends with "?"."""
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        text = MARKER.sub("", line).strip()
        text = BOLD.sub(r"\2", text).strip()
        if text.endswith("?") and not text.startswith("#"):
            out.append(("Q%d" % (len(out) + 1), text, False))
    if not out:
        raise BriefError(f"the project's question list {path} has no question (a line that ends with ?)")
    return out


def png_width(path: Path) -> int:
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR":
        raise BriefError(f"{path} is not a PNG picture")
    return struct.unpack(">I", head[16:20])[0]


def brief(app: str | None, project_dir: Path | None, project_file: str | None, shots: list, tower: bool) -> str:
    named = projectfile.find(project_dir, project_file)
    proj = None
    if named is not None:
        try:
            proj = projectfile.read(named, [r["id"] for r in _rows(LINES)])
        except projectfile.ProjectError as e:
            raise BriefError(str(e)) from None
    kind = (app or (proj.app if proj else "")).strip().lower()
    table = sizes()
    if kind not in table:
        raise BriefError("the kind of app is %s; pass --app phone or desk, or set app in the project file"
                         % (repr(kind) if kind else "not set"))
    w, h = table[kind]
    widths = [w * k for k in SCALES] + ([table["phone"][0] * k for k in SCALES] if tower else [])
    for shot in shots:
        try:
            got = png_width(Path(shot))
        except OSError as e:
            raise BriefError(f"{shot} cannot be read: {e}") from None
        if got not in widths:
            raise BriefError(f"{shot} is {got} wide; a {kind} picture is {w} wide (or {2 * w} or {3 * w} at a higher scale). "
                             f"Take it again at {w}x{h}, as the walkthrough's --size {kind if kind == 'phone' else 'desktop'} does")
    if proj and proj.questions:
        questions, source = project_questions(proj.questions), f"the project's own list, {proj.questions}"
    else:
        has = [k for k in ("design_file", "pictures") if proj and getattr(proj, k)]
        questions, source = house_questions(kind, has), f"the house list for a {kind} app, from the Eye lines"
    size = f"{w}x{h}"
    design = proj.design_file if proj and proj.design_file else None
    first_no = next((qid for qid, _, _ in questions), "A1")
    out = ["# Design review brief", "",
           f"Size: {kind}, {size}. Every picture is taken at this size.",
           f"Design file: {design or 'none'}",
           "Reference pictures: " + (", ".join(str(p) for p in proj.pictures) if proj and proj.pictures else "none"),
           "Pictures of each state and frames of each motion: " + (", ".join(str(s) for s in shots) if shots else
                                                                   "the builder adds them"),
           f"Question list: {source} ({len(questions)} questions)",
           "Dom check: " + ("the four questions below, DC1 to DC4" if tower else "not the Tower"), "",
           "You see only these files. Answer each question yes or no, with one line for each no.",
           "Mark each no new, older or report-only. New means this ticket's change caused it. Older means it comes "
           "from a part the ticket did not change. If you cannot tell, it is new. Report-only fits only a question "
           "marked (report-only).",
           "Write your answers to the verdict file the builder names, one line each, and nothing else.",
           ("The design file line says follows, or does not follow: <what>." if design else
            "There is no design file, so the design file line says none."),
           "Each answer is yes, or no with its mark (new, older or report-only), the screen and one line. For example:", "",
           f"size: {size}",
           "design file: follows" if design else "design file: none",
           f"{first_no}: yes",
           f"{first_no}: no, new, home: <one line>", "",
           "Only you or the coordinator may change a mark. The builder copies your marks to the report as they are.",
           "", "## Questions", ""]
    out += [f"{qid}: {text}" + (" (report-only)" if only else "") for qid, text, only in questions]
    if tower:
        out += ["", "## Dom check", ""] + [f"DC{i}: {q}" for i, q in enumerate(TOWER, 1)]
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Make the design reviewer's brief, fitted to the app.")
    ap.add_argument("--app", help="phone or desk; wins over the project file")
    ap.add_argument("--project", help="the app folder; its ui-ux.json is read")
    ap.add_argument("--project-file", help="the project file to read; default: ui-ux.json at the project's root")
    ap.add_argument("--shot", action="append", default=[], help="a picture of a state or a motion frame; repeat")
    ap.add_argument("--tower", action="store_true", help="the ticket changes the Tower: add the four Dom check questions")
    ap.add_argument("--out", help="write the brief to this file")
    a = ap.parse_args(argv)
    try:
        text = brief(a.app, Path(a.project) if a.project else None, a.project_file, a.shot, a.tower)
    except BriefError as e:
        print(f"refused: {e}", file=sys.stderr)
        return 2
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(text, encoding="utf-8")
        print(f"brief written: {a.out}")
    print(text, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
