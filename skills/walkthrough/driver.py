"""The one command that runs the feature-map entries a ticket names.

The builder and the walk both call this. Walkthrough map mode calls it too.
It prints one line, Entries ran:, with pass or fail for each named entry.

    py -3.12 driver.py --map FEATURE-MAP.md --entries sign-in,page-numbers --out out --start http://127.0.0.1:9/

A chart path uses this same command. A bindings file maps each event to one click or one fill.
The report is then pass or fail per step.

    py -3.12 driver.py --chart board.chart.json --bindings bindings.json --path "board closed sign_in welcome read reading" --out out --start http://127.0.0.1:9/

Exit 0 when every named entry passed, or every step of a chart path passed. 1 when one failed. 2 when the input was bad.
Made-up data only. A mask is a solid black block, painted after the words are checked.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

def _load_hq_paths():
    import importlib.util
    here = Path(__file__).resolve().parent
    for folder in (here, *here.parents):
        cand = folder / "hq_paths.py"
        if cand.is_file():
            spec = importlib.util.spec_from_file_location("hq_paths", cand)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    raise ImportError("hq_paths.py is missing; keep it in the plugin skills/ folder, or copy it beside this script")


hq_paths = _load_hq_paths()

_HERE = Path(__file__).resolve().parent
for _folder in (_HERE.parent / "coordinate", _HERE):
    _folder = str(_folder)
    if _folder not in sys.path:
        sys.path.insert(0, _folder)
import featuremap  # noqa: E402


def see_text(eid, see):
    """The words after 'and see'. That is what must show for the entry to pass."""
    mark = " and see "
    at = see.lower().rfind(mark)
    if at < 0:
        raise ValueError("entry %s has no 'and see' words" % eid)
    text = see[at + len(mark):].strip()
    if text.endswith("."):
        text = text[:-1].rstrip()
    if not any(c.isalpha() for c in text):
        raise ValueError("entry %s has no 'and see' words" % eid)
    return text


def entry_ids(text):
    if text is None or not str(text).strip():
        raise ValueError("name the entries this ticket runs, with --entries")
    found = []
    for part in str(text).split(","):
        eid = part.strip()
        if not eid:
            raise ValueError("name the entries this ticket runs, with --entries")
        if not featuremap.ENTRY_ID.match(eid):
            raise ValueError("%r is not an entry id" % eid)
        if eid in found:
            raise ValueError("%s is repeated" % eid)
        found.append(eid)
    return found


def mask_boxes(raw):
    boxes = []
    for box in raw or []:
        if len(box) != 4:
            raise ValueError("a mask is X Y W H")
        x, y, w, h = (int(n) for n in box)
        if x < 0 or y < 0 or w < 1 or h < 1:
            raise ValueError("a mask stays on the page and needs a width and a height")
        boxes.append((x, y, w, h))
    return boxes



def _charts():
    path = hq_paths.hq_script("charts", "check.py", vendored=hq_paths.vendored_charts_check())
    import importlib.util
    spec = importlib.util.spec_from_file_location("chartcheck", path)
    if spec is None or spec.loader is None:
        raise ValueError("chart command is not readable at %s" % path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_chart(path):
    """A linted chart. A bad file raises ValueError and names the first problem."""
    data, problems = _charts().load_chart(path)
    if data is None:
        raise ValueError(problems[0] if problems else "chart is not valid")
    return data


def _words(text):
    return isinstance(text, str) and any(c.isalpha() for c in text)


def load_bindings(path, chart):
    """Each event is one click or one fill. A fill value has to be one of the made-up strings."""
    file = Path(path)
    try:
        raw = file.read_text(encoding="utf-8-sig")
    except OSError as exc:
        raise ValueError("cannot read the bindings: %s" % exc)
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("bindings are not valid JSON (%s)" % exc.msg)
    if not isinstance(data, dict):
        raise ValueError("bindings must be a JSON object")
    for key in data:
        if key not in ("data", "events"):
            raise ValueError("unknown field '%s' in the bindings" % key)
    made = data.get("data")
    if not isinstance(made, list) or not made or not all(_words(item) for item in made):
        raise ValueError("bindings data must be the made-up strings the fills may use")
    events = data.get("events")
    if not isinstance(events, dict) or not events:
        raise ValueError("bindings have no events")
    known = set()
    for state in chart["states"].values():
        known.update(state.get("on") or {})
    out = {}
    allowed = ("do", "caption", "role", "name", "text", "selector", "value")
    for name, spec in events.items():
        if name not in known:
            raise ValueError("bindings name %s, which the chart does not" % name)
        if not isinstance(spec, dict):
            raise ValueError("event %s is not a click or a fill" % name)
        kind = spec.get("do")
        if kind not in ("click", "fill"):
            raise ValueError("event %s must be a click or a fill" % name)
        for key in spec:
            if key not in allowed:
                raise ValueError("unknown field '%s' on event %s" % (key, name))
        targets = [key for key in ("role", "text", "selector") if key in spec]
        if len(targets) != 1 or not isinstance(spec[targets[0]], str) or not spec[targets[0]].strip():
            raise ValueError("event %s needs one target" % name)
        if not _words(spec.get("caption")):
            raise ValueError("event %s needs a caption" % name)
        step = {"do": kind, "caption": spec["caption"], targets[0]: spec[targets[0]]}
        if targets[0] == "role" and "name" in spec:
            if not isinstance(spec["name"], str) or not spec["name"].strip():
                raise ValueError("event %s has an empty name" % name)
            step["name"] = spec["name"]
        if kind == "fill":
            value = spec.get("value")
            if not isinstance(value, str) or value not in made:
                raise ValueError("event %s fills %r, which is not in its made-up data" % (name, value))
            step["value"] = value
        elif "value" in spec:
            raise ValueError("event %s is a click and has a value" % name)
        out[name] = step
    return {"data": list(made), "events": out}


def _accept_steps(steps):
    import walkthrough
    fd, name = tempfile.mkstemp(suffix=".json")
    os.close(fd)
    try:
        Path(name).write_text(json.dumps({"steps": steps}), encoding="utf-8")
        walkthrough.load_steps(name)
    finally:
        os.unlink(name)


def steps_for_path(chart_path, bindings_path, path_text):
    """Walkthrough steps for one chart path. Each move is its click or fill, then an expect of the next state's words."""
    chart = load_chart(chart_path)
    bindings = load_bindings(bindings_path, chart)
    path = featuremap._path_value("path", path_text)
    if path["chart"] != chart["id"]:
        raise ValueError("path names %s, and the chart is %s" % (path["chart"], chart["id"]))
    problems = featuremap._walk_problems({"id": "walk", "path": path}, [{"id": chart["id"], "data": chart}])
    if problems:
        raise ValueError(problems[0].replace("entry walk ", "", 1))
    steps = []
    states = chart["states"]
    for move, dest in zip(path["moves"], path["states"][1:]):
        if move not in bindings["events"]:
            raise ValueError("path move %s has no binding" % move)
        steps.append(dict(bindings["events"][move]))
        label = states[dest]["description"]
        steps.append({"do": "expect", "text": label, "caption": label})
    _accept_steps(steps)
    return steps


