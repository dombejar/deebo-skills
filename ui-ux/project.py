"""The project file: one JSON file at a project's root, `ui-ux.json`, that tells
the checks what the project is. Standard library only.

    {
      "app": "phone",                        # or "desk"; --app on the command line wins
      "design_file": "design/tokens.json",   # holds {"scales": {"space": [4, 8, ...], ...}}
      "icon_family": "Made-up Icons",
      "pictures": ["refs/home.png"],         # screens the project likes, for the reviewer
      "questions": "review/questions.md",    # the project's own question list
      "lines": {"J2": {"to": "warn", "reason": "Why this project differs."}},
      "safe_to_tap": ["button#send-test"],  # risky-looking controls a probe may tap
      "screens": {"note": {"url": "note.html", "files": ["site/note.js"]}},  # each screen's own files
      "look": ["site/*.css"],                # style files: a change to these alone is test tier 1
      "shared": ["site/frame.js", "server.py"]  # frame and server files: test tier 3
    }

Every field is optional. Paths are relative to the project file.
`screens`, `look` and `shared` tell skills/coordinate/tier.py which file is which.
A file in none of them is unknown, and an unknown file is test tier 3.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass, field
from pathlib import Path

NAME = "ui-ux.json"
FIELDS = ("app", "design_file", "icon_family", "pictures", "questions", "lines", "safe_to_tap",
          "screens", "look", "shared")
SCREEN_NAME = re.compile(r"^[a-z][a-z0-9-]*$")
SCREEN_FIELDS = ("url", "files")
# What a project may move a line to. The house result of a broken line is fail.
MOVES = ("warn", "fail")


class ProjectError(Exception):
    """The project file cannot be used. The command refuses, with this text."""


@dataclass
class Project:
    path: Path
    app: str = ""
    design_file: Path | None = None
    scales: dict[str, list[float]] = field(default_factory=dict)
    icon_family: str = ""
    pictures: list[Path] = field(default_factory=list)
    questions: Path | None = None
    changed: dict[str, dict] = field(default_factory=dict)  # line id -> {"to", "reason"}
    safe_to_tap: list[str] = field(default_factory=list)  # controls a probe may tap though they look risky
    screens: dict[str, dict] = field(default_factory=dict)  # screen name -> {"url", "files"}
    look: list[str] = field(default_factory=list)  # style file paths or patterns
    shared: list[str] = field(default_factory=list)  # frame and server file paths or patterns
    has_files: bool = False  # the project file names screens, look or shared

    def changed_text(self) -> str:
        """For the Feel line: "changed J2 to warn, K4 to fail", or "changed none"."""
        if not self.changed:
            return "changed none"
        return "changed " + ", ".join(f"{lid} to {c['to']}" for lid, c in self.changed.items())

    def as_dict(self) -> dict:
        return {
            "path": str(self.path), "app": self.app or None,
            "design_file": str(self.design_file) if self.design_file else None,
            "scales": self.scales, "icon_family": self.icon_family or None,
            "pictures": [str(p) for p in self.pictures],
            "questions": str(self.questions) if self.questions else None,
            "changed": self.changed, "safe_to_tap": self.safe_to_tap,
            "screens": self.screens, "look": self.look, "shared": self.shared,
        }


def find(project_dir: Path | None, named: str | None) -> Path | None:
    """The project file to read: the one named, or ui-ux.json at the project's root."""
    if named:
        return Path(named)
    if project_dir is not None and (project_dir / NAME).is_file():
        return project_dir / NAME
    return None


def _json(path: Path, what: str):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ProjectError(f"{what} {path} does not exist") from None
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProjectError(f"{what} {path} cannot be read: {exc}") from None


def _text(data: dict, key: str, path: Path) -> str:
    v = data.get(key, "")
    if not isinstance(v, str):
        raise ProjectError(f"{path.name}: {key} must be text")
    return v.strip()


def _file(base: Path, rel, key: str, path: Path) -> Path:
    if not isinstance(rel, str) or not rel.strip():
        raise ProjectError(f"{path.name}: {key} must be a file path")
    target = base / rel
    if not target.is_file():
        raise ProjectError(f"{path.name}: {key} {rel} does not exist")
    return target


def _scales(design: Path) -> dict[str, list[float]]:
    data = _json(design, "design file")
    scales = data.get("scales") if isinstance(data, dict) else None
    if not isinstance(scales, dict):
        raise ProjectError(f"design file {design} has no scales object")
    out = {}
    for name, steps in scales.items():
        if (not isinstance(steps, list) or not steps
                or not all(isinstance(s, (int, float)) and not isinstance(s, bool) and math.isfinite(s)
                           for s in steps)):
            raise ProjectError(f"design file {design}: scale {name!r} must be a list of finite numbers")
        out[name] = steps
    return out


