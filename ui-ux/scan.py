"""The scan: the code search. No browser, no AI, standard library only.

Walks the project once. Hands each file to each scan check that reads that
kind of file (scan_file), then hands every file at once to each check that
reads the whole project (scan_project).
"""
from __future__ import annotations

from pathlib import Path

from uiux_core import NOT_MEASURED, Finding

SKIP_DIRS = {
    ".git", "node_modules", "dist", "build", "out", ".next", ".nuxt", "coverage",
    "vendor", "__pycache__", ".venv", "venv", ".cache",
}
MAX_BYTES = 10_000_000


def project_files(project: Path):
    for path in sorted(project.rglob("*")):
        rel = path.relative_to(project)
        if any(part in SKIP_DIRS for part in rel.parts[:-1]):
            continue
        if path.is_file():
            yield path, rel.as_posix()


def _read(path: Path) -> tuple[str, str]:
    """(text, why it could not be read)."""
    try:
        if path.stat().st_size > MAX_BYTES:
            return "", f"file too big to search (over {MAX_BYTES // 1_000_000} MB)"
        return path.read_text(encoding="utf-8", errors="replace"), ""
    except OSError as exc:
        return "", f"file could not be read ({exc.strerror or exc})"


def _call(check, fn, *args) -> tuple[list[Finding], bool]:
    """(findings, ran). A check that breaks is not measured, never a pass."""
    try:
        return list(fn(*args)), True
    except Exception as exc:
        return [Finding(check.line, NOT_MEASURED, {}, note=f"check {check.name} broke: {exc!r}")], False


def run_scans(project: Path, checks) -> list[Finding]:
    """checks: loaded checks with a scan part. Each gets a not measured, never a
    silent pass, when it reads no file at all."""
    findings: list[Finding] = []
    per_file, whole, given, broken = [], [], {}, set()
    for c in checks:
        m = c.module
        if hasattr(m, "scan_file"):
            files = getattr(m, "FILES", None)
            if not isinstance(files, (tuple, list)) or not files:
                findings.append(Finding(c.line, NOT_MEASURED, {},
                                        note="the check sets no FILES, so it reads no file"))
            else:
                per_file.append((c, tuple(f.lower() for f in files)))
        if hasattr(m, "scan_project"):
            whole.append(c)
        given[c.line] = 0

    everything = []
    for path, rel in project_files(project):
        wanted = [c for c, ends in per_file if path.suffix.lower() in ends and c.line not in broken]
        if not wanted and not whole:
            continue
        text, why = _read(path)
        if why:
            for c in wanted + whole:
                given[c.line] += 1
                findings.append(Finding(c.line, NOT_MEASURED, {"file": rel}, note=why))
            continue
        everything.append((rel, text))
        for c in wanted:
            given[c.line] += 1
            got, ran = _call(c, c.module.scan_file, rel, text)
            if not ran:
                broken.add(c.line)
            findings += got
    for c in whole:
        if everything:
            given[c.line] += 1
            findings += _call(c, c.module.scan_project, everything)[0]

    reads = {c.line for c, _ in per_file} | {c.line for c in whole}
    for line in sorted(reads, key=list(given).index):
        if not given[line]:
            findings.append(Finding(line, NOT_MEASURED, {}, note="no files to scan"))
    return findings