def _unpainted(report, boxes):
    if report.get("mask_error"):
        return True
    if not boxes:
        return False
    return not any(item.get("why") == "mask" for item in report.get("masks") or [])


def _chartish(args):
    return bool(getattr(args, "chart", None) or getattr(args, "bindings", None) or getattr(args, "path", None))


def run_chart(args):
    """Run one named path. The per-step report is the one test mode already writes."""
    out = Path(args.out)
    try:
        if not getattr(args, "chart", None) or not getattr(args, "bindings", None) or not getattr(args, "path", None):
            raise ValueError("a chart path needs --chart, --bindings and --path")
        steps = steps_for_path(args.chart, args.bindings, args.path)
        boxes = mask_boxes(getattr(args, "mask", None))
    except ValueError as exc:
        return fail_input(out, exc)
    proc = None
    try:
        proc = _launch(args)
        import walkthrough
        report = {"passed": False, "mode": "test", "start": args.start, "launch_pid": None, "steps": [], "summary": ""}
        if proc is not None:
            report["launch_pid"] = proc.pid
        ns = argparse.Namespace(
            start=args.start, mode="test", step_timeout=float(getattr(args, "step_timeout", None) or 5),
            state=getattr(args, "state", None), auth=getattr(args, "auth", None),
            masks=boxes, cover_marked=True, shot=str(out / "path.png"),
        )
        _fresh_chart(out)
        try:
            code = walkthrough.browse(ns, steps, out, report)
        except ValueError as exc:
            if "Chromium" in str(exc):
                return fail_input(out, exc)
            report["summary"] = str(exc)
            report["passed"] = False
            try:
                walkthrough.write_report(out, report)
            except OSError as err:
                print(err, file=sys.stderr)
                return 2
            print(exc, file=sys.stderr)
            return 1
        if code == 0 and _unpainted(report, boxes):
            report["passed"] = False
            report["summary"] = "the solid block was not painted"
            walkthrough.write_report(out, report)
            return 1
        return code
    except ValueError as exc:
        return fail_input(out, exc)
    finally:
        if proc is not None:
            import walkthrough
            walkthrough.stop(proc)


