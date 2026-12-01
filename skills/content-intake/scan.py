"""Credential scan for what an intake saves or sends: signed media links, cookies, keys, tokens, IP addresses.

Run:  python -I scan.py <folder or file> [...]

Reads every text file under each folder (a file with a NUL byte in its first 8 KB is media and is skipped).
Prints one line per hit, "file:line  kind  first 4 chars... (length)", never the secret itself, then a total.
Exit 1 on any hit or a path that does not exist. Run it on an evidence folder that a fallback touched by hand,
and on a reply saved to a file, before either is filed or sent. The patterns are fetch.py's scan().
"""
import importlib.util
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAX_TEXT = 20_000_000  # an evidence text file is far smaller; a bigger one is a hit, never a silent skip
_spec = importlib.util.spec_from_file_location("intake_fetch", HERE / "fetch.py")
fetch = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fetch)


def scan_paths(paths):
    """[(file, line_no, kind, shown)] for every hit in the files under paths. A missing path raises."""
    hits = []
    for p in map(Path, paths):
        if not p.exists():
            raise FileNotFoundError(p)
        for f in sorted([p] if p.is_file() else (x for x in p.rglob("*") if x.is_file())):
            if f.stat().st_size > MAX_TEXT and read_text(f, head_only=True) is not None:
                hits.append((str(f), 0, f"text file over {MAX_TEXT // 1_000_000} MB, not scanned", "check it by hand"))
                continue
            text = read_text(f)
            if text is not None:
                hits += [(str(f), n, kind, shown) for n, kind, shown in fetch.scan(text)]
    return hits


def read_text(f, head_only=False):
    """The file's text (only its first 8 KB with head_only), or None for media. Windows PowerShell 5.1 saves
    text as UTF-16, which is full of NUL bytes, so UTF-16 is read as text, not skipped. Media is told apart by
    its first 8 KB; scan_paths never reads a file over MAX_TEXT whole."""
    with open(f, "rb") as fh:
        head = fh.read(8192)
    enc = "utf-16" if head[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8"
    if enc == "utf-8" and b"\0" in head:
        # UTF-16 with no BOM: mostly-ASCII text is about half NULs, every one at an odd place (little-endian);
        # media has a few NULs anywhere
        if head.count(0) * 3 >= len(head) and all(i % 2 for i, b in enumerate(head) if b == 0) \
                and len(head) % 2 == 0:
            enc = "utf-16-le"
        else:
            return None
    return (head if head_only else Path(f).read_bytes()).decode(enc, errors="replace")


def format_hit(hit):
    f, n, kind, shown = hit
    return f"{f}:{n}  {kind}  {shown}"


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if not argv:
        print(__doc__.split("\n\n")[1])
        return 1
    try:
        hits = scan_paths(argv)
    except FileNotFoundError as e:
        print(f"no such path: {e}")
        return 1
    for h in hits:
        print(format_hit(h))
    print(f"{len(hits)} hits")
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())


