"""Reference link check for a skill folder: every file the skill cites must exist, and every reference
should be cited.

Run: python -I check_refs.py [skill_dir]      (skill_dir defaults to this folder)

A citation is a relative markdown link target, `[text](path)`, read from the citing file's folder, or a
`references/...` path anywhere in the text, read from the skill folder. SKILL.md is read first; each cited
markdown file that exists is read too, so a reference may cite another.
Exit 1 if any cited file is missing. A file in references/ that nothing cites is flagged; it does not fail.
"""
import os
import re
import sys
from pathlib import Path

_LINK = re.compile(r"\]\(([^)\s]+)\)")
_REF = re.compile(r"(?<![\w/.-])references/[\w./-]*\w")


def cited(text):
    """The relative paths a text cites (anchors and URLs left out)."""
    paths = {m.group(1).split("#")[0] for m in _LINK.finditer(text)}
    paths |= {m.group(0) for m in _REF.finditer(text)}
    return {p for p in paths if p and not re.match(r"[a-z][a-z0-9+.-]*:|/", p, re.I)}


def check(skill_dir):
    """(missing, uncited): missing as 'citing file: path', uncited as paths under references/."""
    skill_dir = Path(skill_dir).resolve()
    missing, seen, todo = [], set(), [skill_dir / "SKILL.md"]
    while todo:
        src = todo.pop()
        for p in sorted(cited(src.read_text(encoding="utf-8"))):
            # a references/... path is from the skill folder; any other link is from the citing file's folder
            target = ((skill_dir if p.startswith("references/") else src.parent) / p).resolve()
            if not target.exists():
                # relpath, not relative_to: a cited file may sit outside the skill folder
                missing.append(f"{Path(os.path.relpath(src, skill_dir)).as_posix()}: {p}")
            elif target not in seen:
                seen.add(target)
                if target.suffix == ".md":
                    todo.append(target)
    refs = skill_dir / "references"
    uncited = sorted(f.relative_to(skill_dir).as_posix() for f in refs.rglob("*")
                     if f.is_file() and f.resolve() not in seen) if refs.is_dir() else []
    return missing, uncited


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    skill_dir = Path(argv[0]) if argv else Path(__file__).resolve().parent
    missing, uncited = check(skill_dir)
    for m in missing:
        print(f"MISSING  {m}")
    for u in uncited:
        print(f"uncited  {u}")
    print(f"{len(missing)} missing, {len(uncited)} uncited")
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())