def steps_for(folder, entry):
    eid = entry["id"]
    path = Path(folder) / "entries" / ("%s.json" % eid)
    if not path.is_file():
        raise ValueError("entry %s has no steps file entries/%s.json" % (eid, eid))
    import walkthrough
    try:
        steps = walkthrough.load_steps(path)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        raise ValueError("entry %s steps: %s" % (eid, exc))
    for step in steps:
        if step.get("do") != "fill":
            continue
        value = step.get("value") or ""
        if not value or value not in entry["data"]:
            raise ValueError("entry %s fills %r, which is not in its made-up data" % (eid, value))
    seen = see_text(eid, entry["see"])
    return list(steps) + [{"do": "expect", "text": seen, "caption": entry["see"]}]


def prepare(args):
    """The plan, or (None, {}, boxes) when the map has no entries. A bad map raises ValueError."""
    if not getattr(args, "map", None):
        raise ValueError("need --map FEATURE-MAP.md")
    path = Path(args.map)
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ValueError("cannot read the map: %s" % exc)
    _purpose, entries = featuremap.parse_map(text)
    boxes = mask_boxes(getattr(args, "mask", None))
    if not entries:
        return None, {}, boxes
    ids = entry_ids(getattr(args, "entries", None))
    by_id = {entry["id"]: entry for entry in entries}
    plan = []
    for eid in ids:
        if eid not in by_id:
            raise ValueError("%s is not in the map" % eid)
        plan.append({"entry": by_id[eid], "steps": steps_for(path.parent, by_id[eid])})
    return plan, by_id, boxes


def report_line(results, by_id):
    """Entries ran: id (pass), id (fail); state move. The moves are the paths of the entries that ran."""
    parts = ["%s (%s)" % (eid, status) for eid, status in results]
    moves = []
    for eid, _status in results:
        path = (by_id.get(eid) or {}).get("path")
        if not path:
            continue
        for state, move in zip(path["states"], path["moves"]):
            token = "%s %s" % (state, move)
            if token not in moves:
                moves.append(token)
    line = "Entries ran: " + ", ".join(parts)
    if moves:
        line += "; " + ", ".join(moves)
    return line


def _write(out, payload, text):
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    (out / "summary.txt").write_text(text + "\n", encoding="utf-8")


def fail_input(out, err):
    msg = str(err)
    try:
        _write(out, {"passed": False, "line": "", "summary": msg, "entries": []}, msg)
    except OSError as exc:
        print(exc, file=sys.stderr)
        return 2
    print(msg, file=sys.stderr)
    return 2


def emit(out, line, code, entries):
    _write(out, {"passed": code == 0, "line": line, "summary": line, "entries": entries}, line)
    print(line)
    return code


def _fresh_chart(out):
    """Drop the previous stills. A reused out dir must not keep an old pass or an old failure."""
    out.mkdir(parents=True, exist_ok=True)
    shot = out / "path.png"
    if shot.is_file():
        shot.unlink()
    for old in out.glob("fail-step-*.png"):
        if old.is_file():
            old.unlink()


def _fresh_entry(out, eid):
    """Drop the previous still and report for this entry. A reused out dir must not keep an old pass."""
    entry_out = out / "entries" / eid
    if entry_out.exists():
        shutil.rmtree(entry_out)
    entry_out.mkdir(parents=True)
    shot = out / ("%s.png" % eid)
    if shot.is_file():
        shot.unlink()
    return entry_out, shot


