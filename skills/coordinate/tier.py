"""Test tiers (ticket 200): read a ticket's changed files and name its test tier. The builder does not choose.
It holds UI and UX line T5.

    python -I tier.py --project <app folder> --diff <changed files> [--repo <repo root>] [--map <FEATURE-MAP.md>] [--json]

--diff is `git diff --name-only --no-renames <integration branch>...HEAD` saved to a file, or the ticket's
unified diff. --no-renames keeps a renamed file's old path in the list, so its old kind still counts.
Its paths are relative to --repo, which is the app folder unless named.

Tier 1, look: only style files changed. Run the ticket's own click test, the check command, and pictures
of every screen before and after (pictures.py).
Tier 2, one screen: one screen's own files changed, and maybe style files. Run tier 1, and the click tests
that open that screen. They are the feature map's entries that touch the screen's files.
Tier 3, frame or server: anything else. Run the whole tree.

Which file is which comes from the project file (ui-ux.json: screens, look, shared) and the feature map
(FEATURE-MAP.md beside it). The map and its entries/<id>.json files are click tests, not the app, so they
raise no tier. A file the script does not know is tier 3. So is a change to two screens,
a screen with no click test on the map, and an app with no project file or no map.
Exit 0 with the tier, 2 when the input is bad. Nothing here writes a file.
"""
import argparse
import fnmatch
import json
import shlex
import sys
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
DRIVER = HERE.parent / "walkthrough" / "driver.py"  # the walkthrough skill beside this one, so the printed command opens from any folder
UIUX = HERE.parent.parent / "ui-ux"
for _folder in (HERE, UIUX):
    if str(_folder) not in sys.path:
        sys.path.insert(0, str(_folder))
import featuremap  # noqa: E402
import project as projectfile  # noqa: E402

NAMES = {1: "look", 2: "one screen", 3: "frame or server"}
RUNS = {
    1: ["the ticket's own click test", "the check command",
        "pictures of every screen before and after (pictures.py)"],
    2: ["the ticket's own click test", "the check command",
        "pictures of every screen before and after (pictures.py)", "the click tests that open the screen"],
    3: ["the whole tree: every test in the repo, by bk preflight when the build rules name a pipeline, or else in the test slot"],
}


@dataclass
class Spec:
    """Which file is which, from the project file. Paths are relative to the app folder."""
    screens: dict = field(default_factory=dict)
    look: list = field(default_factory=list)
    shared: list = field(default_factory=list)

    def kind(self, path):
        """(kind, screen). Kind is shared, screen, look or unknown. A file in two screens is shared."""
        if _matches(path, self.shared):
            return "shared", None
        mine = [name for name, s in self.screens.items() if _matches(path, s["files"])]
        if len(mine) > 1:
            return "shared", None
        if mine:
            return "screen", mine[0]
        if _matches(path, self.look):
            return "look", None
        return "unknown", None


def _matches(path, patterns):
    return any(path == p or ("*" in p and fnmatch.fnmatchcase(path, p)) for p in patterns)


def changed_paths(text):
    """The files a name-only list or a unified diff names. A rename counts under the old path and the new one."""
    lines = [line.strip() for line in text.replace("\r\n", "\n").split("\n")]
    if any(line.startswith(("diff --git ", "--- ", "+++ ")) for line in lines):
        return sorted(featuremap.diff_paths(text))
    return sorted({line for line in lines if line})


def app_prefix(app, repo):
    """The app folder from the repo root, such as apps/board, or "" when they are the same folder."""
    try:
        prefix = app.resolve().relative_to(repo.resolve()).as_posix()
    except ValueError:
        raise ValueError("the app folder %s is not inside the repo %s" % (app, repo))
    return "" if prefix == "." else prefix


def _relative(paths, app, repo):
    """(app paths, outside). Paths come from the repo root; the project names them from the app folder."""
    prefix = app_prefix(app, repo)
    inside, outside = [], []
    for path in paths:
        if prefix in ("", "."):
            inside.append(path)
        elif path.startswith(prefix + "/"):
            inside.append(path[len(prefix) + 1:])
        else:
            outside.append(path)
    return inside, outside


