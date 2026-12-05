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
      "jobs": [{"name": "Buy socks", "steps": "walk/buy.json", "taps": 4}]
    }

Every field is optional. Paths are relative to the project file.

A job is one of the app's main jobs, for line A14. Its steps file is in the
walkthrough's form, {"steps": [{"do": "click", "role": "button", "name": "Add"}, ...]},
and the probe replays it from the page (hold and release are left to the
walkthrough). "taps" is the spec's count of taps for
the job; it may sit in the steps file instead, at its top level.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path

NAME = "ui-ux.json"
FIELDS = ("app", "design_file", "icon_family", "pictures", "questions", "lines", "safe_to_tap", "jobs")
# What a job's steps may do, as in the walkthrough. A click or a tap counts as a tap.
STEP_DOS = ("goto", "click", "tap", "fill", "press", "expect", "wait", "gone")
TAP_DOS = ("click", "tap")
# What a project may move a line to. The house result of a broken line is fail.
MOVES = ("warn", "fail")


class ProjectError(Exception):
    """The project file cannot be used. The command refuses, with this text."""


@dataclass
class Job:
    """One main job: its name, its steps (walkthrough form) and the spec's tap count, if given."""

    name: str
    steps_file: Path
    steps: list[dict]
    taps: int | None = None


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
    jobs: list[Job] = field(default_factory=list)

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
            "jobs": [{"name": j.name, "steps": str(j.steps_file), "taps": j.taps} for j in self.jobs],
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


def _count(v, where: str, path: Path) -> int | None:
    if v is None:
        return None
    if not isinstance(v, int) or isinstance(v, bool) or v < 1:
        raise ProjectError(f"{path.name}: {where} taps must be a whole number of 1 or more")
    return v


def _jobs(base: Path, jobs, path: Path) -> list[Job]:
    if not isinstance(jobs, list):
        raise ProjectError(f"{path.name}: jobs must be a list, as "
                           '[{"name": "Buy socks", "steps": "walk/buy.json", "taps": 4}]')
    out = []
    for job in jobs:
        if not isinstance(job, dict):
            raise ProjectError(f"{path.name}: each job must be an object with a name and a steps file")
        name = job.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ProjectError(f"{path.name}: a job has no name")
        name = name.strip()
        extra = sorted(set(job) - {"name", "steps", "taps"})
        if extra:
            raise ProjectError(f"{path.name}: job {name}: unknown field {', '.join(extra)}")
        steps_file = _file(base, job.get("steps"), f"job {name} steps", path)
        data = _json(steps_file, "steps file")
        steps = data.get("steps") if isinstance(data, dict) else data   # or a bare list, as the walkthrough takes
        if not isinstance(steps, list) or not steps:
            raise ProjectError(f"steps file {steps_file} has no steps list")
        for i, step in enumerate(steps, 1):
            if not isinstance(step, dict) or step.get("do") not in STEP_DOS:
                raise ProjectError(f"steps file {steps_file}: step {i} must do one of {', '.join(STEP_DOS)}")
        taps = _count(job.get("taps"), f"job {name}", path)
        if taps is None and isinstance(data, dict):
            taps = _count(data.get("taps"), f"steps file {steps_file.name}:", path)
        out.append(Job(name, steps_file, steps, taps))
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
    p.jobs = _jobs(base, data.get("jobs", []), path)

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
