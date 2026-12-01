"""Check (and with --link, create) links from this plugin's skills/ into a target skills dir.

Run: python -I check_links.py [--link] [target_dir]
target_dir defaults to ~/.claude/skills. --skills defaults to this plugin's skills/ folder.
Exit 1 if any skill is missing or wrong after the run.
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path


def status(src, dst):
    """'ok' if dst resolves to src, 'missing' if dst does not exist at all, else 'wrong'."""
    if not os.path.lexists(dst):
        return "missing"
    return "ok" if os.path.realpath(dst) == os.path.realpath(src) else "wrong"


def make_link(src, dst):
    # Same idea as the existing handoff links: a directory link; junction is the Windows fallback.
    try:
        os.symlink(src, dst, target_is_directory=True)
    except OSError:
        if os.name != "nt":
            raise
        subprocess.run(["cmd", "/c", "mklink", "/J", str(dst), str(src)], check=True, capture_output=True)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("target", nargs="?", default=str(Path.home() / ".claude" / "skills"))
    ap.add_argument("--link", action="store_true", help="create the missing links")
    ap.add_argument("--skills", default=str(Path(__file__).resolve().parent.parent), help="folder of skill directories")
    args = ap.parse_args(argv)

    skills, target = Path(args.skills), Path(args.target)
    names = sorted(p.name for p in skills.iterdir() if (p / "SKILL.md").is_file())
    bad = 0
    for name in names:
        src, dst = skills / name, target / name
        s = status(src, dst)
        if s == "missing" and args.link:
            target.mkdir(parents=True, exist_ok=True)
            make_link(src.resolve(), dst)
            s = status(src, dst)
            print(f"{name}: linked" if s == "ok" else f"{name}: link FAILED")
        else:
            print(f"{name}: {s}")
        bad += s != "ok"
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())


