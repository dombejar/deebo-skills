"""sweep.py (HQ #213) against a fake Vultr account. No test calls Vultr or sends a real notice.

The fake account plays vultr-cli behind Vultr.runner, the one door to Vultr, as test_box.py's does. The notice goes
to a fake poster that records each POST.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import box  # noqa: E402
import sweep  # noqa: E402

NOW = datetime(2026, 12, 8, 18, 0, 0, tzinfo=timezone.utc)
FAST = dict(gone_timeout=0.3, poll=0.01)


def a_box(iid: str, age: timedelta, token: str = "0123456789ab", limit: int | None = None) -> dict:
    label, tags = box.mark(NOW - age, token, limit)
    return {"id": iid, "label": label, "tags": tags, "status": "active", "date_created": "2026-01-01T00:00:00+00:00"}


OLD_STAMP = "20250101t000000z"  # a year before NOW: old enough to be swept, were it a box


def not_boxes() -> list[dict]:
    """Servers the box capability did not make, every one old: live servers, look-alike names, part of the mark."""
    return [
        {"id": "live-bot", "label": "hq-bot", "tags": ["live"]},
        {"id": "live-portal", "label": "client-portal", "tags": []},
        {"id": "live-no-label", "label": "", "tags": []},
        {"id": "live-none", "tags": None},
        {"id": "look-label-only", "label": f"box-{OLD_STAMP}-0123456789ab", "tags": []},
        {"id": "look-box-tag-only", "label": f"box-{OLD_STAMP}-0123456789ab", "tags": ["box"]},
        {"id": "look-made-tag-only", "label": f"box-{OLD_STAMP}-0123456789ab", "tags": [f"box-made-{OLD_STAMP}"]},
        {"id": "look-times-differ", "label": f"box-{OLD_STAMP}-0123456789ab",
         "tags": ["box", "box-made-20250102t000000z"]},
        {"id": "look-plain-label", "label": "box", "tags": ["box", f"box-made-{OLD_STAMP}"]},
        {"id": "look-long-label", "label": f"box-{OLD_STAMP}-0123456789ab-live",
         "tags": ["box", f"box-made-{OLD_STAMP}"]},
        {"id": "look-upper-hex", "label": f"box-{OLD_STAMP}-0123456789AB", "tags": ["box", f"box-made-{OLD_STAMP}"]},
        {"id": "look-limit-only", "label": "worker", "tags": ["box-limit-1m"]},
    ]


class FakeAccount:
    """A Vultr account behind vultr-cli. Lists two servers a page, so paging is used."""

    def __init__(self, servers=(), *, list_fails=False, list_fails_after=None, deletes=True, delete_errors=()):
        self.servers = {s["id"]: dict(s) for s in servers}
        self.calls: list[list[str]] = []
        self.deleted: list[str] = []
        self.list_fails, self.list_fails_after = list_fails, list_fails_after
        self.deletes, self.delete_errors = deletes, set(delete_errors)
        self.lists = 0

    def __call__(self, argv, timeout):
        self.calls.append(list(argv))
        assert argv[:2] == ["vultr-cli", "instance"] and argv[-2:] == ["-o", "json"], argv
        verb, args = argv[2], argv[3:-2]
        if verb == "list":
            opts = dict(zip(args[0::2], args[1::2]))
            if not opts.get("--cursor"):
                self.lists += 1
            if self.list_fails or (self.list_fails_after is not None and self.lists > self.list_fails_after):
                return 1, "", "Error: error getting instance list : 503"
            start = int(opts.get("--cursor") or 0)
            ids = sorted(self.servers)
            page = [self.servers[i] for i in ids[start:start + 2]]
            nxt = str(start + 2) if start + 2 < len(ids) else ""
            return 0, json.dumps({"instances": page, "meta": {"links": {"next": nxt}}}), ""
        if verb == "delete":
            iid = args[0]
            self.deleted.append(iid)
            if iid in self.delete_errors:
                return 1, "", "Error: error deleting instance : 500"
            if iid not in self.servers:
                return 1, "", 'Error: {"error":"Invalid instance-id.","status":404}'
            if self.deletes:
                del self.servers[iid]
            return 0, "", ""
        raise AssertionError(f"the sweep must only list and delete: {argv}")


class Poster:
    def __init__(self, fails=False):
        self.sent: list[tuple[str, str, dict]] = []
        self.fails = fails

    def __call__(self, url, data, headers):
        if self.fails:
            raise OSError("network is unreachable")
        self.sent.append((url, data.decode("utf-8"), dict(headers)))


def run_sweep(account, **kw):
    lines: list[str] = []
    opts = dict(FAST)
    opts.update(kw)
    res = sweep.sweep(box.Vultr(runner=account), now=NOW, say=lines.append, **opts)
    return res, "\n".join(lines)


def run_main(account, args=(), poster=None, monkeypatch=None):
    poster = poster or Poster()
    code = sweep.main(["sweep", "--host", "hq-bot", "--notify-url", "https://ntfy.example/topic", *args],
                      vultr=box.Vultr(runner=account), poster=poster, now=NOW, **FAST)
    return code, poster


# ---------------------------------------------------------------- what the sweep deletes

def test_deletes_an_old_box_leaves_a_young_box_and_every_server_without_the_mark():
    old, young = a_box("box-old", timedelta(hours=3)), a_box("box-young", timedelta(minutes=30), "ba9876543210")
    account = FakeAccount([old, young, *not_boxes()])
    res, said = run_sweep(account)
    assert account.deleted == ["box-old"]
    assert set(account.servers) == {"box-young"} | {s["id"] for s in not_boxes()}
    assert res.failed == [] and res.not_boxes == len(not_boxes())
    assert len(res.deleted) == 1 and old["label"] in res.deleted[0] and "3.0 h old, limit 2.0 h" in res.deleted[0]
    assert f"deleted {old['label']} (id box-old)" in said and "Vultr no longer lists it" in said
    assert f"kept {young['label']}" in said


def test_no_server_without_the_mark_is_ever_deleted_whatever_its_age_or_name():
    account = FakeAccount(not_boxes())
    res, _ = run_sweep(account, default_limit=1)
    assert account.deleted == [] and res.deleted == [] and res.failed == []
    assert not any(c[2] == "delete" for c in account.calls)


def test_the_default_limit_is_two_hours_and_written_in_box_py():
    assert box.DEFAULT_LIMIT_MIN == 120
    account = FakeAccount([a_box("b-under", timedelta(minutes=119)), a_box("b-over", timedelta(minutes=121), "1" * 12)])
    run_sweep(account)
    assert account.deleted == ["b-over"]


def test_a_caller_can_set_another_limit_for_one_box():
    account = FakeAccount([
        a_box("long-job", timedelta(hours=5), "a" * 12, limit=360),   # its own 6 h limit: kept
        a_box("short-job", timedelta(minutes=45), "b" * 12, limit=30),  # its own 30 min limit: deleted
        a_box("plain", timedelta(hours=5), "c" * 12),                  # the default: deleted
    ])
    res, said = run_sweep(account)
    assert sorted(account.deleted) == ["plain", "short-job"]
    assert "long-job" in account.servers
    assert any("limit 6.0 h" in k for k in res.kept)


def test_the_default_limit_can_be_set_for_one_sweep():
    account = FakeAccount([a_box("b", timedelta(minutes=50))])
    run_sweep(account, default_limit=40)
    assert account.deleted == ["b"]


def test_a_box_from_the_future_is_kept():
    account = FakeAccount([a_box("clock-skew", -timedelta(hours=1))])
    run_sweep(account)
    assert account.deleted == []


@pytest.mark.parametrize("stamp", ["20261399t250000z", "00000000t000000z", "20250230t120000z"])
def test_made_at_never_raises_on_an_impossible_date(stamp):
    server = {"id": "bad", "label": f"box-{stamp}-0123456789ab", "tags": ["box", f"box-made-{stamp}"]}
    assert box.made_at(server) is None
    assert box.marked_stamp(server) == stamp, "the mark is there; only its time is not a real date"


@pytest.mark.parametrize("server", [
    {"id": "bad-date", "label": "box-20261399t250000z-0123456789ab", "tags": ["box", "box-made-20261399t250000z"]},
    {"id": "bad-tags", "label": "box-20250101t000000z-0123456789ab", "tags": 5},
    {"id": "bad-label", "label": 7, "tags": ["box"]},
])
def test_one_bad_server_does_not_stop_the_sweep_and_is_named(server):
    old, young = a_box("box-old", timedelta(hours=3)), a_box("young", timedelta(minutes=5), "f" * 12)
    account = FakeAccount([old, young, server, *not_boxes()])
    res, out = run_sweep(account)
    assert account.deleted == ["box-old"] and res.deleted and len(res.kept) == 1
    assert server["id"] not in account.deleted and server["id"] in account.servers, "a server it cannot read is left"
    assert len(res.failed) == 1 and server["id"] in res.failed[0] and "left alone" in res.failed[0]
    assert res.not_boxes == len(not_boxes())


@pytest.mark.parametrize("bad_id", [["x"], {"a": 1}, 5])
def test_a_marked_server_with_an_id_that_is_not_text_is_named_and_the_sweep_goes_on(bad_id):
    """An id that is a list, dict or number must not raise out of sweep(), nor break the final sort (mixed ids)."""
    old = a_box("box-old", timedelta(hours=3))
    bad = {**a_box("x", timedelta(hours=3), "ba9876543210"), "id": bad_id}
    seen: list[list[str]] = []

    def runner(argv, timeout):
        if argv[2] == "list":
            return 0, json.dumps({"instances": [old, bad], "meta": {"links": {"next": ""}}}), ""
        seen.append(argv)
        return 0, "", ""

    res = sweep.sweep(box.Vultr(runner=runner), now=NOW, say=lambda _l: None, **FAST)
    assert len(res.failed) >= 1 and "could not read" in res.failed[0] and "left alone" in res.failed[0]
    assert all(bad_id != a for argv in seen for a in argv), "the unreadable server is never deleted"
    assert any("box-old" in argv for argv in seen), "the readable old box is still swept"


def test_the_notice_names_a_server_it_could_not_read():
    bad = {"id": "bad-date", "label": "box-20261399t250000z-0123456789ab",
           "tags": ["box", "box-made-20261399t250000z"]}
    code, poster = run_main(FakeAccount([a_box("box-old", timedelta(hours=3)), bad]))
    assert code == sweep.FAILED_TOLD and len(poster.sent) == 1
    text = poster.sent[0][1]
    assert "bad-date" in text and "20261399t250000z" in text and "not a real date" in text
    assert "box-old" in text and "Deleted 1 box" in text, "the rest of the sweep still ran"


def test_a_dry_run_deletes_nothing():
    account = FakeAccount([a_box("box-old", timedelta(hours=3))])
    res, said = run_sweep(account, dry_run=True)
    assert account.deleted == [] and "would delete" in said and res.deleted == []


def test_an_account_that_cannot_be_listed_deletes_nothing_and_fails():
    account = FakeAccount([a_box("box-old", timedelta(hours=3))], list_fails=True)
    res, said = run_sweep(account)
    assert account.deleted == [] and res.failed and "could not list" in res.failed[0]


def test_a_box_vultr_still_lists_is_not_called_gone():
    account = FakeAccount([a_box("stuck", timedelta(hours=3))], deletes=False)
    res, said = run_sweep(account)
    assert res.deleted == []
    assert res.failed and "NOT CONFIRMED GONE" in res.failed[0] and "vultr-cli instance delete stuck" in res.failed[0]
    assert account.deleted.count("stuck") >= 2, "the delete is tried again while waiting"


def test_a_failed_first_delete_is_tried_again():
    class Flaky(FakeAccount):
        def __call__(self, argv, timeout):
            if argv[2] == "delete" and "flaky" not in self.deleted:
                self.deleted.append("flaky")
                return 1, "", "Error: 500"
            return super().__call__(argv, timeout)
    account = Flaky([a_box("flaky", timedelta(hours=3))])
    res, said = run_sweep(account)
    assert "flaky" not in account.servers and len(res.deleted) == 1 and res.failed == []


def test_a_list_that_breaks_after_the_delete_is_not_called_gone():
    account = FakeAccount([a_box("box-old", timedelta(hours=3))], list_fails_after=1)
    res, _ = run_sweep(account)
    assert res.deleted == [] and "could not be listed" in res.failed[0]


# ---------------------------------------------------------------- telling Dom

def test_dom_is_told_of_each_box_deleted():
    old = a_box("box-old", timedelta(hours=3))
    account = FakeAccount([old, a_box("young", timedelta(minutes=5), "f" * 12), *not_boxes()])
    code, poster = run_main(account)
    assert code == 0 and len(poster.sent) == 1
    url, text, headers = poster.sent[0]
    assert url == "https://ntfy.example/topic"
    assert headers["Title"] == "Box sweep on hq-bot deleted 1"
    assert old["label"] in text and "box-old" in text and "Kept 1 box inside the limit" in text
    assert f"{len(not_boxes())} other servers left alone" in text


def test_nothing_deleted_tells_nothing():
    code, poster = run_main(FakeAccount([a_box("young", timedelta(minutes=5)), *not_boxes()]))
    assert code == 0 and poster.sent == []


def test_a_failure_is_told_and_exits_3():
    code, poster = run_main(FakeAccount([a_box("box-old", timedelta(hours=3))], list_fails=True))
    assert code == sweep.FAILED_TOLD == 3
    assert poster.sent[0][2]["Title"] == "Box sweep on hq-bot FAILED" and poster.sent[0][2]["Priority"] == "high"
    assert "could not list" in poster.sent[0][1]
    assert "left alone" not in poster.sent[0][1], "an account it could not list is not said to be untouched"


def test_a_box_not_confirmed_gone_is_told_with_the_command_to_delete_it():
    code, poster = run_main(FakeAccount([a_box("stuck", timedelta(hours=3))], deletes=False))
    assert code == 3 and "vultr-cli instance delete stuck" in poster.sent[0][1]


def test_a_notice_that_cannot_be_sent_exits_1():
    code, _ = run_main(FakeAccount([a_box("box-old", timedelta(hours=3))]), poster=Poster(fails=True))
    assert code == 1, "a delete Dom did not hear about is a failure, so systemd's alert tries again"
    code, _ = run_main(FakeAccount([], list_fails=True), poster=Poster(fails=True))
    assert code == 1


@pytest.mark.parametrize("url", [None, "", "  ", "https://ntfy.sh/replace-with-a-long-random-topic",
                                 "ntfy.sh/no-scheme"])
def test_no_usable_notify_url_fails_at_start_before_any_delete(monkeypatch, capsys, url):
    monkeypatch.delenv(sweep.NOTIFY_ENV, raising=False)
    if url is not None:
        monkeypatch.setenv(sweep.NOTIFY_ENV, url)
    account, poster = FakeAccount([a_box("o", timedelta(hours=3))]), Poster()
    code = sweep.main(["sweep"], vultr=box.Vultr(runner=account), poster=poster, now=NOW, **FAST)
    assert code == 1 and poster.sent == []
    assert account.calls == [] and "o" in account.servers, "nothing is listed or deleted without a way to tell Dom"
    err = capsys.readouterr().err
    assert "FAILED" in err and sweep.NOTIFY_ENV in err and "/etc/box-sweep/env" in err


@pytest.mark.parametrize("url", ["HTTPS://ntfy.sh/abc", "Http://ntfy.sh/abc"])
def test_the_url_scheme_is_accepted_in_any_case(url):
    assert sweep.notify_problem(url) is None


def test_a_server_whose_tags_is_a_string_is_not_read_as_marked():
    """`"box" in "box box-made-T"` is true for a string; the tags must be a list, else the server is named, not swept."""
    stamp = "20250101t000000z"
    server = {"id": "str-tags", "label": f"box-{stamp}-0123456789ab", "tags": f"box box-made-{stamp}"}
    assert box.made_at(server) is None
    with pytest.raises(TypeError):
        box.marked_stamp(server)
    account = FakeAccount([server])
    res, _ = run_sweep(account)
    assert account.deleted == [] and len(res.failed) == 1 and "str-tags" in res.failed[0]


def test_a_dry_run_needs_no_notify_url(monkeypatch):
    monkeypatch.delenv(sweep.NOTIFY_ENV, raising=False)
    account = FakeAccount([a_box("o", timedelta(hours=3))])
    assert sweep.main(["sweep", "--dry-run"], vultr=box.Vultr(runner=account), poster=Poster(), now=NOW, **FAST) == 0
    assert account.deleted == []


@pytest.mark.parametrize("url", [None, "", "https://ntfy.sh/replace-with-a-long-random-topic"])
def test_an_alert_with_no_usable_notify_url_says_so_plainly(monkeypatch, capsys, url):
    monkeypatch.delenv(sweep.NOTIFY_ENV, raising=False)
    monkeypatch.delenv("MONITOR_EXIT_STATUS", raising=False)
    if url is not None:
        monkeypatch.setenv(sweep.NOTIFY_ENV, url)
    poster = Poster()
    assert sweep.main(["alert"], poster=poster) == 1 and poster.sent == []
    err = capsys.readouterr().err
    assert "COULD NOT TELL DOM" in err and sweep.NOTIFY_ENV in err and "/etc/box-sweep/env" in err


def test_the_notify_url_and_token_come_from_the_environment(monkeypatch):
    monkeypatch.setenv(sweep.NOTIFY_ENV, "https://ntfy.example/from-env")
    monkeypatch.setenv(sweep.NOTIFY_TOKEN_ENV, "tk_fake")
    poster = Poster()
    sweep.main(["sweep"], vultr=box.Vultr(runner=FakeAccount([a_box("o", timedelta(hours=3))])),
               poster=poster, now=NOW, **FAST)
    assert poster.sent[0][0] == "https://ntfy.example/from-env"
    assert poster.sent[0][2]["Authorization"] == "Bearer tk_fake"


def test_a_missing_key_or_tool_is_a_failure_dom_hears_about(monkeypatch):
    monkeypatch.delenv("VULTR_API_KEY", raising=False)
    poster = Poster()
    code = sweep.main(["sweep", "--notify-url", "https://ntfy.example/t", "--host", "hq-bot"], poster=poster)
    assert code == 3 and "VULTR_API_KEY is not set" in poster.sent[0][1]


def test_a_dry_run_tells_nothing():
    code, poster = run_main(FakeAccount([a_box("box-old", timedelta(hours=3))]), args=["--dry-run"])
    assert code == 0 and poster.sent == []


@pytest.mark.parametrize("status,result,sends", [("3", "exit-code", False), ("1", "exit-code", True),
                                                 ("", "timeout", True), ("", "", True)])
def test_the_alert_tells_dom_unless_the_sweep_already_did(monkeypatch, status, result, sends):
    monkeypatch.setenv("MONITOR_EXIT_STATUS", status)
    monkeypatch.setenv("MONITOR_SERVICE_RESULT", result)
    poster = Poster()
    code = sweep.main(["alert", "--notify-url", "https://ntfy.example/t", "--host", "hq-bot"], poster=poster)
    assert code == 0 and bool(poster.sent) is sends
    if sends:
        assert poster.sent[0][2]["Title"] == "Box sweep on hq-bot FAILED" and "journalctl" in poster.sent[0][1]


def test_an_alert_that_cannot_be_sent_exits_1_and_says_so_plainly(monkeypatch, capsys):
    monkeypatch.delenv("MONITOR_EXIT_STATUS", raising=False)
    assert sweep.main(["alert", "--notify-url", "https://ntfy.example/t"], poster=Poster(fails=True)) == 1
    err = capsys.readouterr().err
    assert "COULD NOT TELL DOM" in err and "network is unreachable" in err


# ---------------------------------------------------------------- the per-box limit in box.py

def test_the_limit_tag_is_written_and_read():
    label, tags = box.mark(NOW, "0123456789ab", 300)
    assert tags == ["box", "box-made-20261208t180000z", "box-limit-300m"]
    assert box.made_at({"label": label, "tags": tags}) == NOW, "a limit tag does not break the mark"
    assert box.limit_of({"tags": tags}) == 300
    assert box.mark(NOW, "0123456789ab")[1] == ["box", "box-made-20261208t180000z"]
    assert box.limit_of({"tags": ["box"]}) is None
    assert box.limit_of({"tags": ["box-limit-0m", "box-limit-x"]}) is None
    assert box.limit_of({"tags": ["box-limit-90m", "box-limit-30m"]}) == 30, "the shortest wins"
    assert box.limit_of({"tags": ["box-limit-999999m"]}) == box.MAX_LIMIT_MIN


def test_a_job_whose_timeouts_need_longer_gets_its_own_limit():
    assert box.box_limit(None, up_timeout=900, cmd_timeout=1800) is None, "the defaults fit in two hours"
    assert box.box_limit(None, up_timeout=900, cmd_timeout=4 * 3600) == 259 + 15  # (900 + 14400 + 180 + 45) s, rounded up, plus the margin
    assert box.box_limit(600, up_timeout=900, cmd_timeout=1800) == 600


@pytest.mark.parametrize("limit,cmd", [(30, 1800), (2000, 1800), (None, 30 * 3600)])
def test_a_limit_shorter_than_the_job_or_past_a_day_rents_nothing(limit, cmd):
    account = FakeAccount()
    with pytest.raises(box.BoxError):
        box.run_box("true", vultr=box.Vultr(runner=account), limit=limit, cmd_timeout=cmd, up_timeout=900)
    assert account.calls == [], "nothing was asked of Vultr"


def test_run_box_writes_the_limit_tag_on_the_box():
    seen = {}

    def runner(argv, timeout):
        if argv[2] == "create":
            seen["tags"] = argv[argv.index("--tags") + 1]
            return 1, "", "Error: refused for the test"
        return 0, json.dumps({"instances": [], "meta": {"links": {"next": ""}}}), ""
    box.run_box("true", vultr=box.Vultr(runner=runner), make_keys=_fake_keys, limit=300, cmd_timeout=60,
                up_timeout=60, poll=0.01, gone_timeout=0.1, unseen_wait=0.01, out=_Null(), err=_Null(), now=NOW,
                token="0123456789ab")
    assert seen["tags"] == "box,box-made-20261208t180000z,box-limit-300m"


def test_box_py_refuses_a_short_limit_before_renting(monkeypatch, capsys):
    monkeypatch.setattr(box.shutil, "which", lambda t: f"/usr/bin/{t}")
    monkeypatch.setenv("VULTR_API_KEY", "fake")
    monkeypatch.setattr(box, "run_box", lambda *a, **k: pytest.fail("nothing may be rented"))
    assert box.main(["run", "--cmd", "true", "--limit", "10"]) == 2
    assert "Nothing was rented" in capsys.readouterr().err


# ---------------------------------------------------------------- the schedule

def test_the_systemd_units_run_the_sweep_hourly_and_alert_on_failure():
    units = HERE / "systemd"
    service = (units / "box-sweep.service").read_text()
    timer = (units / "box-sweep.timer").read_text()
    alert = (units / "box-sweep-alert.service").read_text()
    assert "OnFailure=box-sweep-alert.service" in service
    assert re.search(r"^ExecStart=/usr/bin/doppler run .*-- /usr/bin/python3 /srv/box-sweep/sweep.py sweep$",
                     service, re.M)
    assert "ExecStart=/usr/bin/python3 /srv/box-sweep/sweep.py alert" in alert
    assert "OnCalendar=hourly" in timer and "Persistent=true" in timer and "WantedBy=timers.target" in timer
    for text in (service, alert):
        assert "User=box-sweep" in text and "EnvironmentFile=/etc/box-sweep/env" in text
        unit = text.split("[Service]")[0]
        assert "Wants=network-online.target" in unit and "After=network-online.target" in unit, "both send over HTTPS"
    env = (units / "env.example").read_text()
    assert "DOPPLER_TOKEN=" in env and f"{sweep.NOTIFY_ENV}=" in env


def test_the_sweep_runs_as_a_script_from_its_install_folder(tmp_path):
    for name in ("box.py", "sweep.py"):
        (tmp_path / name).write_bytes((HERE / name).read_bytes())
    r = subprocess.run([sys.executable, str(tmp_path / "sweep.py"), "--help"], capture_output=True, text=True,
                       timeout=60, cwd=str(tmp_path.parent))
    assert r.returncode == 0 and "--default-limit" in r.stdout


class _Null:
    def write(self, s):
        return len(s)

    def flush(self):
        pass


def _fake_keys(work: Path) -> box.Keys:
    ck = work / "client_ed25519"
    ck.write_text("FAKE CLIENT KEY\n", encoding="utf-8")
    return box.Keys(host_private="FAKE\n", host_public="ssh-ed25519 AAAAFAKE box", client_key=ck,
                    client_public="ssh-ed25519 AAAAFAKECLIENT box")


def test_skill_md_keeps_the_systemd_251_note_and_names_hq_bots_release():
    text = (HERE / "SKILL.md").read_text()
    assert "systemd 251 or later" in text and "Ubuntu 26.04.1" in text
