"""The Charts line on a builder report. run.py report calls this. Nothing here writes a file.

A line is unchanged, updated, or none touched. A missing or empty line is refused when the
diff touches a covered file. unchanged needs a reason then. The last-confirmed commit moves
in that same change only when the line says the chart still describes the code.
"""
import importlib.util
import json
import re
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

CONFIRMED = re.compile(r'"confirmed"\s*:\s*"([0-9a-fA-F]{7,40})"')
CONFIRMED_ONLY = re.compile(r'^\s*"confirmed"\s*:\s*"[0-9a-fA-F]{7,40}"\s*,?\s*$')
# A coverage entry on its own line. A state line is "name": { and does not match.
PATH_LINE = re.compile(r'^\s*"([^"]+)"\s*,?\s*$')
_MOD = None


def charts_mod():
    """The chart command. Loaded when a report brings --charts, not at import."""
    global _MOD
    if _MOD is not None:
        return _MOD
    try:
        path = hq_paths.hq_script("charts", "check.py", vendored=hq_paths.vendored_charts_check())
    except hq_paths.HQPathError as err:
        raise ValueError(str(err)) from None
    if not path.is_file():
        raise ValueError("chart command is not at %s" % path)
    spec = importlib.util.spec_from_file_location("chartcheck", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    _MOD = mod
    return mod


class _Charts(list):
    """The charts under one repo. root is where renames are resolved."""

    def __init__(self, root):
        super().__init__()
        self.root = root


def load_charts(root):
    """Charts under the project repo. A bad chart is a refusal. An empty folder is no charts."""
    mod = charts_mod()
    root = Path(root)
    if not root.is_dir():
        raise ValueError("no folder at %s" % root)
    found, problems = _Charts(root), []
    for path in mod.iter_charts(root):
        data, got = mod.load_chart(path)
        if got:
            problems.extend(got)
            continue
        found.append({"rel": path.relative_to(root).as_posix(), "data": data})
    if problems:
        raise ValueError("; ".join(problems))
    return found


def _bodies(text, git_path):
    """path -> (removed lines, added lines) for one unified diff."""
    files, targets = {}, []

    def use(path):
        if not path:
            return
        files.setdefault(path, ([], []))
        targets[:] = [path]

    for line in text.splitlines():
        if line.startswith("diff --git "):
            targets = []
            parts = line.split()
            if len(parts) >= 4:
                use(git_path(parts[3]) or git_path(parts[2]))
            continue
        if line.startswith("+++ "):
            use(git_path(line[4:]))
            continue
        if not targets or not line or line[0] not in "+-":
            continue
        if line.startswith(("+++", "---")):
            continue
        side = 1 if line[0] == "+" else 0
        for path in targets:
            files[path][side].append(line[1:])
    return files


def _body(files, rel):
    if rel in files:
        return files[rel]
    for path, body in files.items():
        if path.endswith("/" + rel) or rel.endswith("/" + path):
            return body
    return None


def _dropped(removed, coverage_ok):
    """Covered paths this diff takes off the chart. Dropping one does not hide the edit."""
    found = []
    for line in removed:
        one = PATH_LINE.match(line)
        if one and coverage_ok(one.group(1)):
            found.append(one.group(1))
            continue
        if '"coverage"' not in line:
            continue
        for token in re.findall(r'"([^"]+)"', line):
            if token != "coverage" and coverage_ok(token):
                found.append(token)
    return found


def _moved(removed, added):
    """True when the confirmed value in this file changes. The same sha is not a move."""
    old = {m.group(1).lower() for line in removed if (m := CONFIRMED.search(line))}
    new = {m.group(1).lower() for line in added if (m := CONFIRMED.search(line))}
    return bool(new) and new != old


def _code_edit(path, rel, files):
    """A covered path changed for a reason other than the confirmed line alone.

    shortcut: a confirmed field that shares its line with other fields counts as a code edit.
    Split that field onto its own line if a chart is minified.
    """
    if path != rel and not rel.endswith("/" + path) and not path.endswith("/" + rel):
        return True
    body = _body(files, rel)
    if body is None:
        return True
    for line in body[0] + body[1]:
        if line.strip() and not CONFIRMED_ONLY.match(line):
            return True
    return False


def _same_rel(path, rel):
    return path == rel or path.endswith("/" + rel) or rel.endswith("/" + path)


def _deleted_charts(files, have, coverage_ok):
    """Charts this diff deletes. Their coverage still counts, or deleting the file would hide the edit."""
    found = []
    for path, (removed, _added) in files.items():
        if not str(path).endswith(".chart.json") or not removed:
            continue
        if any(_same_rel(path, chart["rel"]) for chart in have):
            continue
        try:
            parsed = json.loads("\n".join(removed))
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, dict) and isinstance(parsed.get("coverage"), list):
            data = parsed
        else:
            covered = _dropped(removed, coverage_ok)
            if not covered:
                continue
            data = {"coverage": covered}
        found.append({"rel": path, "data": data})
    return found


