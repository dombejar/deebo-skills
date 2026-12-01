"""Check account profiles: the secret, id and email lint, the shape lint, and each profile's live check.

Profiles live in an HQ checkout (default `$HQ_ROOT/accounts`, or a cwd walk-up to an HQ checkout).
This plugin does not ship those profiles.

Run:
    python -I check.py lint [paths...]           # shape + index + no secrets; exit 1 on any problem
    python -I check.py live [names...]           # run live checks; exit 1 unless all pass
    python -I check.py live [names...] --record  # also write the result into each profile
    python -I check.py signin                    # the stored sign-in's plan and tier (a run: line)

It builds on machines/check.py (its secret lint, whole-word matching, Last check: writing and command line).
A live check runs only `auth status` and `signin`, which read the sign-in and send no prompt.
"""
import importlib.util
import json
import os
import re
import shutil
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

SKILL_DIR = Path(__file__).resolve().parent


def default_root():
    return hq_paths.hq_subdir("accounts")


def _load_machines_check():
    path = SKILL_DIR / "machines" / "check.py"
    spec = importlib.util.spec_from_file_location("machines_check", path)
    mod = importlib.util.module_from_spec(spec)
    was, sys.dont_write_bytecode = sys.dont_write_bytecode, True  # leave no __pycache__ in machines/
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.dont_write_bytecode = was
    return mod


machines_check = _load_machines_check()

SECTIONS = ["In one paragraph", "Who it is", "Workspaces", "Where it's signed in", "Shared setup",
            "Per account", "Training", "Data", "Live check"]
LABELS = ["Data", "Training", "Last check", "Last pass"]


def parse_live_checks(text):
    """Every live-check block, in order, as {"name", "runs", "expects", "infos", "env"}.
    A block may carry name: (shown in results) and env: NAME=value lines (set for its runs only)."""
    blocks = []
    for i, m in enumerate(machines_check.LIVE_CHECK_BLOCK.finditer(text), 1):
        lc = machines_check.parse_block(m.group(1))
        lc["name"], lc["env"] = "check %d" % i, {}
        for line in m.group(1).splitlines():
            key, _, val = line.partition(":")
            key, val = key.strip(), val.strip()
            if key == "name" and val:
                lc["name"] = val
            elif key == "env" and "=" in val:
                k, _, v = val.partition("=")
                lc["env"][k.strip()] = v.strip()
        blocks.append(lc)
    return blocks


def login_emails(text):
    """The values of the profile's 'Login email' rows: the emails this profile may carry."""
    return [row[1].strip("` ") for _, rows in machines_check.tables(text)
            for row in rows if len(row) > 1 and row[0] == "Login email" and row[1].strip("` ")]


_DROPPED = re.compile(r"^(CLAUDE_CONFIG_DIR|CLAUDECODE|CLAUDE_CODE_\w*|ANTHROPIC_\w*)$", re.I)


def clean_env(extra, environ=None):
    """The window's settings minus anything that picks or overrides a Claude login, plus the block's env:.
    So a check run from inside a Claude session tests the launcher, not the session's own login."""
    environ = os.environ if environ is None else environ
    env = {k: v for k, v in environ.items() if not _DROPPED.match(k)}
    env.update(extra)
    return env


def runner_cwd(root=None):
    """Directory live checks start in.

    When a profiles root is given (typically --root), use that folder — or its
    parent if it is named accounts/, so a run: line can name accounts/check.py.
    Fall back to hq_root() only when no root was given and an HQ checkout
    can be found. A missing HQ must not abort a live run that already has --root.
    """
    if root is not None:
        root = Path(root)
        return root.parent if root.name == "accounts" else root
    try:
        return hq_paths.hq_root()
    except hq_paths.HQPathError:
        return None


def make_runner(extra, base=None, which=shutil.which, environ=None, cwd=None):
    """A runner for machines' run_live: cleaned env, started in the profiles
    root or HQ when one can be found (so a run: line can name accounts/check.py
    from any folder), and the program found on PATH the way a shell would (so claude-me finds claude-me.cmd)."""
    def run(argv, **kw):
        found = which(argv[0])
        run_cwd = cwd if cwd is not None else runner_cwd()
        extra_kw = dict(kw)
        if run_cwd is not None:
            extra_kw["cwd"] = str(run_cwd)
        return (base or machines_check.RUNNER)([found or argv[0]] + list(argv[1:]),
                                               env=clean_env(extra, environ), **extra_kw)
    return run


