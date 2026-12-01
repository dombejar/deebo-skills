"""A feature map: what an app is for, and how to see each thing work on made-up data.

The format is FEATURE-MAP.md. run.py map check and run.py map maintain call this.
run.py report calls report_line_problems when the ticket brings a map and a diff.
An entry may name a path in a registered chart. The report line then names those moves.
Nothing here writes a file.
"""
import re
from pathlib import Path

ENTRY_ID = re.compile(r"^[a-z][a-z0-9-]*$")
PATH = re.compile(r"^[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*$")
RAN = re.compile(r"^([a-z][a-z0-9-]*)(?: \((pass|fail)\))?$")
CHART_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
TRANSITION = re.compile(r"^([A-Za-z][A-Za-z0-9_]*) ([A-Za-z][A-Za-z0-9_]*)$")
ENTRIES_LINE = re.compile(r"^Entries ran\s*:")
DIFF_GIT = re.compile(r"^diff --git a/(\S+) b/(\S+)$")
DIFF_FILE = re.compile(r"^(?:---|\+\+\+) [ab]/(\S+)$")
FIELDS = ("See it", "Touches", "Data")


def _lines(text):
    return text.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n").split("\n")


def _words(text):
    return bool(text) and any(c.isalpha() for c in text)


def path_ok(path):
    """A plain repo-relative path. `./` and `..` would not match the diff, so they are refused."""
    return bool(PATH.match(path)) and all(part not in (".", "..") for part in path.split("/"))


def _path_value(eid, text):
    """A walk in one chart: chart id, then state, move, state, and so on. It ends on a state."""
    parts = text.split()
    if not parts:
        raise ValueError("entry %s has an empty Path" % eid)
    bad = [part for part in parts if not CHART_NAME.match(part)]
    if bad:
        raise ValueError("entry %s names %r, which is not a chart name" % (eid, bad[0]))
    if len(parts) < 4 or len(parts) % 2:
        raise ValueError("entry %s path is not a walk from a state, through a move, to a state" % eid)
    return {"chart": parts[0], "states": tuple(parts[1::2]), "moves": tuple(parts[2::2])}


def parse_map(text):
    """(purpose, entries). An empty entry list is a map with nothing to run. A bad shape raises ValueError."""
    lines = _lines(text)
    i = 0
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i >= len(lines) or lines[i].strip() != "# Feature map":
        raise ValueError("a feature map starts with '# Feature map'")
    i += 1
    while i < len(lines) and not lines[i].strip():
        i += 1
    if i >= len(lines) or not lines[i].startswith("What it is for: "):
        raise ValueError("a feature map has no 'What it is for:' line")
    purpose = lines[i][len("What it is for: "):].strip()
    if not _words(purpose):
        raise ValueError("What it is for is empty")
    i += 1
    entries, seen = [], set()
    while i < len(lines):
        while i < len(lines) and not lines[i].strip():
            i += 1
        if i >= len(lines):
            break
        if not lines[i].startswith("## "):
            raise ValueError("unexpected line %r" % lines[i].strip())
        eid = lines[i][3:].strip()
        if not ENTRY_ID.match(eid):
            raise ValueError("entry %r is not a plain id" % eid)
        if eid in seen:
            raise ValueError("entry %s is repeated" % eid)
        seen.add(eid)
        i += 1
        fields = {}
        for key in FIELDS:
            while i < len(lines) and not lines[i].strip():
                i += 1
            prefix = key + ": "
            if i >= len(lines) or not lines[i].startswith(prefix):
                raise ValueError("entry %s has no '%s:' line" % (eid, key))
            fields[key] = lines[i][len(prefix):].strip()
            i += 1
            if not _words(fields[key]):
                raise ValueError("entry %s has an empty %s" % (eid, key))
        touches = tuple(fields["Touches"].split())
        bad = [p for p in touches if not path_ok(p)]
        if not touches:
            raise ValueError("entry %s names no file in the app" % eid)
        if bad:
            raise ValueError("entry %s names %r, which is not a plain path in the app" % (eid, bad[0]))
        path = None
        j = i
        while j < len(lines) and not lines[j].strip():
            j += 1
        if j < len(lines) and lines[j].startswith("Path: "):
            path = _path_value(eid, lines[j][len("Path: "):].strip())
            i = j + 1
        entries.append({"id": eid, "see": fields["See it"], "touches": touches, "data": fields["Data"], "path": path})
    return purpose, entries