def _hits(covered, paths, diff_renames, history, current_path):
    """Covered paths this diff edits, including a name a rename already landed on."""
    hit = []
    for path in covered:
        current = current_path(history, path)
        names = {path, current, diff_renames.get(path), diff_renames.get(current)}
        names.discard(None)
        if not (names & paths or path in diff_renames or current in diff_renames):
            continue
        chosen = current if current in paths or current in diff_renames else path
        if chosen not in hit:
            hit.append(chosen)
    return hit


def _facts(charts, diff_text):
    """(touched, moved_with_code). touched means a covered file is in the diff."""
    mod = charts_mod()
    diff_renames, paths = mod.parse_diff(diff_text)
    files = _bodies(diff_text, mod.git_path)
    root = getattr(charts, "root", None)
    repo = mod.find_repo(root) if root else None
    charts = list(charts) + _deleted_charts(files, charts, mod.coverage_ok)
    touched = False
    moved_with_code = False
    for chart in charts:
        rel = chart["rel"]
        data = chart["data"]
        body = _body(files, rel)
        covered = list(data.get("coverage") or [])
        if body:
            covered.extend(_dropped(body[0], mod.coverage_ok))
        confirmed = data.get("confirmed")
        history = mod.renames_since(repo, confirmed) if repo and isinstance(confirmed, str) else {}
        hit = _hits(covered, paths, diff_renames, history, mod.current_path)
        if hit:
            touched = True
        if body and _moved(body[0], body[1]) and any(_code_edit(path, rel, files) for path in hit):
            moved_with_code = True
    return touched, moved_with_code


def _parse(raw):
    """(kind, reason). kind is unchanged, updated, none, or None when the words are not a line value."""
    text = " ".join(raw.split())
    if text == "none touched":
        return "none", ""
    for word in ("unchanged", "updated"):
        if text == word:
            return word, ""
        if text.startswith(word):
            rest = text[len(word):].strip(" \t,;:()")
            if rest and any(c.isalpha() for c in rest):
                return word, rest
            return word, ""
    return None, ""


def _confirms(raw):
    return "still describes" in " ".join((raw or "").split()).casefold()


def line_problems(pairs, charts, diff_text):
    """Problems for the Charts line. No charts and a diff that misses them is a pass."""
    raw = pairs.get("Charts")
    touched, moved = _facts(charts, diff_text or "")
    if raw is not None and not raw.strip():
        return ["Charts is empty"]
    kind, reason = (None, "") if raw is None else _parse(raw)
    problems = []
    if raw is not None and kind is None:
        problems.append("Charts is not unchanged, updated, or none touched")
    if touched and raw is None:
        problems.append("Charts is missing")
    if touched and kind == "unchanged" and not reason:
        problems.append("Charts says unchanged with no reason, and the diff touches coverage")
    if touched and kind == "none":
        problems.append("Charts says none touched, and the diff touches coverage")
    if moved and not _confirms(raw):
        problems.append("the last-confirmed commit moved with a code edit, and Charts does not say the chart still describes the code")
    return problems


