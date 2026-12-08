#!/usr/bin/env python3
"""The box sweep (HQ #213): delete every box past its time limit, so a box left behind cannot be forgotten.

    python sweep.py [sweep] [--default-limit 120] [--dry-run] [--notify-url URL] [--host NAME]
    python sweep.py alert   [--notify-url URL] [--host NAME]

`sweep` lists the whole Vultr account, every page. A server is a box only when it carries the whole mark that box.py
writes (box.made_at: the tag `box`, the tag `box-made-<time>`, and the label `box-<the same time>-<12 hex digits>`).
Every other server is left alone, whatever its age or name: the same account holds Dom's live servers. A box older
than its limit is deleted by its id, and the account is listed again until Vultr no longer shows it. The limit is the
box's own tag `box-limit-<minutes>m`, or else the default, box.DEFAULT_LIMIT_MIN (120 minutes).

When it deletes a box or fails, it tells Dom: one plain-text POST to the notify URL (an ntfy topic; see SKILL.md).

`alert` is for systemd's OnFailure: it tells Dom the sweep's service failed, unless the sweep already told him.

Exit codes: 0 done (Dom was told of any delete), 1 failed and Dom was NOT told, 3 failed and Dom was told.
"""
from __future__ import annotations

import argparse
import os
import shutil
import socket
import sys
import time
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import box  # noqa: E402

FAILED_TOLD = 3
NOTIFY_ENV = "BOX_SWEEP_NOTIFY_URL"
NOTIFY_TOKEN_ENV = "BOX_SWEEP_NOTIFY_TOKEN"


@dataclass
class Swept:
    deleted: list[str] = field(default_factory=list)   # one line per box deleted and confirmed gone
    kept: list[str] = field(default_factory=list)      # one line per box still inside its limit
    not_boxes: int = 0                                  # servers without the whole mark, never touched
    failed: list[str] = field(default_factory=list)    # what went wrong
    listed: bool = False                                # the account was listed, so kept and not_boxes are real


def _hours(minutes: float) -> str:
    return f"{minutes / 60:.1f} h"


def sweep(vultr: box.Vultr, *, now: datetime | None = None, default_limit: int = box.DEFAULT_LIMIT_MIN,
          dry_run: bool = False, gone_timeout: float = 180, poll: float = 5, say=print) -> Swept:
    """Delete every box past its limit and confirm each is gone. Never raises: the result says what happened."""
    now = now or datetime.now(timezone.utc)
    res = Swept()
    try:
        servers = vultr.list()
    except Exception as e:  # noqa: BLE001 - a sweep that cannot list deletes nothing, and says so
        res.failed.append(f"could not list the Vultr account: {e or type(e).__name__}")
        say(f"sweep: FAILED: {res.failed[-1]}")
        return res
    res.listed = True

    old: dict[str, str] = {}
    for s in servers:
        made = box.made_at(s)
        iid = s.get("id")
        if made is None or not iid:
            res.not_boxes += 1
            continue
        limit = box.limit_of(s) or default_limit
        age = (now - made).total_seconds() / 60
        line = f"{s.get('label')} (id {iid}), {_hours(age)} old, limit {_hours(limit)}"
        if age > limit:
            old[iid] = line
        else:
            res.kept.append(line)
            say(f"sweep: kept {line}")
    say(f"sweep: {len(servers)} servers listed; {res.not_boxes} without the box mark, left alone")
    if dry_run:
        for line in old.values():
            say(f"sweep: would delete {line}")
        return res

    for iid, line in old.items():
        try:
            vultr.delete(iid)
            say(f"sweep: deleting {line}")
        except Exception as e:  # noqa: BLE001 - retried below; the list decides
            say(f"sweep: delete {iid}: {e or type(e).__name__}")

    left, last = set(old), ""
    deadline = time.monotonic() + gone_timeout
    while left:
        try:
            listed = {s.get("id") for s in vultr.list()}
            for iid in sorted(left - listed):
                left.discard(iid)
                res.deleted.append(old[iid])
                say(f"sweep: deleted {old[iid]}: Vultr no longer lists it")
        except Exception as e:  # noqa: BLE001
            last = f"the account could not be listed ({e or type(e).__name__})"
        if not left or time.monotonic() >= deadline:
            break
        time.sleep(poll)
        for iid in sorted(left):
            try:
                vultr.delete(iid)
            except Exception:  # noqa: BLE001
                pass
    for iid in sorted(left):
        why = last or "Vultr still lists it"
        res.failed.append(f"NOT CONFIRMED GONE: {old[iid]}: {why}. Delete it by hand: vultr-cli instance delete {iid}")
        say(f"sweep: {res.failed[-1]}")
    say(f"sweep: deleted {len(res.deleted)}, kept {len(res.kept)}, failed {len(res.failed)}")
    return res


# ---------------------------------------------------------------- telling Dom

def _post(url: str, data: bytes, headers: dict[str, str]) -> None:
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310 - the URL is the operator's own setting
        r.read()