def signin_lines(config_dir):
    """The stored sign-in in <config_dir>/.credentials.json: signed in or not, its plan and rate tier. Never a token.
    Claude Code fills plan and tier from the token's own account, so they follow the sign-in. `auth status` instead
    prints the account name cached in .claude.json, which another account's process can overwrite (HQ #67)."""
    try:
        path = Path(os.path.expanduser(str(config_dir))) / ".credentials.json"
        oauth = json.loads(path.read_text(encoding="utf-8-sig"))["claudeAiOauth"]
        if not (oauth.get("refreshToken") or oauth.get("accessToken")):
            return ["signedIn: false"]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return ["signedIn: false"]
    return ["signedIn: true", "subscriptionType: %s" % oauth.get("subscriptionType"),
            "rateLimitTier: %s" % oauth.get("rateLimitTier")]


def cmd_signin(environ=None):
    environ = os.environ if environ is None else environ
    lines = signin_lines(environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")
    print("\n".join(lines))
    return 0 if lines[0] == "signedIn: true" else 1


def run_profile(text, base=None, which=shutil.which, cwd=None):
    """Run every live-check block in a profile. Returns (status, detail): pass only if every block
    passes; otherwise the first non-pass status, with each failing block named in the detail."""
    blocks = parse_live_checks(text)
    if not blocks:
        return "fail", "no live-check block"
    worst, details = "pass", []
    for b in blocks:
        status, detail = machines_check.run_live(b, runner=make_runner(b["env"], base=base, which=which, cwd=cwd))
        if status != "pass" and worst == "pass":
            worst = status
        if detail:
            details.append("%s: %s" % (b["name"], detail))
    return worst, "; ".join(details)


def email_problems(name, text, allowed):
    """Emails other than an account's login email. Never echoes the address."""
    allowed = {a.lower() for a in allowed}
    return ["%s:%d: email address that is not an account's login %s" % (name, n, machines_check.shown(e))
            for n, e in machines_check.find_emails(text) if e.lower() not in allowed]


_UUID = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I)


def id_problems(name, text):
    """Org and account ids (UUIDs, as auth status and .claude.json show them). Never echoes the id."""
    return ["%s:%d: org or account id %s" % (name, n, machines_check.shown(m.group(0)))
            for n, line in enumerate(text.splitlines(), 1) for m in _UUID.finditer(line)]


def profile_problems(name, text):
    """Shape problems in one account profile, as plain sentences."""
    probs = machines_check.shape_problems(name, text, SECTIONS, LABELS)
    if not login_emails(text):
        probs.append("%s: no 'Login email' row" % name)
    blocks = parse_live_checks(text)
    if not blocks:
        probs.append("%s: no live-check block with a run: line" % name)
    for b in blocks:
        if not b["runs"]:
            probs.append("%s: live-check block '%s' has no run: line" % (name, b["name"]))
    return probs


def cmd_lint(root, extra):
    root = Path(root) if root else default_root()
    probs = []
    profiles = machines_check.list_profiles(root)
    texts = {p: machines_check.read_text(p)[0] for p in profiles}
    for p, text in texts.items():
        probs += profile_problems(p.name, text)
    index = root / "README.md"
    own = list(profiles)
    if index.exists():
        probs += machines_check.index_problems(machines_check.read_text(index)[0], [p.name for p in profiles])
        own.append(index)
    else:
        probs.append("no README.md index in %s" % root)
    # Login emails are the accounts' identity, so any profile's login may appear in this folder.
    # Every other email is personal data and fails; so does any org or account id.
    allowed = {e for text in texts.values() for e in login_emails(text)}
    for f in own:
        text = machines_check.read_text(f)[0]
        probs += email_problems(str(f), text, allowed) + id_problems(str(f), text)
    scanned = machines_check.secret_problems(own + list(extra), probs)
    return machines_check.finish_lint(probs, len(profiles), scanned)


def cmd_live(root, names, do_record, today):
    root = Path(root) if root else default_root()
    paths, unknown = machines_check.pick_profiles(root, names)
    if unknown:
        print("no profile for: %s" % ", ".join(unknown))
        return 2
    ok = True
    # One at a time: each check takes a few seconds, and no two runs share a config folder.
    for p in paths:
        text, crlf = machines_check.read_text(p)
        status, detail = run_profile(text, cwd=runner_cwd(root))
        ok = ok and status == "pass"
        print("%s: %s%s" % (p.stem, status, " (%s)" % detail if detail else ""))
        if do_record:
            machines_check.write_text(p, machines_check.record(text, status, detail, today), crlf)
    return 0 if ok else 1


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["signin"]:  # kept out of machines' shared parser: only accounts has sign-ins
        return cmd_signin()
    a = machines_check.build_parser(__doc__.splitlines()[0]).parse_args(argv)
    try:
        if a.cmd == "lint":
            return cmd_lint(a.root, a.paths)
        return cmd_live(a.root, a.names, a.record, a.today)
    except hq_paths.HQPathError as err:
        raise SystemExit("check.py: %s" % err)


if __name__ == "__main__":
    sys.exit(main())


