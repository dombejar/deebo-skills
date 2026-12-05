"""The parts every check shares: results, the finding, the line list, the checks.

Standard library only. Never imports Playwright: the scan runs on a machine
with no browser. The probe's page code lives in probe.py.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
LINES = HERE / "lines.jsonl"
CHECKS_DIR = HERE / "checks"

PASS, NEAR, WARN, NOT_MEASURED, FAIL = "pass", "near", "warn", "not measured", "fail"
# Worst last: a line takes the worst result of its findings. A warn is a fail
# that a project's file moved to warn: it is shown, and it does not block.
ORDER = (PASS, NEAR, WARN, NOT_MEASURED, FAIL)
# The words a check may give. Only the project file moves a line to warn.
CHECK_RESULTS = (PASS, NEAR, NOT_MEASURED, FAIL)

KNOWN_APPS = ("phone", "desk")
PARTS = ("scan", "probe")


@dataclass
class Finding:
    """One result on one part.

    part: for the scan {"file": <path in the project>, "line": <n>};
    for the probe {"page": <page>, "element": <element>}. The place lets a
    later step tell a fault in a changed part from an older one.
    """

    line: str
    result: str
    part: dict = field(default_factory=dict)
    value: str = ""
    limit: str = ""
    note: str = ""

    def part_text(self) -> str:
        p = self.part
        if "file" in p:
            return f"{p['file']}:{p['line']}" if p.get("line") else p["file"]
        if "element" in p:
            return f"{p['element']} on {p.get('page', '')}"
        return p.get("page", "")

    def text(self) -> str:
        where = self.part_text()
        head = f"{self.line} {self.result}" + (f": {where}" if where else "")
        if self.result == NOT_MEASURED:
            return f"{head}: {self.note}"
        return f"{head}: {self.value} (limit: {self.limit})"

    def as_dict(self) -> dict:
        return asdict(self)


class NoScale(BaseException):
    """A check asked for a scale the project's design file does not give.

    A BaseException, so a check's own `except Exception` cannot swallow it
    and pass a line that was never measured.
    """


# The project file in use, set by check.py before any check runs. None: no project file.
_PROJECT = None


def use_project(project) -> None:
    global _PROJECT
    _PROJECT = project


def jobs():
    """The project's main jobs (project.Job), for line A14; None with no project file."""
    if _PROJECT is None:
        return None
    return list(getattr(_PROJECT, "jobs", []) or [])


def scale(name: str) -> list[float]:
    """The steps of one scale from the project's design file, such as scale("space").

    A check that needs a scale calls this. With no design file, or no such
    scale in it, the check's line is "not measured: no scale".
    """
    if _PROJECT is None:
        raise NoScale(f'no scale "{name}": no project file, so no design file')
    if _PROJECT.design_file is None:
        raise NoScale(f'no scale "{name}": the project file names no design file')
    if name not in _PROJECT.scales:
        raise NoScale(f'no scale "{name}" in {_PROJECT.design_file.name}')
    return list(_PROJECT.scales[name])


