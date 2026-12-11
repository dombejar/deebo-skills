"""Older faults (ticket 197). A fail in a file the ticket's diff does not touch is older: it is listed in the
report, it does not start a fix round, and it does not block. The first time one shows, it gets one ticket body
on disk and one entry in a small ledger. A later run reads the ledger, names that ticket, and writes nothing more.

    python run.py older mark  --check check.json --diff ticket.diff --dir <run folder>/older --ticket t-24 --repo <worktree>
    python run.py older list  --dir <run folder>/older
    python run.py older filed --dir <run folder>/older --id older-1 --issue "#57"

No GitHub call is made here. An Older item ends ", new" until its ticket is filed. The coordinator runs
`older list`, files each ticket it prints with `gh issue create --body-file`, then records its number with
`older filed`. A ticket body holds the line, its words from ui-ux/lines.jsonl, the file and line numbers and the
ticket that found it. It never holds the value, note or limit the check gave, which may hold real text from the app.
Builders share one ledger, so a lock file guards each change to it.
"""
import json
import os
import posixpath
import re
import uuid
import time
from contextlib import contextmanager
from pathlib import Path

import featuremap

LINES = Path(__file__).resolve().parent.parent.parent / "ui-ux" / "lines.jsonl"
LEDGER = "ledger.json"
LOCK = "ledger.lock"
STALE = 120  # seconds; a lock older than this was left by a run that died
ISSUE = re.compile(r"[^\s(),;]+")
# A path that names a drive, a root or a server share. A body and the ledger hold only repo paths.
ABSOLUTE = re.compile(r"^(?:[A-Za-z]:|[/\\]|~)")
# A plain ticket id: t-24, 197, #123 or owner/repo#123. Never a path, an address or two words.
TICKET = re.compile(r"(?:[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)?#?[A-Za-z0-9][A-Za-z0-9_-]{0,39}")
OLDER_MARK = re.compile(r" \| older \(([^()]*)\)")
FAIL_IDS = re.compile(r"(?:^| \| )fail \d+ \(([^()]*)\)")
# One item of the report's Older line: the line, the file with its line numbers, and the ticket.
OLDER_ITEM = re.compile(r"([A-Z]\d+) (\S.*?):(\d+(?:,\d+)*) \(ticket ([^\s(),;]+)(, new)?\)")
# A fail that names no file (a probe on a page) is older only when the same line also fails on the base branch, from
# a check run there (HQ #225: the report check could not set those aside). Its item and its ledger key use BASE.
BASE = "@base"
OLDER_BASE_ITEM = re.compile(r"([A-Z]\d+) also fails on the base branch \(ticket ([^\s(),;]+)(, new)?\)")


def changed_files(text):
    """The files a ticket changed, from a unified diff or from `git diff --name-only` output."""
    if re.search(r"^(diff --git |\+\+\+ |--- )", text, re.M):
        return featuremap.diff_paths(text)
    return {line.strip() for line in text.splitlines() if line.strip()}


def _clean(path):
    """A path written with / only, and no ./ or / at either end."""
    path = path.replace("\\", "/").strip("/")
    while path.startswith("./"):
        path = path[2:].lstrip("/")
    return "" if path == "." else path


def _path(folder, file):
    """The repo path of a file the scan names under the scanned folder."""
    folder, file = _clean(folder), _clean(file)
    return _clean(posixpath.normpath("%s/%s" % (folder, file) if folder else file))


def _fails(check):
    if not isinstance(check, dict) or not isinstance(check.get("lines"), dict) or not isinstance(check.get("feel"), str):
        raise ValueError("the check file is not the output of ui-ux/check.py --json")
    return {lid: [f for f in rec.get("findings", []) if f.get("result") == "fail"]
            for lid, rec in check["lines"].items() if rec.get("result") == "fail"}