def notify(url: str | None, title: str, text: str, *, urgent: bool = False, token: str | None = None,
           poster=_post, say=print) -> bool:
    """POST text to url, ntfy style (title and priority as headers). True when it was sent."""
    if not url:
        say(f"sweep: no notify URL ({NOTIFY_ENV}), so Dom was not told: {title}")
        return False
    headers = {"Title": title, "Content-Type": "text/plain; charset=utf-8",
               "Priority": "high" if urgent else "default", "Tags": "warning" if urgent else "wastebasket"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        poster(url, text.encode("utf-8"), headers)
    except Exception as e:  # noqa: BLE001 - a notice that cannot be sent is a failure the exit code carries
        say(f"sweep: could not tell Dom ({type(e).__name__}: {e})")
        return False
    say(f"sweep: told Dom: {title}")
    return True


def report(res: Swept, host: str) -> tuple[str, str, bool] | None:
    """The notice for this sweep, as (title, text, urgent), or None when there is nothing to tell."""
    if not res.deleted and not res.failed:
        return None
    lines = []
    if res.failed:
        lines += ["The sweep FAILED. Boxes past their limit may still be running and costing money:",
                  *(f"- {f}" for f in res.failed), ""]
    if res.deleted:
        lines += [f"Deleted {len(res.deleted)} box{'es' if len(res.deleted) != 1 else ''} past the time limit:",
                  *(f"- {d}" for d in res.deleted), ""]
    if res.listed:
        lines.append(f"Kept {len(res.kept)} box{'es' if len(res.kept) != 1 else ''} inside the limit; "
                     f"{res.not_boxes} other servers left alone.")
    lines.append("Log: journalctl -u box-sweep.service")
    title = (f"Box sweep on {host} FAILED" if res.failed
             else f"Box sweep on {host} deleted {len(res.deleted)}")
    return title, "\n".join(lines), bool(res.failed)


# ---------------------------------------------------------------- the command line

def main(argv: list[str] | None = None, *, vultr: box.Vultr | None = None, poster=_post,
         now: datetime | None = None, gone_timeout: float = 180, poll: float = 5) -> int:
    ap = argparse.ArgumentParser(prog="sweep.py", description="Delete every Vultr box past its time limit.")
    ap.add_argument("mode", nargs="?", choices=("sweep", "alert"), default="sweep")
    ap.add_argument("--default-limit", type=int, default=box.DEFAULT_LIMIT_MIN, metavar="MINUTES",
                    help=f"limit for a box with no limit tag of its own (default {box.DEFAULT_LIMIT_MIN})")
    ap.add_argument("--dry-run", action="store_true", help="say what would be deleted; delete and tell nothing")
    ap.add_argument("--notify-url", default=os.environ.get(NOTIFY_ENV), help=f"where to tell Dom (or ${NOTIFY_ENV})")
    ap.add_argument("--host", default=socket.gethostname(), help="this machine's name in the notice")
    a = ap.parse_args(argv)
    token = os.environ.get(NOTIFY_TOKEN_ENV) or None

    def tell(title: str, text: str, urgent: bool) -> bool:
        return notify(a.notify_url, title, text, urgent=urgent, token=token, poster=poster)

    if a.mode == "alert":
        # systemd 251+ gives an OnFailure unit the failed unit's result in MONITOR_* variables.
        status, result = os.environ.get("MONITOR_EXIT_STATUS", ""), os.environ.get("MONITOR_SERVICE_RESULT", "")
        if status == str(FAILED_TOLD):
            print("sweep: the sweep failed and already told Dom; nothing more to send")
            return 0
        sent = tell(f"Box sweep on {a.host} FAILED",
                    f"The box sweep's service failed (result {result or 'unknown'}, exit {status or 'unknown'}). "
                    "Boxes past their limit may still be running and costing money. "
                    "Look: journalctl -u box-sweep.service -n 50", True)
        return 0 if sent else 1

    if a.default_limit < 1 or a.default_limit > box.MAX_LIMIT_MIN:
        ap.error(f"--default-limit must be 1 to {box.MAX_LIMIT_MIN} minutes")
    if vultr is None:
        missing = ([] if shutil.which("vultr-cli") else ["vultr-cli is not installed"]) + \
                  ([] if os.environ.get("VULTR_API_KEY") else ["VULTR_API_KEY is not set"])
        if missing:
            res = Swept(failed=missing)
            print(f"sweep: FAILED: {'; '.join(missing)}")
            if a.dry_run:
                return 1
            title, text, urgent = report(res, a.host)
            return FAILED_TOLD if tell(title, text, urgent) else 1
        vultr = box.Vultr()
    res = sweep(vultr, now=now, default_limit=a.default_limit, dry_run=a.dry_run,
                gone_timeout=gone_timeout, poll=poll)
    if a.dry_run:
        return 1 if res.failed else 0
    notice = report(res, a.host)
    told = tell(*notice) if notice else True
    if res.failed:
        return FAILED_TOLD if told else 1
    return 0 if told else 1


if __name__ == "__main__":
    sys.exit(main())
