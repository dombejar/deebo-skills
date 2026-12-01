"""Check machine profiles: the secret lint, the shape lint, and each profile's live check.

Profiles live in an HQ checkout (default `$HQ_ROOT/machines`, or a cwd walk-up to an HQ checkout).
This plugin does not ship those profiles.

Run:
    python -I machines/check.py lint [paths...]           # shape + index + no secrets; exit 1 on any problem
    python -I machines/check.py live [names...]           # run live checks; exit 1 unless all pass
    python -I machines/check.py live [names...] --record  # also write the result into each profile

lint scans every profile and README.md in machines/, plus any extra files or folders you name.
live runs only read-only commands, written in each profile's live-check block. --record edits the
profile's "Last check:" line (and "Last pass:" on a pass), so use it only in an HQ session.
"""
import argparse
import os
import concurrent.futures
import datetime
import re
import shlex
import subprocess
import sys
from pathlib import Path

def _load_hq_paths():
    import importlib.util
    here = Path(__file__).resolve().parent
    for folder in (here, *here.parents):
        cand = folder / "hq_paths.py"
        if cand.is_file():
            spec = importlib.util.spec_from_file_location("hq_paths", cand)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    raise ImportError("hq_paths.py is missing; keep it in the plugin skills/ folder, or copy it beside this script")


hq_paths = _load_hq_paths()

def default_root():
    return hq_paths.hq_subdir("machines")
RUNNER = subprocess.run
TIMEOUT = 60

SECTIONS = ["In one paragraph", "What it is", "Owner and admin", "How to reach it", "Role",
            "Tools", "Local models", "Data", "Live check"]

