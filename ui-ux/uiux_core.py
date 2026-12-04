"""The parts every check shares: results, the finding, the line list, the checks.

Standard library only. Never imports Playwright: the scan runs on a machine
with no browser. The probe's page code lives in probe.py.
"""
from __future__ import annotations

import importlib.util
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
LINES = HERE / "lines.jsonl"
CHECKS_DIR = HERE / "checks"

PASS, NEAR, NOT_MEASURED, FAIL = "pass", "near", "not measured", "fail"
# Worst last: a line takes the worst result of its findings.
ORDER = (PASS, NEAR, NOT_MEASURED, FAIL)

KNOWN_APPS = ("phone", "desk")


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
        head = f"{self.line} {self.result}: {self.part_text()}"
        if self.result == NOT_MEASURED:
            return f"{head}: {self.note}"
        return f"{head}: {self.value} (limit: {self.limit})"

    def as_dict(self) -> dict:
        return asdict(self)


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
    name: str      # the file name in checks/, and the line's "check" field
    line: str      # the line it holds, such as "I2"
    kind: str      # "scan" or "probe"
    fits: str      # the line's fit: All, Phone or Desk
    module: object

    def applies_to(self, app: str) -> bool:
        return self.fits == "All" or self.fits.lower() == app


class CheckError(Exception):
    pass


def _load_module(path: Path):
    spec = importlib.util.spec_from_file_location(f"uiux_check_{path.stem}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def find_checks(lines: dict[str, dict] | None = None) -> list[Check]:
    """Every file in checks/ is one check. No list to edit: drop a file in.

    A check file sets LINE and defines scan_file(path, text) (a scan) or
    measure(page) (a probe). Its line must name it in its "check" field.
    """
    lines = load_lines() if lines is None else lines
    checks = []
    for path in sorted(CHECKS_DIR.glob("*.py")):
        if path.name.startswith("_"):
            continue
        try:
            mod = _load_module(path)
        except Exception as exc:
            raise CheckError(f"checks/{path.name} does not load: {exc!r}") from exc
        name = path.stem
        line_id = getattr(mod, "LINE", None)
        rec = lines.get(line_id)
        if rec is None:
            raise CheckError(f"checks/{path.name}: LINE {line_id!r} is not in lines.jsonl")
        if rec.get("check") != name:
            raise CheckError(
                f"checks/{path.name}: line {line_id} names check {rec.get('check')!r}, not {name!r}"
            )
        if hasattr(mod, "scan_file"):
            kind = "scan"
        elif hasattr(mod, "measure"):
            kind = "probe"
        else:
            raise CheckError(f"checks/{path.name}: defines neither scan_file nor measure")
        if kind.capitalize() not in rec["kinds"]:
            raise CheckError(f"checks/{path.name}: line {line_id} is not a {kind.capitalize()} line")
        checks.append(Check(name, line_id, kind, rec["fits"], mod))
    return checks


def line_results(findings: list[Finding], asked: list[str]) -> dict[str, str]:
    """Each asked line's result: the worst of its findings, or pass with none."""
    out = {lid: PASS for lid in asked}
    for f in findings:
        if ORDER.index(f.result) > ORDER.index(out.get(f.line, PASS)):
            out[f.line] = f.result
    return out


def feel_line(results: dict[str, str], incomplete: bool = False) -> str:
    """The one summary line for a builder's report (line T6).

    incomplete: a page failed to load, or a part was asked with no line to
    measure. Then the head is never pass.
    """
    by = {r: [lid for lid, res in results.items() if res == r] for r in ORDER}
    if by[FAIL]:
        head = FAIL
    elif by[NOT_MEASURED] or incomplete:
        head = NOT_MEASURED
    elif by[NEAR]:
        head = NEAR
    else:
        head = PASS
    fail = f"fail {len(by[FAIL])}" + (f" ({', '.join(by[FAIL])})" if by[FAIL] else "")
    return f"Feel: {head} | {fail} | near {len(by[NEAR])} | not measured {len(by[NOT_MEASURED])}"