def design() -> dict:
    """The project's design file, as JSON: its scales and any named colors and shadows.

    A check whose values must come from the design file calls this. With no
    design file, the check's line is "not measured", as with scale().
    """
    if _PROJECT is None:
        raise NoScale("no design file: no project file")
    if _PROJECT.design_file is None:
        raise NoScale("no design file: the project file names none")
    try:
        data = json.loads(_PROJECT.design_file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise NoScale(f"the design file {_PROJECT.design_file.name} cannot be read: {exc}") from None
    return data if isinstance(data, dict) else {}


def design_path():
    """The design file's path, or None. The scan never reads the design file as code."""
    return None if _PROJECT is None else _PROJECT.design_file


def safe_to_tap() -> list[str]:
    """The controls the project file says a probe may tap though they look risky."""
    return list(getattr(_PROJECT, "safe_to_tap", []) or [])


def judge(value: float, limit: float, near: float, higher_is_better: bool = True) -> str:
    """Pass at or past the limit; near when short of it by at most `near`; else fail."""
    short = (limit - value) if higher_is_better else (value - limit)
    if short <= 0:
        return PASS
    if short <= near:
        return NEAR
    return FAIL


def number(v: float) -> str:
    """30.0 -> "30", 43.5 -> "43.5"."""
    return f"{round(v, 1):g}"


def load_lines(path: Path = LINES) -> dict[str, dict]:
    out = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        if raw.strip():
            rec = json.loads(raw)
            out[rec["id"]] = rec
    return out


@dataclass
class Check:
    """One file in checks/, named by its line: checks/i2.py holds line I2.

    The file may define, in any mix:
      FILES and scan_file(path, text)  a scan, run on each file with an ending in FILES
      scan_project(files)              a scan, run once with every (path, text) of the project
      measure(page, run)               a probe, run on a fresh Playwright page per page
    """

    name: str
    line: str
    kinds: tuple       # the line's kinds that a check holds: "scan", "probe"
    fits: str          # All, Phone or Desk
    path: Path
    module: object = None
    error: str = ""

    def applies_to(self, app: str) -> bool:
        return self.fits == "All" or self.fits.lower() == app

    def load(self) -> bool:
        """Runs the file once. A file that does not load is kept, with the reason."""
        if self.module is None and not self.error:
            name, mod = f"uiux_check_{self.name}", None
            try:
                spec = importlib.util.spec_from_file_location(name, self.path)
                mod = importlib.util.module_from_spec(spec)
                # A dataclass looks its module up here while the file runs.
                sys.modules[spec.name] = mod
                spec.loader.exec_module(mod)
                self.module = mod
            except BaseException as exc:  # a broken check must not stop the run
                if isinstance(exc, KeyboardInterrupt):
                    raise
                if mod is not None and sys.modules.get(name) is mod:
                    del sys.modules[name]
                self.error = f"checks/{self.path.name} does not load: {exc!r}"
        return self.module is not None

    def parts(self) -> list[str]:
        """The parts the file holds. Load it first."""
        m = self.module
        out = []
        if m is not None and (hasattr(m, "scan_file") or hasattr(m, "scan_project")):
            out.append("scan")
        if m is not None and hasattr(m, "measure"):
            out.append("probe")
        return out


def _bad_finding(check: Check, f) -> str:
    """Why a check's finding cannot be taken, or ""."""
    if not isinstance(f, Finding):
        return f"something that is not a Finding ({type(f).__name__})"
    if f.result not in CHECK_RESULTS:
        return f"the result word {f.result!r}, not one of {', '.join(CHECK_RESULTS)}"
    if f.line != check.line:
        return f"a finding for line {f.line!r}, not {check.line}"
    if not isinstance(f.part, dict):
        return f"a part that is not a dict ({type(f.part).__name__})"
    for key, v in f.part.items():
        if not isinstance(key, str) or not _plain(v):
            return f"a part with a {type(v).__name__} under {key!r}, not text or a number"
    for name in ("value", "limit", "note"):
        if not _plain(getattr(f, name)) or getattr(f, name) is None:
            return f"a {name} that is not text or a number ({type(getattr(f, name)).__name__})"
    return ""


def _plain(v) -> bool:
    """Text or a number: what the output and --json can print."""
    return v is None or (isinstance(v, (str, int, float)) and not isinstance(v, bool))


def collect(check: Check, produce) -> tuple[list[Finding], bool]:
    """Runs a check's entry and takes its findings one by one: (findings, ran).

    The findings given before an error are kept, so a fail stays a fail. An
    error, or a finding that cannot be taken, adds one "not measured" with the
    reason and stops that call. The other checks still run.
    """
    out: list[Finding] = []
    try:
        for f in produce():
            why = _bad_finding(check, f)
            if why:
                out.append(Finding(check.line, NOT_MEASURED, {}, note=f"check {check.name} gave {why}"))
                return out, False
            out.append(f)
    except NoScale as exc:
        out.append(Finding(check.line, NOT_MEASURED, {}, note=str(exc)))
        return out, False
    except BaseException as exc:  # even sys.exit() in a check must not stop the run
        if isinstance(exc, KeyboardInterrupt):
            raise
        out.append(Finding(check.line, NOT_MEASURED, {}, note=f"check {check.name} broke: {exc!r}"))
        return out, False
    return out, True


def find_checks(lines: dict[str, dict], checks_dir: Path = CHECKS_DIR) -> tuple[list[Check], list[str]]:
    """Every file in checks/ whose name a line holds in its "check" field.

    No list to edit: drop a file in. Returns the checks in the list's own
    order, and one note for each file no line names. Nothing is loaded here.
    """
    by_name = {rec["check"]: rec for rec in lines.values() if rec.get("check")}
    checks, orphans = [], []
    for path in sorted(checks_dir.glob("*.py")):
        if path.name.startswith("_"):
            continue
        rec = by_name.get(path.stem)
        if rec is None:
            orphans.append(f"left out: checks/{path.name}: no line names it in its check field")
            continue
        kinds = tuple(p for p in PARTS if p.capitalize() in rec["kinds"])
        checks.append(Check(path.stem, rec["id"], kinds, rec["fits"], path))
    order = {lid: i for i, lid in enumerate(lines)}
    checks.sort(key=lambda c: order[c.line])
    return checks, orphans


def line_results(findings: list[Finding], asked: list[str]) -> dict[str, str]:
    """Each asked line's result: the worst of its findings, or pass with none."""
    out = {lid: PASS for lid in asked}
    for f in findings:
        if ORDER.index(f.result) > ORDER.index(out.get(f.line, PASS)):
            out[f.line] = f.result
    return out


def feel_line(results: dict[str, str], scan: bool, probe: bool, project: str = "no project file") -> str:
    """The one summary line for a builder's report (line T6). Split it on ' | '.

    project: "no project file", or which lines the project changed, such as
    "changed J2 to warn" or "changed none".
    """
    by = {r: [lid for lid, res in results.items() if res == r] for r in ORDER}
    head = next((r for r in reversed(ORDER) if by[r]), PASS)

    def counted(word):
        ids = by[word]
        return f"{word} {len(ids)}" + (f" ({', '.join(ids)})" if ids else "")

    return " | ".join([
        f"Feel: {head}", f"scan {'yes' if scan else 'no'}", f"probe {'yes' if probe else 'no'}",
        counted(FAIL), f"near {len(by[NEAR])}", f"not measured {len(by[NOT_MEASURED])}",
        counted(WARN), project,
    ])