def _line_ids():
    rows = (UIUX / "lines.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(row)["id"] for row in rows if row.strip()]


def load_spec(app):
    """(Spec or None, why). None when the app has no project file, or the file names no screens, look or shared."""
    path = projectfile.find(app, None)
    if path is None:
        return None, "no project file (%s), so every file is unknown" % projectfile.NAME
    try:
        proj = projectfile.read(path, _line_ids())
    except projectfile.ProjectError as exc:
        raise ValueError(str(exc))
    if not proj.has_files:
        return None, "the project file names no screens, look or shared files, so every file is unknown"
    return Spec(screens=proj.screens, look=proj.look, shared=proj.shared), ""


def load_map(path):
    """The feature map's entries, or None when there is no map."""
    if not path.is_file():
        return None
    try:
        _purpose, entries = featuremap.parse_map(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError) as exc:
        raise ValueError("cannot read the feature map %s: %s" % (path, exc))
    except ValueError as exc:
        raise ValueError("the feature map %s: %s" % (path, exc))
    return entries


def click_tests(entries, files, prefix=""):
    """The map's entries that touch any of these files, in map order.

    A map's Touches may name a file from the app folder or from the repo root (with the app's prefix).
    """
    def mine(touch):
        if prefix and touch.startswith(prefix + "/"):
            touch = touch[len(prefix) + 1:]
        return _matches(touch, files)
    return [e["id"] for e in entries if any(mine(t) for t in e["touches"])]


def map_files(app, map_path):
    """(the map's path, its entries folder), both from the app folder; (None, None) when the map is outside it."""
    try:
        rel = map_path.resolve().relative_to(app.resolve()).as_posix()
    except ValueError:
        return None, None
    folder = rel.rpartition("/")[0]
    return rel, (folder + "/entries/" if folder else "entries/")


def is_map_file(path, rel, entries):
    """The feature map, or one entry's steps file beside it (entries/<id>.json)."""
    if rel is None:
        return False
    if path == rel:
        return True
    rest = path[len(entries):] if path.startswith(entries) else ""
    return rest.endswith(".json") and "/" not in rest and featuremap.ENTRY_ID.match(rest[:-5]) is not None


def decide(paths, app, repo=None, map_path=None):
    """The tier for these changed paths. A dict: tier, name, why, screens, click_tests, files, runs."""
    if not paths:
        raise ValueError("no changed files: the diff names none")
    app = Path(app)
    repo = Path(repo) if repo else app
    map_path = Path(map_path) if map_path else app / "FEATURE-MAP.md"
    inside, outside = _relative(paths, app, repo)
    spec, why_none = load_spec(app)
    map_rel, entries_dir = map_files(app, map_path)
    map_only = [p for p in inside if is_map_file(p, map_rel, entries_dir)]
    inside = [p for p in inside if p not in map_only]
    files = [{"path": p, "kind": "map"} for p in map_only]
    files += [{"path": p, "kind": "unknown"} for p in outside]
    reasons = ["%s is outside the app folder" % p for p in outside]
    screens = []
    for path in inside:
        kind, screen = spec.kind(path) if spec else ("unknown", None)
        row = {"path": path, "kind": kind}
        if screen:
            row["screen"] = screen
            if screen not in screens:
                screens.append(screen)
        files.append(row)
    kinds = {row["kind"] for row in files}
    if why_none:
        reasons.insert(0, why_none)
    elif "unknown" in kinds:
        reasons.append("the project file does not know " + ", ".join(r["path"] for r in files if r["kind"] == "unknown"))
    if "shared" in kinds:
        reasons.append("a frame or server file changed: " + ", ".join(r["path"] for r in files if r["kind"] == "shared"))
    tests = []
    if not reasons and len(screens) > 1:
        reasons.append("more than one screen changed: " + ", ".join(screens))
    if not reasons and screens:
        entries = load_map(map_path)
        if entries is None:
            reasons.append("no feature map at %s, so the screen's click tests are unknown" % map_path)
        else:
            tests = click_tests(entries, spec.screens[screens[0]]["files"], app_prefix(app, repo))
            if not tests:
                reasons.append("no click test on the feature map opens %s" % screens[0])
    if reasons:
        level, tests = 3, []
    elif screens:
        level = 2
    else:
        level = 1
    return {
        "tier": level, "name": NAMES[level], "why": "; ".join(reasons),
        "screens": screens if level == 2 else [], "click_tests": tests,
        "files": files, "runs": RUNS[level], "map": str(map_path),
    }


def render(result):
    level = result["tier"]
    head = "Tier: %d (%s" % (level, result["name"])
    head += (": %s)" % result["screens"][0]) if level == 2 else ")"
    out = [head, "Runs: " + "; ".join(result["runs"])]
    if result["why"]:
        out.append("Why: " + result["why"])
    if level == 2:
        ids = ",".join(result["click_tests"])
        out.append("Click tests: " + ", ".join(result["click_tests"]))
        out.append("Driver: python -I %s --map %s --entries %s --out <out dir> --start <url>"
                   % (shlex.quote(str(DRIVER)), result["map"], ids))
    out.append("Files:")
    for row in result["files"]:
        kind = "screen %s" % row["screen"] if row.get("screen") else row["kind"]
        out.append("- %s: %s" % (row["path"], kind))
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--project", required=True, help="the app folder: ui-ux.json and FEATURE-MAP.md are at its root")
    ap.add_argument("--diff", required=True, help="git diff --name-only --no-renames saved to a file, or the ticket's unified diff")
    ap.add_argument("--repo", help="the repo root the diff's paths start from; default: the app folder")
    ap.add_argument("--map", help="the feature map; default: FEATURE-MAP.md in the app folder")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        app = Path(a.project)
        if not app.is_dir():
            raise ValueError("the app folder %s does not exist" % app)
        try:
            text = Path(a.diff).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise ValueError("cannot read the diff %s: %s" % (a.diff, exc))
        result = decide(changed_paths(text), app, a.repo, a.map)
    except ValueError as exc:
        print("tier.py: %s" % exc, file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2) if a.json else render(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
