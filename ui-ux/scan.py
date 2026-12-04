"""The scan: the code search. No browser, no AI, standard library only.

Walks the project once and hands each file to each scan check that reads
that kind of file.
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


def run_scans(project: Path, checks) -> list[Finding]:
    findings: list[Finding] = []
    broken: set[str] = set()
    for path, rel in project_files(project):
        wanted = [c for c in checks if path.suffix.lower() in c.module.FILES and c.line not in broken]
        if not wanted:
            continue
        why = ""
        try:
            if path.stat().st_size > MAX_BYTES:
                why = f"file too big to search (over {MAX_BYTES // 1_000_000} MB)"
            else:
                text = path.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            why = f"file could not be read ({exc.strerror or exc})"
        if why:
            # A file the scan could not search is never a pass.
            findings += [Finding(c.line, NOT_MEASURED, {"file": rel}, note=why) for c in wanted]
            continue
        for c in wanted:
            try:
                findings.extend(c.module.scan_file(rel, text))
            except Exception as exc:  # a broken check is not measured, never a pass
                broken.add(c.line)
                findings.append(Finding(c.line, NOT_MEASURED, {"file": rel},
                                        note=f"check {c.name} broke: {exc!r}"))
    return findings