def _write_entry(entry_out, report):
    report["passed"] = False
    (entry_out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


def run_one(args, out, item, boxes):
    import walkthrough
    eid = item["entry"]["id"]
    entry_out, shot = _fresh_entry(out, eid)
    report = {"passed": False, "mode": "test", "start": args.start, "launch_pid": None, "steps": [], "summary": ""}
    ns = argparse.Namespace(
        start=args.start, mode="test", step_timeout=float(getattr(args, "step_timeout", None) or 5),
        state=None, auth=None, masks=boxes, cover_marked=True, shot=str(shot),
    )
    try:
        code = walkthrough.browse(ns, item["steps"], entry_out, report)
    except ValueError as exc:
        report["summary"] = str(exc)
        report["passed"] = False
        _write_entry(entry_out, report)
        if "Chromium" in str(exc):
            raise
        code = 1
    status = "pass" if code == 0 else "fail"
    if status == "pass" and _unpainted(report, boxes):
        status = "fail"
        report["summary"] = "the solid block was not painted"
    return {
        "id": eid,
        "status": status,
        "screenshot": shot.name if shot.is_file() else None,
        "error": None if status == "pass" else (report.get("summary") or "failed"),
        "masks": report.get("masks") or [],
    }


def _launch(args):
    import walkthrough
    if args.launch:
        if not args.start:
            raise ValueError("--launch needs --start (the URL that answers when the app is ready)")
        proc = subprocess.Popen(args.launch, shell=True, start_new_session=(os.name != "nt"))
        if not walkthrough.wait_ready(args.start, proc, float(getattr(args, "ready_timeout", None) or 60)):
            walkthrough.stop(proc)
            raise ValueError("app never answered at %s" % args.start)
        return proc
    if not args.start:
        raise ValueError("need --start URL")
    return None


def run(args):
    out = Path(args.out)
    if _chartish(args):
        if getattr(args, "map", None) or getattr(args, "entries", None):
            return fail_input(out, ValueError("a chart path uses --chart, --bindings and --path"))
        return run_chart(args)
    try:
        plan, by_id, boxes = prepare(args)
    except ValueError as exc:
        return fail_input(out, exc)
    if plan is None:
        return emit(out, "Entries ran: no map", 2, [])
    proc = None
    try:
        proc = _launch(args)
        results = [run_one(args, out, item, boxes) for item in plan]
        line = report_line([(row["id"], row["status"]) for row in results], by_id)
        code = 0 if all(row["status"] == "pass" for row in results) else 1
        return emit(out, line, code, results)
    except ValueError as exc:
        return fail_input(out, exc)
    finally:
        if proc is not None:
            import walkthrough
            walkthrough.stop(proc)


def from_walk(args):
    """Map mode already parsed these flags. This is the same run the command does."""
    return argparse.Namespace(
        map=getattr(args, "map", None),
        entries=getattr(args, "entries", None),
        chart=getattr(args, "chart", None),
        bindings=getattr(args, "bindings", None),
        path=getattr(args, "path", None),
        out=args.out,
        start=getattr(args, "start", None),
        launch=getattr(args, "launch", None),
        mask=getattr(args, "mask", None),
        auth=getattr(args, "auth", None),
        state=getattr(args, "state", None),
        step_timeout=getattr(args, "step_timeout", 5),
        ready_timeout=getattr(args, "ready_timeout", 60),
    )


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--map", help="the app's FEATURE-MAP.md")
    ap.add_argument("--entries", help="comma-separated ids the ticket names")
    ap.add_argument("--chart", help="a chart file. With --bindings and --path, run that walk")
    ap.add_argument("--bindings", help="per-app file: each event is one click or one fill")
    ap.add_argument("--path", help="chart id, then state, move, state, and so on")
    ap.add_argument("--out", required=True)
    ap.add_argument("--start", help="URL to open")
    ap.add_argument("--launch", help="command that starts the app; stopped when the run ends")
    ap.add_argument("--mask", nargs=4, type=int, action="append", metavar=("X", "Y", "W", "H"),
                    help="solid black block, in page pixels")
    ap.add_argument("--step-timeout", type=float, default=5)
    ap.add_argument("--ready-timeout", type=float, default=60)
    return run(ap.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())