def check_text(text):
    """'map ok', or 'no map' when the file has no entries. A bad shape raises ValueError."""
    _, entries = parse_map(text)
    if not entries:
        return "no map"
    return "map ok"


def diff_status(text):
    """(paths, renames, deleted). A rename counts under the old path and the new one. renames maps the old path to the new one. deleted paths are gone from the tree."""
    paths, renames, deleted = set(), {}, set()
    last_old = None
    for line in _lines(text):
        m = DIFF_GIT.match(line)
        if m:
            old, new = m.group(1), m.group(2)
            if old != "/dev/null":
                paths.add(old)
                last_old = old
            else:
                last_old = None
            if new != "/dev/null":
                paths.add(new)
            if old != "/dev/null" and new != "/dev/null" and old != new:
                renames[old] = new
            continue
        if line.startswith("+++ /dev/null"):
            if last_old:
                deleted.add(last_old)
            continue
        m = DIFF_FILE.match(line)
        if m and m.group(1) != "dev/null":
            paths.add(m.group(1))
            if line.startswith("--- "):
                last_old = m.group(1)
    return paths, renames, deleted


def diff_paths(text):
    """Files a unified diff touches. A rename counts under the old path and the new one."""
    return diff_status(text)[0]


def _files_read(need, read, renames, deleted):
    """Post-change files the source pass must open. None when Read does not cover the change.

    A rename may be named by its old path or its new one. The file that has to exist is the new one.
    """
    read_set = set(read)
    if not read_set or not need:
        return None
    allowed, open_these = set(), []
    for path in need:
        dest = renames.get(path)
        if dest:
            allowed.update((path, dest))
            if path not in read_set and dest not in read_set:
                return None
            open_these.append(dest)
        elif path in deleted:
            allowed.add(path)
            if path not in read_set:
                return None
        else:
            allowed.add(path)
            if path not in read_set:
                return None
            open_these.append(path)
    if any(path not in allowed for path in read_set):
        return None
    return open_these


def _touched(entries, paths):
    return [e["id"] for e in entries if any(p in paths for p in e["touches"])]


def _blocks(text, keys, what):
    """Pass records. Blocks are the named lines, in order, with a blank line between blocks."""
    lines = _lines(text)
    out, i = [], 0
    while i < len(lines):
        while i < len(lines) and not lines[i].strip():
            i += 1
        if i >= len(lines):
            break
        block = {}
        for key in keys:
            prefix = key + ": "
            if i >= len(lines) or not lines[i].startswith(prefix):
                raise ValueError("the %s has no '%s:' line" % (what, key))
            block[key] = lines[i][len(prefix):].strip()
            i += 1
        if i < len(lines) and lines[i].strip():
            raise ValueError("unexpected line %r in the %s" % (lines[i].strip(), what))
        out.append(block)
    if not out:
        raise ValueError("the %s is empty" % what)
    return out


def _by_id(blocks, what):
    found = {}
    for block in blocks:
        eid = block["Entry"]
        if not ENTRY_ID.match(eid):
            raise ValueError("the %s names %r, which is not an entry" % (what, eid))
        if eid in found:
            raise ValueError("the %s repeats %s" % (what, eid))
        found[eid] = block
    return found


def _read_file(app, rel):
    if not PATH.match(rel):
        raise ValueError("Read path %r is not a file in the app" % rel)
    root = Path(app).resolve()
    found = (root / rel).resolve()
    if found != root and root not in found.parents:
        raise ValueError("Read path %r leaves the app" % rel)
    if not found.is_file():
        raise ValueError("source pass names %s, which is not a file" % rel)
    return found