def split(check, changed, folder="", repo=None, base=None):
    """(older, still failing). older maps each line whose every fail is in a file the diff does not touch to
    {repo path: [line numbers]}. A fail with no file (a probe on a page) is older only when base, the check's output
    on the base branch, fails that same line too; it then maps to {BASE: []}. An older path must be a
    file in repo, so a wrong --folder cannot pass a changed file as older."""
    if ABSOLUTE.match(folder or ""):
        raise ValueError("--folder %r is not a path in the repo; give the app folder's path from the repo root" % folder)
    older, still = {}, []
    base_fails = set(_fails(base)) if base is not None else set()
    for lid, fails in _fails(check).items():
        if lid in base_fails and all(not (f.get("part") or {}).get("file") for f in fails):
            older[lid] = {BASE: []}
            continue
        where = {}
        for f in fails:
            part = f.get("part") or {}
            if part.get("file") and ABSOLUTE.match(str(part["file"])):
                raise ValueError("the check names a file by a full path, not a path in the project; run it with "
                                 "--project <app folder> again")
            path = _path(folder, part["file"]) if part.get("file") else None
            if path is not None and (path == ".." or path.startswith("../")):
                raise ValueError("the check names %s, which is outside the repo; check --folder" % path)
            if path is None or path in changed:
                where = None
                break
            if not _clean(folder):
                deeper = sorted(c for c in changed if c.endswith("/" + path))
                if deeper:
                    raise ValueError("the scan names %s and the diff names %s; pass --folder %s"
                                     % (path, deeper[0], deeper[0][:-len(path) - 1]))
            where.setdefault(path, [])
            if isinstance(part.get("line"), int) and part["line"] not in where[path]:
                where[path].append(part["line"])
        if where:
            if repo is not None:
                missing = sorted(p for p in where if not (Path(repo) / p).is_file())
                if missing:
                    raise ValueError("%s is not a file in the repo %s; check --folder and --repo" % (missing[0], repo))
            older[lid] = where
        else:
            still.append(lid)
    return older, still


def _order(feel, ids):
    """ids in the order the Feel line's fail part names them."""
    m = FAIL_IDS.search(feel)
    named = [x.strip() for x in m.group(1).split(",")] if m else []
    return [x for x in named if x in ids] + sorted(x for x in ids if x not in named)


def read_ledger(folder):
    f = Path(folder) / LEDGER
    if not f.is_file():
        return {"faults": {}}
    try:
        data = json.loads(f.read_text(encoding="utf-8"))
    except ValueError as e:
        raise ValueError("%s is not JSON (%s); fix or move it, then run again" % (f, e))
    if not isinstance(data, dict) or not isinstance(data.get("faults"), dict):
        raise ValueError("%s has no faults map; fix or move it, then run again" % f)
    for key, entry in data["faults"].items():
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), str):
            raise ValueError("%s: entry %r is not a ticket record; fix or move it, then run again" % (f, key))
    return data