_IPV4 = re.compile(r"(?<![\d.])(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})(?!\.?\d)")
# Starts after any non-hex character, so "ip:fd7a::1" is still caught.
_IPV6_CANDIDATE = re.compile(r"(?<![0-9A-Fa-f:])[0-9A-Fa-f:]{6,}(?![\w:])")
_PATTERNS = [
    ("private key", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY")),
    ("token", re.compile(
        r"\bgh[pousr]_[A-Za-z0-9]{30,}"
        r"|\bgithub_pat_[A-Za-z0-9_]{20,}"
        r"|\bsk-[A-Za-z0-9_\-]{20,}"
        r"|\bAKIA[0-9A-Z]{16}\b"
        r"|\bxox[abprs]-[A-Za-z0-9\-]{10,}"
        r"|\btskey-[A-Za-z0-9\-]{10,}"
        r"|\bAIza[0-9A-Za-z_\-]{35}"
        r"|\bglpat-[A-Za-z0-9_\-]{20,}"
        r"|\bnpm_[A-Za-z0-9]{36}"
        r"|\bhf_[A-Za-z0-9]{30,}"
        r"|\beyJ[A-Za-z0-9_\-]{8,}\.eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{6,}"
        r"|\bBearer\s+[A-Za-z0-9._\-]{20,}")),
    ("password", re.compile(r"(?i)\b(?:password|passwd)\s*[:=]\s*\S")),
]


def shown(s):
    """A safe stand-in for a finding: never the secret itself."""
    return "%s... (%d chars)" % (s[:4], len(s))


def _is_ipv6(tok):
    if ":" not in tok:
        return False
    groups = tok.split(":")
    if any(len(g) > 4 for g in groups):
        return False
    filled = [g for g in groups if g]
    if "::" in tok:
        return len(filled) >= 2 and ":::" not in tok
    return len(groups) >= 6 and len(filled) == len(groups)


def find_secrets(text):
    """Return [(line_no, kind, shown)] for IP addresses, private keys, tokens and password values."""
    found = []
    for n, line in enumerate(text.splitlines(), 1):
        for m in _IPV4.finditer(line):
            if all(int(g) <= 255 for g in m.groups()):
                found.append((n, "IPv4 address", shown(m.group(0))))
                break
        for m in _IPV6_CANDIDATE.finditer(line):
            if _is_ipv6(m.group(0)):
                found.append((n, "IPv6 address", shown(m.group(0))))
                break
        for kind, rx in _PATTERNS:
            m = rx.search(line)
            if m:
                found.append((n, kind, shown(m.group(0))))
    return found


_EMAIL = re.compile(r"(?<![\w.%+-])[\w.%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}(?![\w-])")


def find_emails(text):
    """Return [(line_no, email)] for each email address. Plugin ids like ponytail@ponytail have
    no dotted domain, so they are not emails."""
    return [(n, m.group(0)) for n, line in enumerate(text.splitlines(), 1) for m in _EMAIL.finditer(line)]


def parse_live_check(text):
    """The live-check block as {"runs": [cmd...], "expects": [[alt...]...], "infos": [[alt...]...]},
    or None if absent. An expect that is missing fails the check; an info that is missing is only noted."""
    m = LIVE_CHECK_BLOCK.search(text)
    return parse_block(m.group(1)) if m else None


LIVE_CHECK_BLOCK = re.compile(r"^```live-check[ \t]*\n(.*?)^```", re.M | re.S)


def parse_block(body):
    """One live-check block's body (the lines inside the fence), parsed as for parse_live_check."""
    lc = {"runs": [], "expects": [], "infos": []}
    for line in body.splitlines():
        key, _, val = line.partition(":")
        key, val = key.strip(), val.strip()
        if key == "run" and val:
            lc["runs"].append(val)
        elif key in ("expect", "info") and val:
            lc[key + "s"].append([a.strip() for a in val.split("||") if a.strip()])
    return lc


def tables(text):
    """Yield (header_cells, [row_cells...]) for each markdown table."""
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        if lines[i].startswith("|") and (i == 0 or not lines[i - 1].startswith("|")):
            block = []
            while i < len(lines) and lines[i].startswith("|"):
                block.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            if len(block) >= 2:
                yield block[0], block[2:]
        else:
            i += 1


CHECKED_OK = re.compile(r"^(\d{4}-\d{2}-\d{2}|not checked|on record)", re.I)


def profile_problems(name, text):
    """Shape problems in one profile, as plain sentences."""
    probs = shape_problems(name, text, SECTIONS, ["Data", "Last check", "Last pass"])
    lc = parse_live_check(text)
    if not lc or not lc["runs"]:
        probs.append("%s: no live-check block with a run: line" % name)
    return probs


def shape_problems(name, text, sections, labels):
    """The shape both kinds of profile share: each '## section', each 'Label: value' line, and a date,
    'not checked' or 'on record' in every Checked column."""
    probs = []
    for s in sections:
        if not re.search(r"^## %s[ \t]*$" % re.escape(s), text, re.M):
            probs.append("%s: no '## %s' section" % (name, s))
    for label in labels:
        if not re.search(r"^%s: \S" % label, text, re.M):
            probs.append("%s: no '%s:' line" % (name, label))
    for header, rows in tables(text):
        if header and header[-1] == "Checked":
            for row in rows:
                if not CHECKED_OK.match(row[-1]):
                    probs.append("%s: fact '%s' has no date, 'not checked' or 'on record' in Checked"
                                 % (name, row[0]))
    return probs


def index_problems(index_text, profile_names):
    """Every profile is linked from the index, and every local .md link in it exists."""
    links = [l for l in re.findall(r"\]\(([^)\s]+\.md)\)", index_text) if "/" not in l]
    probs = ["%s is not linked from README.md" % n for n in profile_names if n not in links]
    probs += ["README.md links %s, which does not exist" % l for l in links if l not in profile_names]
    return probs


def _ssh_failure(stderr):
    """Classify an ssh exit 255 without echoing its text (which can hold an address)."""
    e = (stderr or "").lower()
    if "permission denied" in e:
        return "refused", "key refused"
    if "timed out" in e:
        return "offline", "connection timed out"
    if "could not resolve" in e or "no such host" in e:
        return "offline", "name not resolved"
    if "connection refused" in e:
        return "offline", "connection refused"
    if "no route" in e or "unreachable" in e:
        return "offline", "no route to host"
    return "offline", "ssh could not connect"


def _seen(alt, out):
    """True if alt appears in out as a whole token: not glued to a letter, digit, dot, dash or slash.
    So "dom" does not match "dominicbejar" or "/home/dom", and "/git" does not match "/usr/bin/git"."""
    edge = r"[\w./\\-]"
    return re.search(r"(?<!%s)%s(?!%s)" % (edge, re.escape(alt), edge), out, re.I) is not None


def _missing(groups, out):
    return [" || ".join(alts) for alts in groups if not any(_seen(a, out) for a in alts)]


def run_live(lc, runner=None, timeout=None):
    """Run a parsed live check. Returns (status, detail); status is pass, fail, offline or refused."""
    runner = runner or RUNNER
    timeout = timeout or TIMEOUT
    outputs, errors = [], []
    for cmd in lc["runs"]:
        try:
            argv = shlex.split(cmd)
        except ValueError as e:
            return "fail", "bad run: line (%s)" % e
        if not argv:
            return "fail", "bad run: line (empty)"
        prog = Path(argv[0]).stem.lower()
        try:
            r = runner(argv, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       timeout=timeout)
        except subprocess.TimeoutExpired:
            if prog == "ssh":
                return "offline", "no answer in %ds" % timeout
            return "fail", "no answer in %ds from %s" % (timeout, argv[0])
        except FileNotFoundError:
            return "fail", "%s not found on this machine" % argv[0]
        # ssh exits 255 on its own errors. Output on stdout means it got in, so the 255 is the remote's.
        if r.returncode == 255 and prog == "ssh" and not (r.stdout or "").strip():
            return _ssh_failure(r.stderr)
        if r.returncode != 0:
            errors.append("exit %d from %s" % (r.returncode, argv[0]))
        outputs.append(r.stdout or "")
    out = "\n".join(outputs)
    missing = _missing(lc["expects"], out)
    if missing:
        errors.append("missing: " + "; ".join(missing))
    if errors:
        return "fail", ", ".join(errors)
    unseen = _missing(lc.get("infos", []), out)
    return "pass", ("note: not seen: " + "; ".join(unseen)) if unseen else ""


def record(text, status, detail, today):
    """Write the result into the profile's Last check line, and Last pass on a pass."""
    line = "Last check: %s %s%s" % (today, status, " (%s)" % detail if detail else "")
    text = re.sub(r"^Last check: .*$", lambda m: line, text, count=1, flags=re.M)
    if status == "pass":
        text = re.sub(r"^Last pass: .*$", lambda m: "Last pass: %s" % today, text, count=1, flags=re.M)
    return text


def read_text(p):
    raw = Path(p).read_bytes().decode("utf-8", errors="replace")
    return raw.replace("\r\n", "\n"), "\r\n" in raw


def write_text(p, text, crlf):
    Path(p).write_bytes((text.replace("\n", "\r\n") if crlf else text).encode("utf-8"))


def list_profiles(root):
    return sorted(p for p in Path(root).glob("*.md") if p.name != "README.md")


def scan_files(paths, probs):
    for p in paths:
        p = Path(p)
        if p.is_dir():
            for f in sorted(p.rglob("*")):
                if f.is_file() and ".git" not in f.parts and "__pycache__" not in f.parts:
                    yield f
        elif p.is_file():
            yield p
        else:
            probs.append("%s does not exist, so it was not scanned" % p)


def secret_problems(files, probs):
    """Scan files (and folders) for secrets, appending to probs. Returns how many files were scanned."""
    scanned = 0
    for f in scan_files(files, probs):
        scanned += 1
        for n, kind, found in find_secrets(read_text(f)[0]):
            probs.append("%s:%d: %s %s" % (f, n, kind, found))
    return scanned


def finish_lint(probs, n_profiles, scanned):
    """Print the problems and the summary line; return the exit code."""
    for pr in probs:
        print(pr)
    if probs:
        print("lint: %d problem(s)" % len(probs))
        return 1
    print("lint: clean (%d profiles, %d files scanned for secrets)" % (n_profiles, scanned))
    return 0


def pick_profiles(root, names):
    """(paths, unknown): the named profiles, or all of them; unknown lists names with no profile."""
    root = Path(root)
    if not names:
        return list_profiles(root), []
    paths = [root / ("%s.md" % n) for n in names]
    return paths, [p.stem for p in paths if not p.exists() or p.name.lower() == "readme.md"]


def build_parser(description, root=None):
    """The lint and live command line both checkers share."""
    ap = argparse.ArgumentParser(description=description)
    sub = ap.add_subparsers(dest="cmd", required=True)
    lint = sub.add_parser("lint", help="shape, index, email and secret lint")
    lint.add_argument("--root", default=None if root is None else str(root),
                      help="profiles folder; default: $HQ_ROOT/machines (or /accounts) from an HQ checkout")
    lint.add_argument("paths", nargs="*", help="extra files or folders to scan for secrets")
    live = sub.add_parser("live", help="run live checks")
    live.add_argument("--root", default=None if root is None else str(root),
                      help="profiles folder; default: $HQ_ROOT/machines (or /accounts) from an HQ checkout")
    live.add_argument("--record", action="store_true", help="write results into the profiles")
    live.add_argument("--today", default=datetime.date.today().isoformat())
    live.add_argument("names", nargs="*", help="profile names (file names without .md); default all")
    return ap


def cmd_lint(root, extra):
    root = Path(root) if root else default_root()
    probs = []
    profiles = list_profiles(root)
    for p in profiles:
        probs += profile_problems(p.name, read_text(p)[0])
    index = root / "README.md"
    if index.exists():
        probs += index_problems(read_text(index)[0], [p.name for p in profiles])
    else:
        probs.append("no README.md index in %s" % root)
    own = profiles + ([index] if index.exists() else [])
    # Login emails belong in accounts/ only (HQ #39). Extra paths are scanned for secrets, not emails.
    for f in own:
        for n, e in find_emails(read_text(f)[0]):
            probs.append("%s:%d: email address %s" % (f, n, shown(e)))
    scanned = secret_problems(own + list(extra), probs)
    return finish_lint(probs, len(profiles), scanned)


def cmd_live(root, names, do_record, today):
    root = Path(root) if root else default_root()
    paths, unknown = pick_profiles(root, names)
    if unknown:
        print("no profile for: %s" % ", ".join(unknown))
        return 2
    texts = [read_text(p) for p in paths]

    def one(text):
        lc = parse_live_check(text)
        if not lc or not lc["runs"]:
            return "fail", "no live-check block"
        return run_live(lc)

    # Machines are checked side by side, so offline ones don't add their timeouts up.
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(one, [t for t, _ in texts]))
    ok = True
    for p, (text, crlf), (status, detail) in zip(paths, texts, results):
        ok = ok and status == "pass"
        print("%s: %s%s" % (p.stem, status, " (%s)" % detail if detail else ""))
        if do_record:
            write_text(p, record(text, status, detail, today), crlf)
    return 0 if ok else 1


def main(argv=None):
    a = build_parser(__doc__.splitlines()[0]).parse_args(argv)
    try:
        if a.cmd == "lint":
            return cmd_lint(a.root, a.paths)
        return cmd_live(a.root, a.names, a.record, a.today)
    except hq_paths.HQPathError as err:
        raise SystemExit("check.py: %s" % err)


if __name__ == "__main__":
    sys.exit(main())