def _frozen(entry):
    """The parts a maintenance pass compares. A path change is not a See it correction."""
    path = entry.get("path")
    frozen = None if not path else (path["chart"], path["states"], path["moves"])
    return (entry["see"], entry["touches"], entry["data"], frozen)


def _same(purpose, entries, was_purpose, was_entries):
    if purpose != was_purpose or [e["id"] for e in entries] != [e["id"] for e in was_entries]:
        return False
    return all(_frozen(a) == _frozen(b) for a, b in zip(entries, was_entries))


def maintain(map_text, was_text, diff_text, source_text, live_text, app):
    """Accept the map as fresh, still true, or updated by one proved correction. Writes nothing.

    A correction is proved only when the source pass names it and the live pass saw it pass
    on the entry's made-up data. Anything else, including a map left on the old line, fails.
    """
    purpose, entries = parse_map(map_text)
    was_purpose, was_entries = parse_map(was_text)
    if not entries or not was_entries:
        raise ValueError("no map")
    by_id = {e["id"]: e for e in entries}
    was_by = {e["id"]: e for e in was_entries}
    changed, renames, deleted = diff_status(diff_text)
    touched = _touched(was_entries, changed)
    for eid in _touched(entries, changed):
        if eid not in touched:
            touched.append(eid)
    if not touched:
        if _same(purpose, entries, was_purpose, was_entries):
            return "map fresh"
        raise ValueError("the map changed but no mapped file changed")

    sources = _by_id(_blocks(source_text, ("Entry", "Read", "Correction"), "source pass"), "source pass")
    lives = _by_id(_blocks(live_text, ("Entry", "Result", "Saw", "Data"), "live pass"), "live pass")
    for eid in touched:
        if eid not in sources:
            raise ValueError("stale map: %s has no source pass" % eid)
        if eid not in lives:
            raise ValueError("stale map: %s has no live pass" % eid)
    for eid in list(sources) + list(lives):
        if eid not in touched:
            raise ValueError("the %s pass names %s, which this diff does not touch" % ("source" if eid in sources else "live", eid))

    for eid in touched:
        entry = was_by.get(eid) or by_id[eid]
        read = tuple(sources[eid]["Read"].split())
        need = tuple(p for p in entry["touches"] if p in changed)
        opened = _files_read(need, read, renames, deleted)
        if opened is None:
            raise ValueError("source pass for %s did not read the files that changed" % eid)
        for rel in opened:
            _read_file(app, rel)
        corr = sources[eid]["Correction"]
        if corr != "none" and not _words(corr):
            raise ValueError("correction for %s is empty" % eid)
        live = lives[eid]
        if live["Result"] != "pass":
            raise ValueError("not proved: %s" % eid)
        if eid not in by_id:
            raise ValueError("stale map: %s is missing from the map" % eid)
        if live["Data"] != by_id[eid]["data"]:
            raise ValueError("live pass for %s did not use the map's made-up data" % eid)
        if not _words(live["Saw"]):
            raise ValueError("live pass for %s saw nothing" % eid)

    corrections = [eid for eid in touched if sources[eid]["Correction"] != "none"]
    if len(corrections) > 1:
        raise ValueError("at most one correction")
    if not _same(purpose, entries, was_purpose, was_entries) and not corrections:
        raise ValueError("the map changed and the source pass proved no correction")
    if purpose != was_purpose or [e["id"] for e in entries] != [e["id"] for e in was_entries]:
        raise ValueError("at most one correction")
    changed_ids = [eid for eid in by_id if _frozen(by_id[eid]) != _frozen(was_by[eid])]
    if not corrections:
        return "map holds"
    eid = corrections[0]
    new, old = by_id[eid], was_by[eid]
    if new["see"] == old["see"]:
        raise ValueError("stale map: %s still has the old line" % eid)
    if new["see"] != sources[eid]["Correction"]:
        raise ValueError("stale map: %s does not match the proved correction" % eid)
    if new["touches"] != old["touches"] or new["data"] != old["data"] or _frozen(new)[3] != _frozen(old)[3] or changed_ids != [eid]:
        raise ValueError("at most one correction")
    return "map updated: %s" % eid