@contextmanager
def locked(folder):
    """Hold the ledger's lock file while a run reads and writes the ledger. Waits for another run; takes over a
    lock left by a run that died."""
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    lock = out / LOCK
    token = uuid.uuid4().hex
    waited = 0.0
    while True:
        try:
            fd = os.open(str(lock), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            break
        except FileExistsError:
            try:
                if time.time() - lock.stat().st_mtime > STALE:
                    lock.unlink()
                    continue
            except OSError:
                pass  # the other run let go just now, or the file is held: wait and look again
            if waited > 60:
                raise ValueError("%s is held by another run; if none is running, delete it" % lock)
            time.sleep(0.05)
            waited += 0.05
    try:
        os.write(fd, token.encode())
        os.close(fd)
        yield
    finally:
        try:
            if lock.read_text(encoding="utf-8") == token:  # never remove a lock another run holds now
                lock.unlink()
        except OSError:
            pass


def _write(path, text):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def _line_texts():
    out = {}
    if LINES.is_file():
        for row in LINES.read_text(encoding="utf-8").splitlines():
            if row.strip():
                rec = json.loads(row)
                out[rec["id"]] = rec.get("text", "")
    return out


def body(lid, path, rows, ticket, words):
    """A ticket body: nothing the check saw (value, note, limit), so no real data."""
    on_base = path == BASE
    title = "Older fault: %s %s" % (lid, "on the base branch" if on_base else "in " + path)
    lines = ["# " + title, "",
             ("Line %s of the UI and UX list fails on the base branch too, so ticket %s did not cause it." if on_base
              else "Line %s of the UI and UX list fails in a file that ticket %s did not change.") % (lid, ticket),
             "It was listed in that ticket's report as older, and it did not block it.", "",
             "- Line: %s" % lid]
    if words:
        lines.append("- What the line says: %s" % words)
    lines += ["- Where: %s" % ("a page probe; the check names no file" if on_base else "%s, line %s" % (path, ", ".join(str(r) for r in rows) if rows else "unknown")),
              "- Found by: ticket %s" % ticket, "",
              "To see it again: `python ui-ux/check.py --line %s --project <app folder>` in the plugin." % lid, ""]
    return title, "\n".join(lines)


def project_folder(check, repo):
    """The scanned folder's path in the repo, from check.py's own "project" field. A relative field is read from the
    folder this command runs in, as check.py read it."""
    proj = check.get("project")
    if not isinstance(proj, str) or not proj.strip():
        raise ValueError("the check output names no project folder; run ui-ux/check.py with --project <app folder>")
    here, root = Path(proj).resolve(), Path(repo).resolve()
    try:
        rel = here.relative_to(root)
    except ValueError:
        raise ValueError("the check's project folder is outside the repo %s; run check.py and this command from your "
                         "worktree, and pass it as --repo" % repo) from None
    return _clean(rel.as_posix())


def mark(check, changed, folder_out, ticket, folder="", repo=None, base=None):
    """The report's Feel and Older lines, the lines still failing, and the new tickets as (id, title, body file).
    Writes a body and a ledger entry the first time an older fault shows; a later run only names it."""
    if not TICKET.fullmatch(ticket or ""):
        raise ValueError("--ticket %r is not a plain ticket id, such as t-24, #123 or owner/repo#123" % ticket)
    if not changed:
        raise ValueError("the diff names no file; pass the ticket's diff or its git diff --name-only list")
    if repo is not None and _fails(check) and any((f.get("part") or {}).get("file")
                                                 for fails in _fails(check).values() for f in fails):
        if folder and ABSOLUTE.match(folder):
            raise ValueError("--folder %r is not a path in the repo; leave it out, the check's project folder is used" % folder)
        found = project_folder(check, repo)
        if folder and _clean(posixpath.normpath(_clean(folder) or ".")) != found:
            raise ValueError("--folder %s is not the folder the check scanned, %s; leave --folder out"
                             % (folder, found or "the repo root"))
        folder = found
    older, still = split(check, changed, folder, repo, base)
    feel = check["feel"]
    if not older:
        return feel, "Older: none", _order(feel, still), []
    out = Path(folder_out)
    with locked(out):
        return _mark(check, older, still, feel, out, ticket)


def _mark(check, older, still, feel, out, ticket):
    ledger = read_ledger(out)
    faults = ledger["faults"]
    taken = [int(m.group(1)) for v in faults.values() for m in [re.fullmatch(r"older-(\d+)", str(v.get("id", "")))] if m]
    nxt = max(taken, default=0) + 1
    words = _line_texts()
    items, new = [], []
    ids = _order(feel, older)
    for lid in ids:
        for path, rows in older[lid].items():
            rows = sorted(rows)
            key = "%s|%s" % (lid, path)
            entry = faults.get(key)
            fresh = entry is None
            if fresh:
                title, text = body(lid, path, rows, ticket, words.get(lid, ""))
                tid = "older-%d" % nxt
                nxt += 1
                f = out / (tid + ".md")
                _write(f, text)
                entry = faults[key] = {"id": tid, "line": lid, "path": path, "found_by": ticket, "title": title, "issue": None}
                new.append((tid, title, f))
            name = entry.get("issue") or entry["id"]
            if path == BASE:
                items.append("%s also fails on the base branch (ticket %s%s)" % (lid, name, "" if entry.get("issue") else ", new"))
                continue
            items.append("%s %s:%s (ticket %s%s)" % (lid, path, ",".join(str(r) for r in rows) or "0", name,
                                                    "" if entry.get("issue") else ", new"))
    if new:
        _write(out / LEDGER, json.dumps(ledger, indent=2) + "\n")
    feel += " | older (%s)" % ", ".join(ids)
    return feel, "Older: " + "; ".join(items), _order(check["feel"], still), new


def filed(folder_out, tid, issue):
    """Record the tracker's number for a ticket the coordinator filed."""
    issue = issue.strip()
    if not ISSUE.fullmatch(issue):
        raise ValueError("--issue %r must be one word with no spaces, brackets, commas or semicolons, such as #57" % issue)
    out = Path(folder_out)
    if not (out / LEDGER).is_file():
        raise ValueError("%s is not there; run older mark first" % (out / LEDGER))
    with locked(out):
        ledger = read_ledger(out)
        hit = [v for v in ledger["faults"].values() if v.get("id") == tid]
        if not hit:
            raise ValueError("%s holds no ticket %s" % (out / LEDGER, tid))
        if hit[0].get("issue"):
            raise ValueError("%s is already filed as %s" % (tid, hit[0]["issue"]))
        hit[0]["issue"] = issue
        _write(out / LEDGER, json.dumps(ledger, indent=2) + "\n")
    return hit[0]


def to_file(folder_out):
    """Each ticket not filed yet, as (id, title, body file)."""
    out = Path(folder_out)
    faults = read_ledger(out)["faults"].values()
    rows = [(v["id"], v.get("title") or v["id"], out / (v["id"] + ".md")) for v in faults if not v.get("issue")]
    return sorted(rows, key=lambda r: int(r[0].split("-")[-1]) if r[0].split("-")[-1].isdigit() else 0)


def report_problems(feel, older, changed=None):
    """What is wrong with a report's Older line beside its Feel line. older is None when the line is left out.
    With changed (the diff's files), an Older item in a changed file is refused: a fault there still fails."""
    m = OLDER_MARK.search(feel or "")
    marked = [x.strip() for x in m.group(1).split(",") if x.strip()] if m else []
    if older is None:
        return ["Older is missing: Feel marks older (%s), so list each fault as run.py older mark printed it"
                % ", ".join(marked)] if marked else []
    value = older.strip()
    if value == "none":
        return ["Older says none, but Feel marks older: %s" % ", ".join(marked)] if marked else []
    problems, named = [], []
    for item in value.split("; "):
        hit = OLDER_ITEM.fullmatch(item.strip())
        if not hit:
            on_base = OLDER_BASE_ITEM.fullmatch(item.strip())
            if on_base:
                named.append(on_base.group(1))
                continue
            problems.append("Older item %r is not \"<line> <file>:<line numbers> (ticket <id>)\" or "
                            "\"<line> also fails on the base branch (ticket <id>)\"" % item.strip())
            continue
        named.append(hit.group(1))
        if changed is not None and hit.group(2) in changed:
            problems.append("Older names a file this ticket changed: %s (%s). A fault there still fails"
                            % (hit.group(2), hit.group(1)))
    if problems:
        return problems
    missing = [x for x in marked if x not in named]
    extra = sorted(set(x for x in named if x not in marked))
    if missing:
        problems.append("Older does not list %s, which Feel marks older" % ", ".join(missing))
    if extra:
        problems.append("Older lists %s, which Feel does not mark older" % ", ".join(extra))
    return problems


FEEL_AT = re.compile(r"^Feel\s*:")
OLDER_AT = re.compile(r"^Older\s*:")


def write_report(path, feel, older_line):
    """Put the Feel line, and the Older line when Feel marks older, into a report file, in place of any there (HQ #225:
    builders pasting them by hand was the most common report refusal). Feel goes where the report's Feel line is, else
    at the end; Older goes right after it. With no older mark, an Older line there is removed."""
    p = Path(path)
    text = p.read_text(encoding="utf-8-sig")
    if "\n" in feel or "\n" in older_line:
        raise ValueError("a Feel or Older line holds a line break")
    if not feel.startswith("Feel:"):
        feel = "Feel: " + feel
    marks = "| older (" in feel
    out, placed = [], False
    for line in text.splitlines():
        if FEEL_AT.match(line):
            if not placed:
                out.append(feel)
                if marks:
                    out.append(older_line)
                placed = True
            continue
        if OLDER_AT.match(line):
            continue
        out.append(line)
    if not placed:
        out += [feel] + ([older_line] if marks else [])
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text("\n".join(out) + "\n", encoding="utf-8")
    os.replace(tmp, p)
