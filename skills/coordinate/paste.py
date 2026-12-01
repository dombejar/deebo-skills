"""Turn a pasted report into a repro against the feature map and a ticket.

The coordinator runs this when Dom pastes a report. It matches the paste to the
map, then asks the walkthrough driver for that entry's steps. It writes those
steps and a ticket file. It does not open a browser, read Slack, or poll an inbox.

    python -I skills/coordinate/paste.py --map FEATURE-MAP.md --paste report.txt --out out/

Exit 0 when both files are written. Exit 2 when the paste is empty, looks like
PHI, or matches no entry. A refusal writes nothing.
Made-up data only. A paste that looks like PHI is not copied into the message.
"""
import argparse
import json
import re
import sys
from pathlib import Path

_HERE = Path(__file__).resolve().parent
for _folder in (_HERE, _HERE.parent / "walkthrough"):
    _folder = str(_folder)
    if _folder not in sys.path:
        sys.path.insert(0, _folder)
import driver  # noqa: E402
import featuremap  # noqa: E402
import sheet  # noqa: E402

WORD = re.compile(r"[a-z0-9]+")
STOP = frozenset(
    "a an the and or to of in on as it see open for with is are was be this that from at by "
    "not do does did show shows shown wrong never its if but so than then into over "
    "after before when what which who how can cannot just only also there here".split()
)
# shortcut: identifier shapes and a short word list, not a note that avoids these words. Add a shape when one gets through.
PHI = (
    ("a social security number", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("a member id", re.compile(r"(?i)\b(?:mrn|member\s+id|member\s+number|patient\s+id|subscriber\s+id|medicaid\s+id)\b")),
    ("a date of birth", re.compile(r"(?i)\b(?:date of birth|dob)\b")),
    ("a diagnosis", re.compile(r"(?i)\bdiagnos(?:is|es)\b")),
    ("census data", re.compile(r"(?i)\bcensus\b")),
)


def tokens(text):
    return {word for word in WORD.findall(text.lower()) if len(word) >= 3 and word not in STOP}


def entry_tokens(entry):
    parts = [entry["id"].replace("-", " "), entry["see"], entry["data"]]
    for path in entry["touches"]:
        stem = path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
        parts.append(stem.replace("_", " "))
    return tokens(" ".join(parts))


def matches(entry, paste_tokens):
    """The entry id is in the paste, or the paste shares two words with the entry."""
    id_tokens = tokens(entry["id"].replace("-", " "))
    if id_tokens and id_tokens <= paste_tokens:
        return True
    return len(entry_tokens(entry) & paste_tokens) >= 2


def phi_labels(text):
    """Names of what matched. Never the matched text."""
    found = [name for name, rx in PHI if rx.search(text)]
    for name in sheet.hits(text):
        if name not in found:
            found.append(name)
    return found


def read_paste(path):
    if path == "-":
        return sys.stdin.read()
    try:
        return Path(path).read_text(encoding="utf-8")
    except OSError as exc:
        raise ValueError("cannot read the paste: %s" % exc)


def plan_for(map_path, text):
    path = Path(map_path)
    try:
        raw = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ValueError("cannot read the map: %s" % exc)
    _purpose, entries = featuremap.parse_map(raw)
    if not entries:
        raise ValueError("the map has no entries")
    paste_tokens = tokens(text)
    matched = [entry for entry in entries if matches(entry, paste_tokens)]
    if not matched:
        raise ValueError("the paste matches no entry on the map")
    ids = ",".join(entry["id"] for entry in matched)
    plan, _by_id, _boxes = driver.prepare(argparse.Namespace(map=str(path), entries=ids, mask=None))
    if not plan:
        raise ValueError("the map has no entries")
    return plan


def shown_map(map_path):
    """A path that can sit in a ticket. A computer user folder stays out."""
    path = Path(map_path)
    try:
        shown = path.resolve().relative_to(Path.cwd().resolve()).as_posix()
    except ValueError:
        shown = path.as_posix()
    if phi_labels(shown):
        shown = path.name
    return shown


def ticket_text(map_path, paste, plan):
    ids = [item["entry"]["id"] for item in plan]
    one = len(ids) == 1
    fence = "```"
    while fence in paste:
        fence += "`"
    lines = [
        "# Pasted report: %s" % ", ".join(ids),
        "",
        "## What to build",
        "",
        "A pasted report maps to %s." % ", ".join(ids),
        "The repro is %s feature-map %s, on its made-up data." % (
            "that" if one else "those", "entry" if one else "entries"),
        "File this ticket. The paste stays as it was written.",
        "",
        "## Report",
        "",
        fence,
        paste.rstrip("\n"),
        fence,
        "",
        "## Repro",
        "",
        "Map: %s" % map_path,
        "",
    ]
    for item in plan:
        entry, steps = item["entry"], item["steps"]
        lines.append("Entry: %s" % entry["id"])
        lines.append("See it: %s" % entry["see"])
        lines.append("Data: %s" % entry["data"])
        path = entry.get("path")
        if path:
            moves = ", ".join("%s %s" % pair for pair in zip(path["states"], path["moves"]))
            lines.append("Path: %s" % moves)
        lines.append("")
        lines.append("Steps:")
        lines.append("")
        for n, step in enumerate(steps, 1):
            if step.get("do") == "expect":
                lines.append("%d. Expect %s" % (n, step.get("text") or step.get("caption")))
            else:
                lines.append("%d. %s" % (n, step.get("caption") or step["do"]))
        lines.append("")
    lines.append("The builder and the walk run the same driver:")
    lines.append("")
    lines.append("```")
    lines.append(
        "python -I skills/walkthrough/driver.py --map %s --entries %s --out <scratch> --start <url>"
        % (map_path, ",".join(ids))
    )
    lines.append("```")
    lines.append("")
    lines.append("## Acceptance criteria")
    lines.append("")
    for eid in ids:
        lines.append("- [ ] The driver prints a pass for %s on the map's made-up data, or the report is fixed and that line is a pass." % eid)
    lines.append("")
    return "\n".join(lines)


def repro_body(map_path, plan):
    return {
        "map": map_path,
        "entries": [item["entry"]["id"] for item in plan],
        "repro": [
            {"id": item["entry"]["id"], "see": item["entry"]["see"], "steps": item["steps"]}
            for item in plan
        ],
    }


def write_out(out, map_path, paste, plan):
    out = Path(out)
    map_path = shown_map(map_path)
    body = ticket_text(map_path, paste, plan)
    repro = json.dumps(repro_body(map_path, plan), indent=2) + "\n"
    labels = phi_labels(body + "\n" + repro)
    if labels:
        raise ValueError("the ticket would hold PHI (%s)" % ", ".join(labels))
    out.mkdir(parents=True, exist_ok=True)
    repro_path = out / "repro.json"
    ticket_path = out / "ticket.md"
    repro_path.write_text(repro, encoding="utf-8")
    try:
        ticket_path.write_text(body, encoding="utf-8")
    except OSError:
        repro_path.unlink(missing_ok=True)
        raise


def refuse(msg):
    print("refused: %s. Nothing was written." % msg, file=sys.stderr)
    return 2


def command(args):
    try:
        text = read_paste(args.paste)
    except ValueError as exc:
        return refuse(str(exc))
    if not text.strip():
        return refuse("the paste is empty")
    labels = phi_labels(text)
    if labels:
        return refuse("the paste looks like PHI (%s)" % ", ".join(labels))
    try:
        plan = plan_for(args.map, text)
        write_out(args.out, args.map, text, plan)
    except (ValueError, OSError) as exc:
        return refuse(str(exc))
    ids = ", ".join(item["entry"]["id"] for item in plan)
    print("Repro: %s" % ids)
    print("Ticket: %s" % (Path(args.out) / "ticket.md"))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--map", required=True, help="the app's FEATURE-MAP.md")
    ap.add_argument("--paste", required=True, help="the report file, or - for stdin")
    ap.add_argument("--out", required=True, help="folder for repro.json and ticket.md")
    return command(ap.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())