def _plain_path(text: str) -> bool:
    """A path relative to the project file, with no `./`, `..`, root or drive. `*` may stand for any text."""
    if not text or text.startswith(("/", "\\", "~")) or "\\" in text or ":" in text:
        return False
    return all(part not in ("", ".", "..") for part in text.split("/"))


def _patterns(data: dict, key: str, path: Path) -> list[str]:
    found = data.get(key, [])
    if not isinstance(found, list) or not all(isinstance(s, str) and _plain_path(s.strip()) for s in found):
        raise ProjectError(f"{path.name}: {key} must be a list of paths in the project, such as \"site/*.css\"")
    return [s.strip() for s in found]


def _screens(found, path: Path) -> dict[str, dict]:
    if not isinstance(found, dict):
        raise ProjectError(f"{path.name}: screens must map a screen name to its url and files")
    out = {}
    for name, screen in found.items():
        if not isinstance(name, str) or not SCREEN_NAME.match(name):
            raise ProjectError(f"{path.name}: screens: {name!r} is not a plain name, such as \"note\"")
        if not isinstance(screen, dict):
            raise ProjectError(f"{path.name}: screens: {name} must be {{\"url\": ..., \"files\": [...]}}")
        extra = sorted(set(screen) - set(SCREEN_FIELDS))
        if extra:
            raise ProjectError(f"{path.name}: screens: {name}: unknown field {', '.join(extra)}")
        url, files = screen.get("url"), screen.get("files")
        if not isinstance(url, str) or not url.strip():
            raise ProjectError(f"{path.name}: screens: {name} has no url, the page that shows it")
        if re.match(r"^(?:[A-Za-z][A-Za-z0-9+.-]*:|//|\\\\)", url.strip()):
            raise ProjectError(f"{path.name}: screens: {name} url must be a page of the app, such as \"note.html\", "
                               "not a link to another host")
        if (not isinstance(files, list) or not files
                or not all(isinstance(s, str) and _plain_path(s.strip()) for s in files)):
            raise ProjectError(f"{path.name}: screens: {name} files must be a list of paths in the project")
        out[name] = {"url": url.strip(), "files": [s.strip() for s in files]}
    return out


def read(path: Path, line_ids) -> Project:
    """Reads and checks a project file. Raises ProjectError on anything it cannot use."""
    data = _json(path, "project file")
    if not isinstance(data, dict):
        raise ProjectError(f"{path.name} must hold one JSON object")
    unknown = sorted(set(data) - set(FIELDS))
    if unknown:
        raise ProjectError(f"{path.name}: unknown field {', '.join(unknown)}; "
                           f"the fields are {', '.join(FIELDS)}")
    base = path.parent
    p = Project(path=path, app=_text(data, "app", path).lower(),
                icon_family=_text(data, "icon_family", path))
    if "design_file" in data:
        p.design_file = _file(base, data["design_file"], "design_file", path)
        p.scales = _scales(p.design_file)
    pictures = data.get("pictures", [])
    if not isinstance(pictures, list):
        raise ProjectError(f"{path.name}: pictures must be a list of file paths")
    p.pictures = [_file(base, rel, "picture", path) for rel in pictures]
    if "questions" in data:
        p.questions = _file(base, data["questions"], "questions", path)

    safe = data.get("safe_to_tap", [])
    if not isinstance(safe, list) or not all(isinstance(s, str) and s.strip() for s in safe):
        raise ProjectError(f"{path.name}: safe_to_tap must be a list of control names, such as \"button#send-test\"")
    p.safe_to_tap = [s.strip() for s in safe]
    p.look = _patterns(data, "look", path)
    p.shared = _patterns(data, "shared", path)
    p.screens = _screens(data.get("screens", {}), path)
    p.has_files = any(k in data for k in ("screens", "look", "shared"))

    lines = data.get("lines", {})
    if not isinstance(lines, dict):
        raise ProjectError(f"{path.name}: lines must map a line number to a change")
    known = set(line_ids)
    for lid, change in lines.items():
        if lid not in known:
            raise ProjectError(f"{path.name}: line {lid} is not in the list")
        if not isinstance(change, dict) or change.get("to") not in MOVES:
            raise ProjectError(f"{path.name}: line {lid} must move to warn or fail, as "
                               '{"to": "warn", "reason": "..."}')
        reason = change.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            raise ProjectError(f"{path.name}: line {lid} is changed with no reason")
        extra = sorted(set(change) - {"to", "reason"})
        if extra:
            raise ProjectError(f"{path.name}: line {lid}: unknown field {', '.join(extra)}")
        p.changed[lid] = {"to": change["to"], "reason": reason.strip()}
    return p
