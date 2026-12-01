"""Point Hermes at this content-intake skill, or take the link away again (--undo).

Optional. Set HERMES_HOME (or HERMES_ROOT) to the Hermes install; default is the usual local Hermes folder.
    python -I hermes_link.py            # link
    python -I hermes_link.py --undo     # unlink
    python -I hermes_link.py --check    # report only; exit 1 if a link is not right

Profiles linked: default (Dom's main Discord seat, home of the old content-source-intake) and
personalfinance (it had its own drifted copy, so money drops land there). The other profiles never
had an intake skill and are scoped seats, so they get no link.

No `hermes curator lock`: Hermes walks skill folders without following links, so it cannot find a
linked skill to lock (and its skill_manage tool cannot find one to patch either).
The undo only removes a link that points at this folder; it never deletes a real folder.
"""
import argparse
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from check_links import make_link, status  # noqa: E402

NAME = "content-intake"
PROFILES = {"default": "skills", "personalfinance": "profiles/personalfinance/skills"}


def link(src, dst):
    """'linked', 'ok' (already right) or 'wrong' (something else is there; left alone)."""
    s = status(src, dst)
    if s == "missing":
        if not Path(dst).parent.is_dir():  # never make Hermes folders; a wrong --home stops here
            return "no Hermes skills folder"
        make_link(src, dst)
        return "linked" if status(src, dst) == "ok" else "wrong"
    return s


def unlink(src, dst):
    """'removed', 'missing' or 'wrong' (not our link; left alone)."""
    s = status(src, dst)
    if s != "ok":
        return s
    if Path(dst).resolve() == Path(dst).parent.resolve() / Path(dst).name:  # a real folder, not a link
        return "wrong"
    # A directory symlink is not a directory to rmdir on Linux; a Windows junction is.
    if Path(dst).is_symlink():
        os.unlink(dst)
    else:
        os.rmdir(dst)  # removes a junction or empty dir, never a populated real folder
    return "removed"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--undo", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--home", default=os.environ.get("HERMES_HOME") or os.environ.get("HERMES_ROOT")
                    or str(Path(os.environ.get("LOCALAPPDATA", Path.home())) / "hermes"))
    ap.add_argument("--src", help="the skill folder to link (default: this one)")
    a = ap.parse_args(argv)
    if not a.src and not (a.undo or a.check) and (HERE.parent.parent / ".git").is_file():
        print("refused: this copy is in a git worktree, so the link would die with it. "
              "Run from this skill's main checkout, or pass --src.")
        return 1
    src, bad = Path(a.src or HERE).resolve(), 0
    print(f"skill: {src}")
    if a.undo:
        do, good = unlink, ("removed", "missing")
    elif a.check:
        do, good = status, ("ok",)
    else:
        do, good = link, ("ok", "linked")
    for profile, rel in PROFILES.items():
        dst = Path(a.home) / rel / NAME
        s = do(src, dst)
        print(f"{profile}: {dst} -> {s}" + (" (something else is there; left alone)" if s == "wrong" else ""))
        bad += s not in good
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())