def take_entries_line(text):
    """Pull top-level Entries ran lines out of a report whose rules shape does not list them.

    Returns (first value or None, the report without those lines, how many there were).
    An old run copy of the rules would otherwise swallow the line into the field above it.
    """
    found, kept = [], []
    for line in text.splitlines(keepends=True):
        if ENTRIES_LINE.match(line):
            found.append(line.split(":", 1)[1])
        else:
            kept.append(line)
    return (found[0] if found else None), "".join(kept), len(found)


def _transition_list(moves):
    """None when the line has no semicolon. Otherwise the (state, move) pairs after it."""
    if moves is None:
        return None
    if not moves:
        raise ValueError("Entries ran names no transition")
    found = []
    for part in moves.split(","):
        part = " ".join(part.split())
        m = TRANSITION.match(part)
        if not m:
            raise ValueError("Entries ran has %r, which is not a transition" % part)
        pair = (m.group(1), m.group(2))
        if pair in found:
            raise ValueError("Entries ran repeats %s %s" % pair)
        found.append(pair)
    return found


def _named(value):
    """(entry ids, transitions or None). Transitions sit after a semicolon: `dark switch_on`."""
    text = " ".join(value.split())
    moves = None
    if ";" in text:
        text, moves = text.split(";", 1)
        text, moves = text.strip(), moves.strip()
    if text == "none":
        return [], _transition_list(moves)
    found = []
    for part in text.split(","):
        part = part.strip()
        m = RAN.match(part)
        if not m:
            raise ValueError("Entries ran has %r, which is not an entry" % part)
        found.append(m.group(1))
    if not found:
        raise ValueError("Entries ran is empty")
    return found, _transition_list(moves)


def _transition_gaps(named, transitions, entries):
    """Moves on the paths of the entries that ran, against the moves the line names."""
    by_id = {e["id"]: e for e in entries}
    wanted = []
    for eid in named:
        path = (by_id.get(eid) or {}).get("path")
        if not path:
            continue
        for pair in zip(path["states"], path["moves"]):
            if pair not in wanted:
                wanted.append(pair)
    if transitions is None:
        return ["Entries ran does not name %s %s" % pair for pair in wanted]
    problems = ["Entries ran does not name %s %s" % pair for pair in wanted if pair not in transitions]
    problems += ["Entries ran names %s %s, which was not exercised" % pair for pair in transitions if pair not in wanted]
    return problems


def _word(text, name):
    return re.search(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])" % re.escape(name), text) is not None


def _tested(texts, *names):
    """True when one test file names every one of these words."""
    return any(all(_word(text, name) for name in names) for text in texts)


def _walk_problems(entry, charts):
    """The path is a real walk on one registered chart."""
    path = entry.get("path")
    if not path:
        return []
    found = [chart for chart in charts if chart["id"] == path["chart"]]
    if not found:
        return ["entry %s names %s, which is not a registered chart" % (entry["id"], path["chart"])]
    if len(found) > 1:
        return ["entry %s names %s, which is registered more than once" % (entry["id"], path["chart"])]
    states = found[0]["data"]["states"]
    here = path["states"][0]
    if here not in states:
        return ["entry %s path starts at %s, which %s does not have" % (entry["id"], here, path["chart"])]
    for move, dest in zip(path["moves"], path["states"][1:]):
        on = states[here].get("on") or {}
        if move not in on:
            return ["entry %s path has no move %s from %s" % (entry["id"], move, here)]
        target = on[move].get("target")
        if target != dest:
            return ["entry %s path sends %s to %s, and %s sends it to %s" % (entry["id"], move, dest, path["chart"], target)]
        if dest not in states:
            return ["entry %s path goes to %s, which %s does not have" % (entry["id"], dest, path["chart"])]
        here = dest
    return []


def _holes(entries, charts, texts):
    """States and moves no map path visits and no test names. The caller does not treat this list as a pass."""
    texts = texts or []
    problems = []
    for chart in charts:
        cid = chart["id"]
        states = chart["data"].get("states") or {}
        on_map_states, on_map_moves = set(), set()
        for entry in entries:
            path = entry.get("path")
            if not path or path["chart"] != cid:
                continue
            on_map_states.update(path["states"])
            on_map_moves.update(zip(path["states"], path["moves"]))
        for name in states:
            if name in on_map_states or _tested(texts, cid, name):
                continue
            problems.append("state '%s' on %s has no map entry and no test" % (name, cid))
        for name, node in states.items():
            for move in (node.get("on") or {}):
                if (name, move) in on_map_moves or _tested(texts, cid, name, move):
                    continue
                problems.append("move '%s' from %s on %s has no map entry and no test" % (move, name, cid))
    return problems


def registered_charts(root, loaded):
    """(charts, problems). No registry file means no registered charts. A named file that is gone is a problem.

    shortcut: a chart left out of the registry is not listed, the registry is the set this check reads.
    """
    import chartline
    mod = chartline.charts_mod()
    path = mod.registry_file(root)
    if not path.is_file():
        return [], []
    rows, problems = mod.load_registry(path)
    if rows is None:
        return [], problems
    by_rel = {chart["rel"]: chart["data"] for chart in loaded}
    charts, seen = [], set()
    for row in rows:
        rel = row["path"]
        data = by_rel.get(rel)
        if data is None:
            problems.append("registered chart %s is missing" % rel)
            continue
        cid = data.get("id")
        if cid in seen:
            problems.append("chart %s is registered more than once" % cid)
            continue
        seen.add(cid)
        charts.append({"id": cid, "rel": rel, "data": data})
    return charts, problems


def read_tests(root):
    """The text of each test_*.py under the repo. A test covers a name only when this text names it."""
    root = Path(root)
    texts = []
    if not root.is_dir():
        return texts
    for path in sorted(root.rglob("test_*.py")):
        if any(part in (".git", "__pycache__") for part in path.relative_to(root).parts):
            continue
        try:
            texts.append(path.read_text(encoding="utf-8-sig"))
        except (OSError, UnicodeDecodeError):
            continue
    return texts


def _ran_problems(pairs, entries, diff_text):
    """The #95 entry check, plus the moves of each entry that ran."""
    raw = pairs.get("Entries ran")
    if not entries:
        problems = ["no map"]
        if raw is None or " ".join(raw.split()) != "no map":
            problems.append("Entries ran must say no map")
        return problems
    if raw is not None and not raw.strip():
        return ["Entries ran is empty"]
    known = {e["id"] for e in entries}
    touched = _touched(entries, diff_paths(diff_text))
    if not touched:
        if raw is None:
            return []
        if " ".join(raw.split()) == "no map":
            return ["Entries ran says no map"]
        try:
            named, transitions = _named(raw)
        except ValueError as e:
            return [str(e)]
        problems = ["Entries ran names %s, which is not in the map" % i for i in named if i not in known]
        if not problems:
            problems.extend(_transition_gaps(named, transitions, entries))
        return problems
    if raw is None:
        return ["Entries ran is missing"]
    try:
        named, transitions = _named(raw)
    except ValueError as e:
        return [str(e)]
    problems = ["Entries ran does not name %s" % i for i in touched if i not in named]
    problems += ["Entries ran names %s, which is not in the map" % i for i in named if i not in known]
    problems.extend(_transition_gaps(named, transitions, entries))
    return problems


def report_line_problems(pairs, map_text, diff_text, charts=None, test_texts=None):
    """Problems for Entries ran. A map with no entries is 'no map' and never a pass.

    charts is the registered charts, or None when the report brought no --charts.
    A listed state or move with no map entry and no test is not a pass.
    """
    _, entries = parse_map(map_text)
    problems = _ran_problems(pairs, entries, diff_text)
    if charts is None:
        hit = next((entry["id"] for entry in entries if entry.get("path")), None)
        if hit:
            problems.append("entry %s names a chart path, and the report has no charts" % hit)
        return problems
    for entry in entries:
        problems.extend(_walk_problems(entry, charts))
    problems.extend(_holes(entries, charts, test_texts))
    return problems


