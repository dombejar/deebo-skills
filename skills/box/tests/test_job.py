"""job.py (HQ #215) against a fake Vultr, a fake box and a fake GitHub. No test rents a box or calls GitHub.

The fake Vultr account and the fake box come from test_box.py: the box is a local bash with a HOME that stands for
the box's own disk. The fake GitHub has two halves, as the real one does:
- git: a bare repo on this machine, which the box clones from and pushes to (`file://`);
- the API: a small HTTP server on 127.0.0.1, which the starting machine's pre-check and the box's pull request call
  both use. It answers only to the fake token, and covers only the repos the test names.
The agent is a fake `claude` on the box's PATH, which commits, fails or hangs as each test asks. It runs through the
real box-agent program (job.AGENT_RUNNER), started by a fake `sudo` that allows only that program as the user `agent`
and, like the real one, resets the environment and sets HOME to agent's own home (here a second folder). The fake
sudo cannot change the user, so these tests show what the script asks of sudo, not that Linux keeps the two users
apart: that is the real sudo's and the kernel's part.
"""
from __future__ import annotations

import base64
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))
import box  # noqa: E402
import job  # noqa: E402
from test_box import FAST, FakeAccount, FakeSsh, fake_keys  # noqa: E402

pytestmark = pytest.mark.skipif(not all(shutil.which(t) for t in ("bash", "base64", "git", "timeout")),
                                reason="needs bash, git and timeout")

GH_TOKEN = "fake-gh-token-215-" + "z9x8c7v6b5n4"  # made up; the test looks for it everywhere
OAUTH = "fake-oauth-215-not-real"
REPO = "acme/scratch"
OTHER = "acme/not-covered"
GIT_ENV = {"GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.invalid",
           "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.invalid"}


def git(*args, cwd=None) -> str:
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, env={**os.environ, **GIT_ENV})
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


class FakeGitHub:
    """The GitHub API for a few bare repos. Answers only to `Bearer <GH_TOKEN>`."""

    def __init__(self, root: Path, covered: set[str]):
        self.root, self.covered = root, covered
        self.requests: list[dict] = []
        self.pulls: list[dict] = []
        self.fail_pr: list[int] = []  # statuses to answer the next pull request POSTs with, one each
        self.lose_pr_answers = 0      # make this many pull requests, but answer 502 as if the answer was lost
        gh = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _answer(self, status, data):
                raw = json.dumps(data).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _handle(self, method):
                n = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(n) or b"null") if n else None
                gh.requests.append({"method": method, "path": self.path, "auth": self.headers.get("Authorization"),
                                    "body": body})
                self._answer(*gh.answer(method, self.path, self.headers.get("Authorization"), body))

            def do_GET(self):
                self._handle("GET")

            def do_POST(self):
                self._handle("POST")

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    def bare(self, repo: str) -> Path:
        return self.root / f"{repo}.git"

    def rev(self, repo: str, ref: str) -> str | None:
        r = subprocess.run(["git", "rev-parse", "--verify", "-q", f"{ref}^{{commit}}"], cwd=self.bare(repo),
                           capture_output=True, text=True)
        return r.stdout.strip() if r.returncode == 0 else None

    def answer(self, method, path, auth, body):
        if auth != f"Bearer {GH_TOKEN}":
            return 401, {"message": "Bad credentials"}
        parts = path.split("?")[0].strip("/").split("/")
        if parts[0] != "repos" or len(parts) < 3:
            return 404, {"message": "Not Found"}
        repo = f"{parts[1]}/{parts[2]}"
        if repo not in self.covered or not self.bare(repo).exists():
            return 404, {"message": "Not Found"}
        rest = parts[3:]
        if method == "GET" and not rest:
            return 200, {"full_name": repo, "default_branch": "main", "permissions": {"pull": True, "push": True}}
        if method == "GET" and rest[0] == "commits":
            sha = self.rev(repo, "/".join(rest[1:]))
            return (200, {"sha": sha}) if sha else (422, {"message": "No commit found"})
        if method == "GET" and rest[0] == "branches":
            name = "/".join(rest[1:])
            return (200, {"name": name}) if self.rev(repo, f"refs/heads/{name}") else (404, {"message": "Branch not found"})
        if method == "GET" and rest == ["pulls"]:
            query = dict(p.split("=", 1) for p in path.split("?", 1)[1].split("&")) if "?" in path else {}
            head = query.get("head", "").replace("%3A", ":").replace("%2F", "/")
            return 200, [{"html_url": f"https://github.example/{repo}/pull/{i + 1}"}
                         for i, pr in enumerate(self.pulls) if f"{repo.split('/')[0]}:{pr['head']}" == head]
        if method == "POST" and rest == ["pulls"]:
            if self.fail_pr:
                return self.fail_pr.pop(0), {"message": "Server Error"}
            if not self.rev(repo, f"refs/heads/{body['head']}"):
                return 422, {"message": "Validation Failed", "errors": [{"field": "head", "code": "invalid"}]}
            if len(body["body"]) > 65536:
                return 422, {"message": "Validation Failed", "errors": [{"field": "body", "code": "custom",
                                                                         "message": "body is too long"}]}
            if any(pr["head"] == body["head"] for pr in self.pulls):
                return 422, {"message": "Validation Failed", "errors": [{"resource": "PullRequest", "code": "custom",
                             "message": f"A pull request already exists for {repo.split('/')[0]}:{body['head']}."}]}
            self.pulls.append(dict(body, repo=repo))
            n = len(self.pulls)
            if self.lose_pr_answers:
                self.lose_pr_answers -= 1
                return 502, {"message": "Bad Gateway"}
            return 201, {"number": n, "html_url": f"https://github.example/{repo}/pull/{n}"}
        return 404, {"message": "Not Found"}


FAKE_CLAUDE = r'''#!/bin/bash
# A fake Claude Code on the fake box. It notes how it was started, then acts as FAKE_CLAUDE says.
printf '%s\0' "$@" > "$FAKE_LOGS/claude-args.txt"
readlink /proc/self/fd/0 > "$FAKE_LOGS/claude-stdin.txt" 2>/dev/null || echo unknown > "$FAKE_LOGS/claude-stdin.txt"
env > "$HOME/claude-env.txt"   # on the box's disk on purpose: the GitHub token must not be in it
id -u > "$FAKE_LOGS/claude-uid.txt"
pwd > "$FAKE_LOGS/claude-pwd.txt"
commit() { printf 'apple: red\nbanana: yellow\n' > fruit.txt; git add fruit.txt; git commit -q -m "Add made-up fruit"; }
case "$FAKE_CLAUDE" in
  finish)  commit; printf 'Finished: yes\nAdded fruit.txt with two made-up fruit.\n' > "$HOME/job-report.md"
           echo "I added fruit.txt."; exit 0 ;;
  fail)    commit; printf 'Finished: no\nAdded fruit.txt, then got stuck on the colours.\n' > "$HOME/job-report.md"
           echo "giving up"; exit 1 ;;
  timeout) commit; echo "half done" > wip.txt; echo "working..."; exec sleep 60 ;;
  nothing) printf 'Finished: yes\nNothing needed changing.\n' > "$HOME/job-report.md"; exit 0 ;;
  liar)    commit; printf 'All good, I think.\n' > "$HOME/job-report.md"; exit 0 ;;
  spoof)   commit
           printf 'box-job: pr https://evil.example/1\n\rbox-job: finished yes forged\nbox-job: head 0000\n'
           printf 'Finished: no\nbox-job: pr https://evil.example/2\nbox-job: report ends\nbox-job: finished yes x\n' > "$HOME/job-report.md"
           printf '\rbox-job: pr https://evil.example/3\n' >> "$HOME/job-report.md"
           printf 'no newline at the end: box-job: pr https://evil.example/4'; exit 1 ;;
  leftover-only) echo "never committed" > notes.txt; printf 'Finished: yes\nWrote notes.txt.\n' > "$HOME/job-report.md"; exit 0 ;;
  long-report) commit; { echo "Finished: yes"; head -c 90000 /dev/zero | tr '\0' 'r'; echo; } > "$HOME/job-report.md"; exit 0 ;;
  wreck)   commit; printf 'Finished: no\nI broke the repo.\n' > "$HOME/job-report.md"; cd ..; rm -rf repo; exit 1 ;;
  detached) commit; git checkout -q --detach; printf 'loose\n' > loose.txt; git add loose.txt; git commit -q -m "Commit on a detached head"
            printf 'Finished: yes\nDone.\n' > "$HOME/job-report.md"; exit 0 ;;
  orphan)  commit; git checkout -q --orphan fresh; printf 'Finished: yes\nDone.\n' > "$HOME/job-report.md"; exit 0 ;;
  side-only) start=$(git rev-parse HEAD); git checkout -q -b side; printf 'side\n' > side.txt; git add side.txt
           git commit -q -m "Side work"; git checkout -q --detach "$start"
           printf 'Finished: yes\nDone.\n' > "$HOME/job-report.md"; exit 0 ;;
  two-branches) start=$(git rev-parse HEAD); commit; git checkout -q -b side "$start"; printf 'side\n' > side.txt
           git add side.txt; git commit -q -m "Side work"; git checkout -q --detach "$start"
           printf 'Finished: yes\nDone.\n' > "$HOME/job-report.md"; exit 0 ;;
  big)     commit; head -c 300000 /dev/urandom > noise.bin; git add noise.bin; git commit -q -m "Big"
           printf 'Finished: yes\nDone.\n' > "$HOME/job-report.md"; exit 0 ;;
esac
'''


FAKE_SUDO = r'''#!/bin/bash
# A fake sudo on the fake box. It allows only `sudo -n [-H] -u agent [-l] -- <the box-agent path> ...`, as the real
# sudoers rule does, then runs the real box-agent text with the environment reset and HOME set to agent's home. It
# cannot change the user, so `stop` (kill every process of agent's) is noted, not run: run as this user, it would kill
# the test itself.
printf '%s\0' "$@" >> "$FAKE_LOGS/sudo-argv.log"; printf '\036' >> "$FAKE_LOGS/sudo-argv.log"
list=0 user=
while [ $# -gt 0 ]; do
  case "$1" in
    -n|-H) shift ;;
    -l) list=1; shift ;;
    -u) user=$2; shift 2 ;;
    --) shift; break ;;
    *) echo "fake sudo: unexpected option $1" >&2; exit 1 ;;
  esac
done
if [ "$user" != agent ] || [ "${1:-}" != "$FAKE_RUNNER_PATH" ]; then echo "sudo: a password is required" >&2; exit 1; fi
if [ "$list" = 1 ]; then echo "$1"; exit 0; fi
shift
if [ "${1:-}" = stop ]; then echo stop >> "$FAKE_LOGS/agent-stops.log"; exit 0; fi
exec env -i HOME="$FAKE_AGENT_HOME" PATH="$FAKE_BIN:/usr/local/bin:/usr/bin:/bin" LANG=C.UTF-8 FAKE_UID=1001 \
  FAKE_LOGS="$FAKE_LOGS" FAKE_CLAUDE="$FAKE_CLAUDE" GIT_CONFIG_GLOBAL="$GIT_CONFIG_GLOBAL" GIT_CONFIG_NOSYSTEM=1 \
  FAKE_GIT_HANG="${FAKE_AGENT_GIT_HANG:-}" \
  bash "$FAKE_RUNNER" "$@"
'''


def logging_wrapper(real: str, log: Path) -> str:
    """A stand-in for a box tool that writes its command line to a log off the box's disk, then runs the real one.
    When FAKE_GIT_HANG names a word on its command line (`push`, `clone`, `-A`), it hangs instead, as a stalled
    connection or a slow disk would, holding no pipe of its caller's."""
    hang = ('if [ -n "${FAKE_GIT_HANG:-}" ]; then for a in "$@"; do [ "$a" = "$FAKE_GIT_HANG" ] && '
            'exec sleep 30 </dev/null >/dev/null 2>&1; done; fi\n')
    return f'#!/bin/bash\nprintf "%s\\0" "$0" "$@" >> {log}\nprintf "\\n" >> {log}\n{hang}exec {real} "$@"\n'


@pytest.fixture
def jw(tmp_path, monkeypatch):
    """A job world: fake Vultr, fake box, fake GitHub with REPO covered and OTHER not, fake agent."""
    home = tmp_path / "the-box-disk"
    home.mkdir()
    agent_home = tmp_path / "the-agent-home"
    agent_home.mkdir()
    box_tmp = tmp_path / "the-box-tmp"
    box_tmp.mkdir()
    runner = tmp_path / "box-agent"
    runner.write_text(job.AGENT_RUNNER)
    bin_dir = tmp_path / "fake-bin"
    bin_dir.mkdir()
    logs = tmp_path / "logs"
    logs.mkdir()
    here = tmp_path / "starting-machine"
    (here / "tmp").mkdir(parents=True)
    for name, text in {
        "id": '#!/bin/bash\nif [ "$1" = "-u" ]; then echo "$FAKE_UID"; else echo "uid=$FAKE_UID"; fi\n',
        "claude": FAKE_CLAUDE,
        "sudo": FAKE_SUDO,
        "git": logging_wrapper(shutil.which("git"), logs / "box-argv.log"),
        "python3": logging_wrapper(shutil.which("python3"), logs / "box-argv.log"),
    }.items():
        (bin_dir / name).write_text(text)
        (bin_dir / name).chmod(0o755)
    # "GitHub": two bare repos with one commit each
    root = tmp_path / "github"
    seed = tmp_path / "seed"
    seed.mkdir()
    git("init", "-q", "-b", "main", cwd=seed)
    (seed / "README.md").write_text("A scratch repo with made-up data.\n")
    git("add", "README.md", cwd=seed)
    git("commit", "-q", "-m", "Start", cwd=seed)
    for repo in (REPO, OTHER):
        (root / repo).parent.mkdir(parents=True, exist_ok=True)
        git("clone", "-q", "--bare", str(seed), str(root / f"{repo}.git"))
    gh = FakeGitHub(root, covered={REPO})

    monkeypatch.setattr(tempfile, "tempdir", str(here / "tmp"))
    monkeypatch.chdir(here)
    # The fake box inherits this process's environment. A real box has no GitHub credential but the one the job
    # sends, so none of this machine's leaks in.
    for name in ("GITHUB_TOKEN", "GH_TOKEN", "GITHUB_TOKEN_BOX", "GIT_ASKPASS", "SSH_ASKPASS"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("FAKE_LOGS", str(logs))
    monkeypatch.setenv("FAKE_BIN", str(bin_dir))
    monkeypatch.setenv("FAKE_AGENT_HOME", str(agent_home))
    monkeypatch.setenv("FAKE_RUNNER", str(runner))
    monkeypatch.setenv("FAKE_RUNNER_PATH", job.AGENT_RUNNER_PATH)
    monkeypatch.setenv("TMPDIR", str(box_tmp))
    monkeypatch.setenv("FAKE_CLAUDE", "finish")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "no-global-gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    FakeSsh.argvs, FakeSsh.seen_files = [], {}
    FakeSsh.probe_ok, FakeSsh.as_root, FakeSsh.interrupt = True, False, False

    def go(job_text="Add a file of made-up fruit.", *, repo=REPO, commit="main", account=None, agent_timeout=20,
           box_extra=None, **kw):
        account = account or FakeAccount()
        out, err = io.StringIO(), io.StringIO()
        box_opts = dict(FAST, vultr=box.Vultr(runner=account), make_keys=fake_keys,
                        ssh_class=lambda *a: FakeSsh(*a, home=home, bin_dir=bin_dir), **(box_extra or {}))
        res = job.run_job(repo, commit, job_text, github=job.GitHub(GH_TOKEN, api=gh.url),
                          secrets={"GITHUB_TOKEN_BOX": GH_TOKEN, "CLAUDE_CODE_OAUTH_TOKEN": OAUTH},
                          agent_timeout=agent_timeout, git_base=f"file://{root}", api_base=gh.url,
                          retry_pause=0, save_dir=here, box_opts=box_opts, out=out, err=err, **kw)
        return res, out.getvalue(), err.getvalue(), account
    go.home, go.here, go.logs, go.gh, go.root, go.tmp = home, here, logs, gh, root, tmp_path
    go.agent_home, go.box_tmp, go.seed = agent_home, box_tmp, seed
    go.start = gh.rev(REPO, "main")
    yield go
    gh.close()


def branch_log(jw, res) -> list[str]:
    """The commits on the branch the box pushed, newest first, as `subject`."""
    return git("log", "--format=%s", f"refs/heads/{res.branch}", cwd=jw.gh.bare(REPO)).splitlines()


# ---------------------------------------------------------------- the three endings: commits always come back

def test_a_job_that_finishes_comes_back_as_a_pull_request_and_no_box_is_left(jw):
    res, out, err, account = jw()
    assert res.code == job.OK, out + err
    assert res.finished is True and res.pr_url == "https://github.example/acme/scratch/pull/1"
    assert res.box.gone is True and account.ours() == [] and account.deleted == ["made-1"]
    # the box was made with the second user and the one program box may run as it
    create = next(c for c in account.calls if c[2] == "create")
    ud = create[create.index("--userdata") + 1]
    assert base64.b64encode(job.AGENT_RUNNER.encode()).decode() in ud
    assert f"box ALL=(agent) NOPASSWD: {job.AGENT_RUNNER_PATH}" in ud
    # the agent's commit is on the pushed branch, on top of the starting commit
    assert branch_log(jw, res) == ["Add made-up fruit", "Start"]
    assert git("rev-parse", f"refs/heads/{res.branch}~1", cwd=jw.gh.bare(REPO)) == jw.start
    # the pull request: from that branch into the default branch, with the report
    pr = jw.gh.pulls[0]
    assert pr["head"] == res.branch and pr["base"] == "main"
    assert not pr["title"].startswith("[unfinished]")
    assert "Added fruit.txt with two made-up fruit." in pr["body"] and "Finished: yes" in pr["body"]
    assert "Add a file of made-up fruit." in pr["body"]
    # the report on this machine says what the agent did and that it finished
    assert "job: finished: yes" in out and "job: pull request: https://github.example/acme/scratch/pull/1" in out
    assert "Added fruit.txt with two made-up fruit." in out


def test_a_job_that_fails_still_brings_back_its_commits(jw, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE", "fail")
    res, out, err, account = jw()
    assert res.code == job.UNFINISHED, out + err
    assert res.finished is False and "exited 1" in res.why
    assert branch_log(jw, res) == ["Add made-up fruit", "Start"]
    pr = jw.gh.pulls[0]
    assert pr["title"].startswith("[unfinished]") and "Finished: no" in pr["body"]
    assert "got stuck on the colours" in pr["body"]
    assert "job: finished: no (the agent exited 1)" in out
    assert res.box.gone and account.ours() == []


def test_a_job_that_runs_out_of_time_still_brings_back_its_commits_and_its_unsaved_work(jw, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE", "timeout")
    res, out, err, account = jw(agent_timeout=1)
    assert res.code == job.UNFINISHED, out + err
    assert res.finished is False and "ran out of time after 1 s" in res.why
    # its commit, and the file it had not committed yet, both came back
    assert branch_log(jw, res) == [job.LEFTOVER_SUBJECT, "Add made-up fruit", "Start"]
    assert git("show", f"refs/heads/{res.branch}:wip.txt", cwd=jw.gh.bare(REPO)) == "half done"
    pr = jw.gh.pulls[0]
    assert pr["title"].startswith("[unfinished]") and "ran out of time" in pr["body"]
    assert "(The agent wrote no report.)" in pr["body"]
    assert res.box.gone and account.ours() == []
    assert res.box.seconds < 30


def test_a_job_with_no_commits_still_opens_a_pull_request_that_carries_the_report(jw, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE", "nothing")
    res, out, err, account = jw()
    assert res.code == job.OK and res.pr_url, out + err
    assert branch_log(jw, res) == [job.EMPTY_SUBJECT, "Start"]
    assert "Nothing needed changing." in jw.gh.pulls[0]["body"]


def test_a_report_that_does_not_say_finished_counts_as_unfinished(jw, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE", "liar")
    res, out, err, account = jw()
    assert res.code == job.UNFINISHED and res.finished is False
    assert "does not say it finished" in res.why


def refuse_pushes(jw, times: int | None = None):
    """GitHub refuses pushes: every one, or the first `times`."""
    hook = jw.gh.bare(REPO) / "hooks" / "pre-receive"
    count = jw.tmp / "pushes-refused"
    limit = "" if times is None else f'[ "$(wc -l < {count})" -gt {times} ] && exit 0\n'
    hook.write_text(f"#!/bin/sh\necho x >> {count}\n{limit}echo 'push refused by the test' >&2\nexit 1\n")
    hook.chmod(0o755)
    return count


def test_a_branch_that_cannot_be_pushed_comes_back_to_this_machine_as_a_bundle(jw):
    count = refuse_pushes(jw)
    res, out, err, account = jw()
    assert res.code == job.NO_PR and res.pr_url is None, out + err
    assert "could not push" in res.why
    assert "job: no pull request came back" in out
    assert jw.gh.pulls == []
    assert res.box.gone and account.ours() == []
    # it tried three times, then brought the work back: the commit's sha and a bundle file here
    assert len(count.read_text().split()) == 3
    assert res.head and f"job: commit: {res.head}" in out
    assert res.saved == jw.here / (res.branch.replace("/", "-") + ".bundle") and res.saved.exists()
    assert f"job: the work is saved here: {res.saved}" in out and f"{res.branch}:{res.branch}" in out
    assert "bundle-data" not in out  # the bundle's base64 went to the file, not the screen
    # the bundle holds the agent's commit, at that sha, on top of the starting commit
    clone = jw.tmp / "a-clone-here"
    git("clone", "-q", str(jw.gh.bare(REPO)), str(clone))
    git("fetch", "-q", str(res.saved), f"{res.branch}:{res.branch}", cwd=clone)
    assert git("rev-parse", res.branch, cwd=clone) == res.head
    assert git("log", "--format=%s", res.branch, cwd=clone).splitlines() == ["Add made-up fruit", "Start"]


def test_a_push_that_fails_once_is_tried_again(jw):
    count = refuse_pushes(jw, times=1)
    res, out, err, account = jw()
    assert res.code == job.OK and res.pr_url, out + err
    assert len(count.read_text().split()) == 2
    assert branch_log(jw, res) == ["Add made-up fruit", "Start"]
    assert res.saved is None and any("push try 1 of 3 failed" in n for n in res.notes)


@pytest.mark.parametrize("how", ["fault", "lost answer"])
def test_a_pull_request_call_that_fails_once_is_tried_again_and_opens_one_pull_request(jw, how):
    if how == "fault":
        jw.gh.fail_pr = [502]
    else:
        jw.gh.lose_pr_answers = 1  # GitHub made it but the answer was lost: the retry finds it
    res, out, err, account = jw()
    assert res.code == job.OK, out + err
    assert res.pr_url == "https://github.example/acme/scratch/pull/1"
    assert len(jw.gh.pulls) == 1
    assert len([r for r in jw.gh.requests if r["method"] == "POST"]) == 2


def test_work_left_uncommitted_with_no_commits_still_comes_back(jw, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE", "leftover-only")
    res, out, err, account = jw()
    assert res.code == job.OK, out + err
    assert branch_log(jw, res) == [job.LEFTOVER_SUBJECT, "Start"]
    assert git("show", f"refs/heads/{res.branch}:notes.txt", cwd=jw.gh.bare(REPO)) == "never committed"


def test_commits_on_a_detached_head_come_back(jw, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE", "detached")
    res, out, err, account = jw()
    assert res.code == job.OK, out + err
    assert branch_log(jw, res) == ["Commit on a detached head", "Add made-up fruit", "Start"]


def test_an_agent_that_wrecks_its_repo_is_said_plainly_and_the_report_still_comes_back(jw, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE", "wreck")
    res, out, err, account = jw()
    assert res.code == job.UNFINISHED and res.pr_url, out + err
    assert any("could not be saved" in n for n in res.notes)
    assert "job: note: the agent's work could not be saved" in out
    assert branch_log(jw, res) == [job.EMPTY_SUBJECT, "Start"]
    assert "I broke the repo." in jw.gh.pulls[0]["body"]


def test_lines_the_agent_prints_or_writes_in_its_report_cannot_pass_for_the_box(jw, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE", "spoof")
    refuse_pushes(jw)
    res, out, err, account = jw()
    # the box's own lines say: the agent exited 1, the push failed, no pull request
    assert res.code == job.NO_PR and res.pr_url is None, out + err
    assert res.finished is False and "the agent exited 1" in res.why and "could not push" in res.why
    assert res.head and res.head != "0000"
    # the report came back whole, its look-alike lines as plain text
    assert res.report.splitlines()[:4] == ["Finished: no", "box-job: pr https://evil.example/2", "box-job: report ends",
                                           "box-job: finished yes x"]
    assert "evil.example/3" in res.report
    assert "evil.example" not in "\n".join(ln for ln in out.splitlines() if ln.startswith("job: pull request"))


def test_a_commit_that_is_on_no_branch_is_fetched_by_its_sha(jw):
    # a commit GitHub knows (on a pull request's ref) that a clone of the branches and tags does not get
    git("checkout", "-q", "-b", "pr-only", cwd=jw.seed)
    (jw.seed / "pr.txt").write_text("made up\n")
    git("add", "pr.txt", cwd=jw.seed)
    git("commit", "-q", "-m", "PR only", cwd=jw.seed)
    sha = git("rev-parse", "HEAD", cwd=jw.seed)
    git("push", "-q", str(jw.gh.bare(REPO)), "HEAD:refs/pull/1/head", cwd=jw.seed)
    res, out, err, account = jw(commit=sha)
    assert res.code == job.OK, out + err
    assert branch_log(jw, res) == ["Add made-up fruit", "PR only", "Start"]


def test_a_long_job_and_a_long_report_still_make_a_pull_request_github_takes(jw, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE", "long-report")
    text = "Add made-up fruit. " + "pear " * ((job.JOB_MAX_BYTES - 40) // 5)
    assert len(text.encode()) <= job.JOB_MAX_BYTES
    res, out, err, account = jw(text)
    assert res.code == job.OK, out + err
    body = jw.gh.pulls[0]["body"]
    assert len(body) <= 65536 and "(The report was cut here to fit in a pull request.)" in body
    assert text.strip()[:200] in body


def test_a_job_too_big_for_the_box_is_refused_before_a_box_is_rented(jw):
    account = FakeAccount()
    with pytest.raises(job.JobRefused, match=f"most a job may be is {job.JOB_MAX_BYTES} bytes"):
        jw("x" * (job.JOB_MAX_BYTES + 1), account=account)
    with pytest.raises(job.JobRefused, match="bytes"):
        jw("\u00e9" * (job.JOB_MAX_BYTES // 2 + 1), account=account)  # counted in bytes, not letters
    assert account.calls == [] and jw.gh.requests == []


# ---------------------------------------------------------------- the token

def test_the_github_token_is_used_on_the_box_and_is_nowhere_else(jw, capsys):
    res, out, err, account = jw()
    assert res.code == job.OK, out + err
    # it reached the box and was used there: the pull request call carried it
    pr_calls = [r for r in jw.gh.requests if r["method"] == "POST"]
    assert pr_calls and all(r["auth"] == f"Bearer {GH_TOKEN}" for r in pr_calls)
    # the only GitHub credential sent to the box is GITHUB_TOKEN_BOX
    assert set(res.secret_names) == {"GITHUB_TOKEN_BOX", "CLAUDE_CODE_OAUTH_TOKEN"}
    # not on any command line: vultr-cli and ssh here, git and python3 on the box
    for argv in account.calls + FakeSsh.argvs:
        assert all(GH_TOKEN not in a for a in argv), argv
    box_argv = (jw.logs / "box-argv.log").read_text()
    assert "clone" in box_argv and "push" in box_argv  # the log did see the box's git calls
    assert GH_TOKEN not in box_argv
    # not in the output, the messages, or the report
    printed = capsys.readouterr()
    for text in (out, err, res.box.output, res.box.error, "\n".join(res.box.log), printed.out, printed.err,
                 res.report, json.dumps(jw.gh.pulls)):
        assert GH_TOKEN not in text
    # not on the box's disk (box's home, agent's home, the box's temp folder), not on the starting machine, not in the
    # logs: no file anywhere in this test's world holds it
    seen = [p for p in jw.tmp.rglob("*") if p.is_file()]
    assert any(p.is_relative_to(jw.home) for p in seen) and any(p.is_relative_to(jw.agent_home) for p in seen)
    for p in seen:
        assert GH_TOKEN not in p.read_text(encoding="utf-8", errors="replace"), p
    assert not (jw.home / ".git-credentials").exists() and not (jw.home / ".netrc").exists()
    assert git("remote", "get-url", "origin", cwd=jw.home / "job-repo.git") == f"file://{jw.root}/{REPO}.git"
    assert git("remote", cwd=jw.agent_home / "repo") == ""  # the agent's copy has no remote at all
    # the agent ran in its own home, with the Claude token (handed over on its input) and without the GitHub token
    assert (jw.logs / "claude-pwd.txt").read_text().strip() == str(jw.agent_home / "repo")
    agent_env = (jw.agent_home / "claude-env.txt").read_text()
    assert "GITHUB_TOKEN_BOX" not in agent_env and f"CLAUDE_CODE_OAUTH_TOKEN={OAUTH}" in agent_env
    assert OAUTH not in (jw.logs / "sudo-argv.log").read_text()
    # this run's temp folder here held no token while it ran, and the hand-off folder on the box is gone
    assert FakeSsh.seen_files and all(GH_TOKEN not in t for t in FakeSsh.seen_files.values())
    assert list(jw.box_tmp.iterdir()) == []


def test_the_credential_helper_hands_git_the_token_from_the_environment_and_stores_nothing(tmp_path):
    env = {"PATH": os.environ["PATH"], "HOME": str(tmp_path), "GITHUB_TOKEN_BOX": GH_TOKEN,
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0", "JOB_GIT_HOST": "github.com"}
    helper = ["-c", "credential.helper=", "-c", f"credential.helper={job.CREDENTIAL_HELPER}"]
    assert GH_TOKEN not in job.CREDENTIAL_HELPER

    def cred(action, extra=b"", e=env, host=b"github.com"):
        return subprocess.run(["git", *helper, "credential", action], input=b"protocol=https\nhost=" + host + b"\n" + extra,
                              capture_output=True, env=e, cwd=tmp_path, timeout=30)
    got = cred("fill")
    assert got.returncode == 0, got.stderr
    answer = "\n".join(("username=x-access-token", "=".join(("password", GH_TOKEN))))
    assert f"{answer}\n".encode() in got.stdout
    assert cred("approve", f"{answer}\n".encode()).returncode == 0
    assert not any(GH_TOKEN in p.read_text(errors="replace") for p in tmp_path.rglob("*") if p.is_file())
    # with the token unset (as for the agent), the helper offers nothing, and git cannot prompt
    no_token = {k: v for k, v in env.items() if k != "GITHUB_TOKEN_BOX"}
    assert b"password" not in cred("fill", e=no_token).stdout
    # it answers only for the job's own host: a remote pointed anywhere else gets nothing
    for host in (b"evil.example", b"github.com.evil.example", b"127.0.0.1"):
        assert GH_TOKEN.encode() not in cred("fill", host=host).stdout
    assert GH_TOKEN.encode() not in cred("fill", e={k: v for k, v in env.items() if k != "JOB_GIT_HOST"}).stdout


# ---------------------------------------------------------------- the agent

def test_the_agent_runs_as_a_non_root_user_and_cannot_ask_a_person_anything(jw):
    res, out, err, account = jw()
    assert res.code == job.OK, out + err
    # the agent runs as the second user, through the one program sudo allows, and not as box (1000)
    assert (jw.logs / "claude-uid.txt").read_text().strip() == "1001"
    calls = [rec.split("\0")[:-1] for rec in (jw.logs / "sudo-argv.log").read_text().split("\x1e") if rec]
    assert calls and all(c[c.index("-u") + 1] == "agent" and job.AGENT_RUNNER_PATH in c for c in calls)
    steps = [c[c.index("--") + 2] for c in calls if "-l" not in c]
    assert steps == ["setup", "stop", "run", "stop", "save", "stop"]
    assert (jw.logs / "agent-stops.log").read_text().split() == ["stop"] * 3
    assert (jw.logs / "claude-stdin.txt").read_text().strip() == "/dev/null"
    args = (jw.logs / "claude-args.txt").read_text().split("\0")
    assert args[0] == "-p"
    assert args[args.index("--disallowedTools") + 1] == "AskUserQuestion"
    prompt = args[1]
    assert "No person will read or answer" in prompt and "Add a file of made-up fruit." in prompt
    assert "Finished: yes" in prompt and "$HOME/job-report.md" in prompt


def test_the_agent_s_prompt_states_its_time_limit_as_a_number():
    for secs, words in ((3600, "about 60 minutes"), (10800, "about 180 minutes"), (150, "about 2 minutes"),
                        (90, "90 seconds"), (60.7, "60 seconds")):
        cmd = job.job_command(repo=REPO, start="a" * 40, base="main", branch="box/job-x", job="do it",
                              agent_timeout=secs)
        head = cmd[:cmd.index('job_git="$HOME/job-repo.git"')]
        got = subprocess.run(["bash", "-c", head + 'printf "%s" "$job_prompt"'], capture_output=True, text=True)
        assert got.returncode == 0, got.stderr
        assert f"You have {words} from when you start." in got.stdout, got.stdout
        assert "stopped with no warning" in got.stdout


def test_a_job_that_holds_every_placeholder_reaches_the_box_word_for_word():
    names = sorted(set(job.PLACEHOLDER.findall(job.SCRIPT)))
    assert {"JOB", "PROMPT", "LIMIT", "HELPER", "PR_PY", "API", "LEFTOVER", "EMPTY", "RUNNER"} <= set(names)
    text = "Quote these: " + " ".join(f"@@{n}@@" for n in names) + " and it's {braces} $(no) `no`"
    cmd = job.job_command(repo=REPO, start="a" * 40, base="main", branch="box/job-x", job=text, agent_timeout=60)
    for script in (cmd, job.AGENT_RUNNER):
        syntax = subprocess.run(["bash", "-n"], input=script, capture_output=True, text=True)
        assert syntax.returncode == 0, syntax.stderr
    # run only the script's settings, then print what the job, the prompt and the limit came to
    head = cmd[:cmd.index('job_git="$HOME/job-repo.git"')]
    got = subprocess.run(["bash", "-c", head + 'printf "%s\\0" "$job_text" "$job_prompt" "$job_limit" "$job_runner"'],
                         capture_output=True, text=True)
    assert got.returncode == 0, got.stderr
    job_text, prompt, limit, runner = got.stdout.split("\0")[:4]
    assert job_text == text and text.strip() in prompt and limit == "60" and runner == job.AGENT_RUNNER_PATH


def test_a_job_that_quotes_the_placeholders_runs_and_its_pull_request_quotes_them_too(jw):
    names = sorted(set(job.PLACEHOLDER.findall(job.SCRIPT)))
    text = "Add made-up fruit. Leave these as they are: " + " ".join(f"@@{n}@@" for n in names)
    res, out, err, account = jw(text)
    assert res.code == job.OK, out + err
    prompt = (jw.logs / "claude-args.txt").read_text().split("\0")[1]
    body = jw.gh.pulls[0]["body"]
    for n in names:
        assert f"@@{n}@@" in prompt and f"@@{n}@@" in body


def test_the_job_command_holds_no_secret_and_quotes_the_job():
    cmd = job.job_command(repo=REPO, start="a" * 40, base="main", branch="box/job-x", job="it's $(rm -rf /) time",
                          agent_timeout=60)
    assert "it'\"'\"'s $(rm -rf /) time" in cmd
    assert GH_TOKEN not in cmd and OAUTH not in cmd


# ---------------------------------------------------------------- the pre-check: nothing is rented for a repo the token does not cover

def test_a_repo_the_token_does_not_cover_fails_before_a_box_is_rented(jw):
    account = FakeAccount()
    with pytest.raises(job.JobRefused) as e:
        jw(repo=OTHER, account=account)
    assert OTHER in str(e.value) and "GITHUB_TOKEN_BOX" in str(e.value)
    assert account.calls == []


def test_a_commit_that_is_not_in_the_repo_fails_before_a_box_is_rented(jw):
    account = FakeAccount()
    with pytest.raises(job.JobRefused) as e:
        jw(commit="0" * 40, account=account)
    assert REPO in str(e.value) and "0" * 40 in str(e.value)
    assert account.calls == []


def test_the_pre_check_goes_through_the_opener_seam():
    seen = []

    def opener(method, url, headers, body):
        seen.append((method, url, headers.get("Authorization")))
        if url.endswith("/repos/acme/scratch"):
            return 200, json.dumps({"default_branch": "trunk", "permissions": {"push": True}}).encode()
        if "/commits/" in url:
            return 200, json.dumps({"sha": "b" * 40}).encode()
        if "/branches/trunk" in url:
            return 200, b"{}"
        return 404, b'{"message":"Not Found"}'
    gh = job.GitHub("tok-not-real", api="https://api.example", opener=opener)
    assert gh.check(REPO, "main") == ("b" * 40, "trunk")
    assert [s[0] for s in seen] == ["GET"] * 3 and all(s[2] == "Bearer tok-not-real" for s in seen)
    with pytest.raises(job.JobRefused, match="acme/elsewhere"):
        gh.check("acme/elsewhere", "main")
    with pytest.raises(job.JobRefused, match="cannot push"):
        job.GitHub("t", api="https://api.example", opener=lambda *a: (200, b'{"permissions":{"push":false}}')).check(REPO, "main")


@pytest.mark.parametrize("answer,said", [
    ((200, b'{"default_branch":"main"}'), "did not say whether GITHUB_TOKEN_BOX may push to acme/scratch"),
    ((200, b'{"permissions":{"pull":true}}'), "can read acme/scratch but cannot push"),
    ((401, b'{"message":"Bad credentials"}'), "401: the token is wrong or past its end date"),
    ((403, b'{"message":"API rate limit exceeded for user"}'), "rate limit stopped the check of acme/scratch"),
    ((429, b'{"message":"slow down"}'), "rate limit stopped the check of acme/scratch"),
    ((403, b'{"message":"Resource not accessible by personal access token"}'), "refused GITHUB_TOKEN_BOX on acme/scratch"),
    ((502, b"<html>bad gateway</html>"), "GitHub had a fault while checking acme/scratch (it answered 502)"),
    ((404, b'{"message":"Not Found"}'), "does not cover acme/scratch"),
])
def test_the_pre_check_says_what_github_answered(answer, said):
    gh = job.GitHub("t", api="https://api.example", opener=lambda *a: answer)
    with pytest.raises(job.JobRefused) as e:
        gh.check(REPO, "main")
    assert said in str(e.value)
    if answer[0] != 404:
        assert "does not cover" not in str(e.value)


def test_a_fault_on_the_commit_check_is_not_called_a_missing_commit():
    def opener(method, url, headers, body):
        if url.endswith("/repos/acme/scratch"):
            return 200, b'{"default_branch":"main","permissions":{"push":true}}'
        return 503, b""
    with pytest.raises(job.JobRefused, match="had a fault"):
        job.GitHub("t", api="https://api.example", opener=opener).check(REPO, "main")


@pytest.mark.parametrize("repo,commit", [("noslash", "main"), ("a/b;rm", "main"), ("acme/scratch", "-x"),
                                         ("acme/scratch", "a b")])
def test_a_malformed_repo_or_commit_is_refused_before_anything(repo, commit):
    with pytest.raises(job.JobRefused):
        job.check_names(repo, commit, None)


# ---------------------------------------------------------------- the command line

def _env(monkeypatch, **unset):
    monkeypatch.setattr(job.box.shutil, "which", lambda t: "/usr/bin/" + t)
    for k, v in {"VULTR_API_KEY": "fake-vultr-not-real", "CLAUDE_CODE_OAUTH_TOKEN": OAUTH,
                 "GITHUB_TOKEN_BOX": GH_TOKEN}.items():
        if k in unset:
            monkeypatch.delenv(k, raising=False)
        else:
            monkeypatch.setenv(k, v)


def test_main_refuses_without_the_github_token(monkeypatch, capsys):
    _env(monkeypatch, GITHUB_TOKEN_BOX=1)
    monkeypatch.setattr(job, "run_job", lambda *a, **k: pytest.fail("ran without the token"))
    assert job.main(["--repo", REPO, "--commit", "main", "--job", "x"]) == job.NOTHING_RENTED
    said = capsys.readouterr().err
    assert "GITHUB_TOKEN_BOX" in said and "Nothing was rented" in said


def test_main_names_the_repo_the_token_does_not_cover_and_rents_nothing(jw, monkeypatch, capsys):
    _env(monkeypatch)
    monkeypatch.setattr(job, "API", jw.gh.url)
    monkeypatch.setattr(job.box, "run_box", lambda *a, **k: pytest.fail("a box was rented"))
    assert job.main(["--repo", OTHER, "--commit", "main", "--job", "x"]) == job.NOTHING_RENTED
    said = capsys.readouterr()
    assert f"does not cover {OTHER}" in said.err and "Nothing was rented" in said.err
    assert GH_TOKEN not in said.out + said.err


@pytest.mark.parametrize("finished,pr,gone,code", [
    (True, "https://github.example/p/1", True, 0),
    (False, "https://github.example/p/1", True, 3),
    (False, None, True, 4),
    (True, "https://github.example/p/1", False, 90),
])
def test_main_exit_codes(monkeypatch, finished, pr, gone, code):
    _env(monkeypatch)
    seen = {}

    def fake_run_job(repo, commit, text, **kw):
        seen.update(kw, repo=repo, commit=commit, text=text)
        r = job.JobResult(box=box.Result(code=0, output="", gone=gone, label="l", box_id="x"), branch="box/job-x",
                          pr_url=pr, finished=finished)
        r.code = job.exit_code(r)
        return r
    monkeypatch.setattr(job, "run_job", fake_run_job)
    assert job.main(["--repo", REPO, "--commit", "main", "--job", "do it", "--timeout", "120"]) == code
    assert seen["secrets"] == {"GITHUB_TOKEN_BOX": GH_TOKEN, "CLAUDE_CODE_OAUTH_TOKEN": OAUTH}
    assert seen["agent_timeout"] == 120 and seen["text"] == "do it"


# ---------------------------------------------------------------- fix round 2: no committed work is lost

def test_commits_left_when_the_agent_checks_out_a_branch_with_no_commit_come_back(jw, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE", "orphan")  # `git checkout --orphan`: HEAD has no commit, its work is on a branch
    res, out, err, account = jw()
    assert res.code == job.OK, out + err
    assert branch_log(jw, res) == ["Add made-up fruit", "Start"]
    assert git("show", f"refs/heads/{res.branch}:fruit.txt", cwd=jw.gh.bare(REPO)).startswith("apple")


def test_commits_on_a_branch_come_back_when_the_head_is_left_at_the_start(jw, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE", "side-only")
    res, out, err, account = jw()
    assert res.code == job.OK, out + err
    assert branch_log(jw, res) == ["Side work", "Start"]
    assert not any("more than one branch" in n for n in res.notes)


def test_commits_on_two_branches_both_come_back_and_a_note_says_so(jw, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE", "two-branches")
    res, out, err, account = jw()
    assert res.code == job.OK, out + err
    log = branch_log(jw, res)
    assert log[0] == job.JOIN_SUBJECT and set(log[1:]) == {"Add made-up fruit", "Side work", "Start"}
    assert git("rev-list", "--count", f"{jw.start}..refs/heads/{res.branch}", cwd=jw.gh.bare(REPO)) == "3"
    assert any("more than one branch" in n for n in res.notes)


def test_commits_come_back_when_the_look_for_uncommitted_work_runs_out_of_time(jw, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE", "timeout")      # a commit, and a file it never committed
    monkeypatch.setenv("FAKE_AGENT_GIT_HANG", "-A")  # the save step's `git add -A` never ends
    res, out, err, account = jw(agent_timeout=1, limits=job.Limits(save=3, grace=1))
    assert res.code == job.UNFINISHED, out + err
    assert branch_log(jw, res) == ["Add made-up fruit", "Start"]
    assert any("commits came back, but the work it left uncommitted could not be saved (the save step exited 124)"
               in n for n in res.notes), res.notes


# ---------------------------------------------------------------- fix round 2: every network call has an end

def test_a_push_that_never_ends_is_cut_off_tried_again_and_the_work_comes_back(jw, monkeypatch):
    monkeypatch.setenv("FAKE_GIT_HANG", "push")
    res, out, err, account = jw(limits=job.Limits(push=2, grace=1))
    assert res.code == job.NO_PR and "could not push" in res.why, out + err
    assert [n for n in res.notes if "had no end in time" in n] == ["push try 1 of 3 had no end in time; trying again",
                                                                   "push try 2 of 3 had no end in time; trying again"]
    assert res.saved and res.saved.exists() and res.box.gone and account.ours() == []
    assert res.box.seconds < 30


def test_a_clone_that_never_ends_is_cut_off_and_said_plainly(jw, monkeypatch):
    monkeypatch.setenv("FAKE_GIT_HANG", "clone")
    res, out, err, account = jw(limits=job.Limits(clone=2, grace=1))
    assert res.code == job.NO_PR, out + err
    assert f"could not clone {REPO} (no end in 2 s)" in res.why
    assert res.box.gone and res.box.seconds < 30


def test_no_push_starts_once_the_time_kept_for_it_is_gone_and_the_work_comes_back(jw, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE", "timeout")  # the agent uses its 4 s; then 3 s are left before the push's end
    lim = job.Limits(pr=1, grace=1, back=1)
    res, out, err, account = jw(agent_timeout=4, setup_timeout=7, limits=lim)
    assert res.code == job.NO_PR and "could not push" in res.why, out + err
    assert res.notes.count("no time was left for git push") == 3
    assert not (jw.logs / "box-argv.log").read_text().count("\0push\0")
    assert res.saved and res.saved.exists() and res.box.gone


def test_the_box_s_time_is_the_sum_of_its_limits_and_the_skill_says_it(monkeypatch):
    assert job.SETUP_TIMEOUT == job.LIMITS.budget() == 2700
    skill = (HERE.parent / "SKILL.md").read_text(encoding="utf-8")
    assert f"{job.SETUP_TIMEOUT} s more" in skill
    for secs in (job.LIMITS.clone, job.LIMITS.push, job.LIMITS.setup, job.LIMITS.save, job.LIMITS.pr):
        assert f"{secs} s" in skill
    seen = {}
    monkeypatch.setattr(job.box, "run_box", lambda cmd, **kw: seen.update(kw, cmd=cmd) or box.Result(
        code=1, output="", gone=True, label="l", box_id="x"))

    class Gh:
        def check(self, repo, commit, base):
            return "c" * 40, "main"
    job.run_job(REPO, "main", "x", github=Gh(), secrets={"GITHUB_TOKEN_BOX": "t", "CLAUDE_CODE_OAUTH_TOKEN": "o"},
                agent_timeout=100, out=io.StringIO())
    assert seen["cmd_timeout"] == 100 + job.SETUP_TIMEOUT
    assert f"job_end={100 + job.SETUP_TIMEOUT - job.LIMITS.tail()}\n" in seen["cmd"]
    for word in ("clone", "fetch", "push"):  # each network git call goes through net(), under `timeout`
        assert f" {word} -q" in seen["cmd"]
        assert all(ln.lstrip().startswith("net ") for ln in seen["cmd"].splitlines()
                   if f" {word} -q" in ln and "$job_url" in ln)
    assert "timeout -k" in seen["cmd"] and 'python3 -c "$job_pr_py"' in seen["cmd"]


# ---------------------------------------------------------------- the sweep's limit (HQ #213) covers a job's box

def _limit_seen(monkeypatch, agent_timeout, box_opts=None):
    seen, asked = {}, []
    monkeypatch.setattr(job.box, "run_box", lambda cmd, **kw: seen.update(kw) or box.Result(
        code=1, output="", gone=True, label="l", box_id="x"))

    class Gh:
        def check(self, repo, commit, base):
            asked.append(repo)
            return "c" * 40, "main"
    job.run_job(REPO, "main", "x", github=Gh(), secrets={"GITHUB_TOKEN_BOX": "t", "CLAUDE_CODE_OAUTH_TOKEN": "o"},
                agent_timeout=agent_timeout, box_opts=box_opts, out=io.StringIO())
    return seen, asked


def test_a_default_job_s_box_gets_a_limit_that_outlives_its_whole_run(monkeypatch):
    seen, _ = _limit_seen(monkeypatch, 3600)
    assert seen["cmd_timeout"] == 3600 + 2700
    # 900 s up + 6300 s run + 180 s gone + 45 s unseen = 7425 s -> 124 min, + 15 = 139, past the default 120
    assert seen["limit"] == 139 > box.DEFAULT_LIMIT_MIN
    assert seen["limit"] * 60 >= 900 + seen["cmd_timeout"] + 180 + 45
    assert box.box_limit(seen["limit"], up_timeout=900, cmd_timeout=seen["cmd_timeout"]) == 139  # run_box agrees
    assert "box-limit-139m" in box.mark(box.datetime.now(box.timezone.utc), "0" * 12, seen["limit"])[1]


def test_a_short_job_s_box_keeps_the_sweep_s_default(monkeypatch):
    seen, _ = _limit_seen(monkeypatch, 100)  # 900 + 2800 + 225 s -> 66 min, + 15 = 81, under 120
    assert seen["limit"] is None


@pytest.mark.parametrize("agent_timeout, opts, said", [
    (86400, None, "at most 1440 min"),
    (3600, {"limit": 60}, "a limit of 60 min is shorter than this job's timeouts need (139 min)"),
])
def test_a_limit_that_does_not_fit_stops_the_job_before_github_is_asked(monkeypatch, agent_timeout, opts, said):
    with pytest.raises(job.JobRefused, match=re.escape(said)):
        _limit_seen(monkeypatch, agent_timeout, opts)


def test_job_py_s_limit_reaches_the_box(monkeypatch):
    for n in ("VULTR_API_KEY",) + job.SECRETS:
        monkeypatch.setenv(n, "x")
    monkeypatch.setattr(job.box.shutil, "which", lambda t: "/bin/" + t)
    seen = {}
    monkeypatch.setattr(job, "run_job", lambda *a, **kw: seen.update(kw) or (_ for _ in ()).throw(job.JobRefused("x")))
    assert job.main(["--repo", REPO, "--commit", "main", "--job", "x", "--limit", "300"]) == job.NOTHING_RENTED
    assert seen["box_opts"]["limit"] == 300


# ---------------------------------------------------------------- fix round 2: box-agent's folder

def test_box_agent_works_from_its_own_home_whatever_folder_sudo_left_it_in(tmp_path):
    runner = tmp_path / "box-agent"
    runner.write_text(job.AGENT_RUNNER)
    home = tmp_path / "agent-home"
    home.mkdir()
    seed = tmp_path / "seed"
    seed.mkdir()
    git("init", "-q", "-b", "main", cwd=seed)
    (seed / "a.txt").write_text("made up\n")
    git("add", "a.txt", cwd=seed)
    git("commit", "-q", "-m", "Start", cwd=seed)
    git("bundle", "create", "-q", str(tmp_path / "start.bundle"), "main", cwd=seed)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "claude").write_text("#!/bin/sh\nexit 0\n")
    (bin_dir / "claude").chmod(0o755)
    env = {"HOME": str(home), "PATH": f"{bin_dir}:/usr/bin:/bin", "GIT_CONFIG_NOSYSTEM": "1",
           "GIT_CONFIG_GLOBAL": str(tmp_path / "none")}
    # sudo keeps the caller's folder, which agent cannot read (here: one that is gone, which git also cannot use)
    r = subprocess.run(["bash", "-c", 'mkdir gone && cd gone && rmdir ../gone && exec bash "$0" setup "$1" main',
                        str(runner), str(tmp_path / "start.bundle")], cwd=tmp_path, env=env, capture_output=True,
                       text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    assert (home / "repo" / "a.txt").read_text() == "made up\n"


# ---------------------------------------------------------------- fix round 2: what agent writes for box is capped

def test_work_over_the_size_limit_does_not_come_back_and_a_note_says_so(jw, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE", "big")
    res, out, err, account = jw(out_max=100_000)
    assert res.code == job.OK, out + err
    assert "the agent's work is over 100000 bytes, the most that may come back from it" in res.notes
    assert any("the agent's work could not be saved (the save step exited 4" in n for n in res.notes)
    assert branch_log(jw, res) == [job.EMPTY_SUBJECT, "Start"]
    assert "Done." in jw.gh.pulls[0]["body"]


def test_a_box_short_of_space_deletes_the_agent_s_files_before_it_reads_the_work_back(jw, monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE", "timeout")
    res, out, err, account = jw(agent_timeout=1, free_min=10 ** 18)
    assert res.code == job.UNFINISHED, out + err
    assert any("too few to read back the agent's work; every file of the agent's was deleted" in n for n in res.notes)
    assert any("still has only" in n for n in res.notes)
    assert list(jw.agent_home.iterdir()) == []
    # the work still came back: the commit and what it left uncommitted
    assert branch_log(jw, res) == [job.LEFTOVER_SUBJECT, "Add made-up fruit", "Start"]
    calls = [rec.split("\0")[:-1] for rec in (jw.logs / "sudo-argv.log").read_text().split("\x1e") if rec]
    assert [c[c.index("--") + 2] for c in calls if "-l" not in c][-4:] == ["save", "stop", "clear", "stop"]


def test_the_github_pre_check_uses_the_system_tls_check_when_truststore_is_there(monkeypatch):
    import ssl
    import sys
    import types
    made = {}

    class FakeCtx(ssl.SSLContext):
        pass

    fake = types.ModuleType("truststore")
    fake.SSLContext = lambda proto: made.setdefault("ctx", FakeCtx(proto))
    monkeypatch.setitem(sys.modules, "truststore", fake)
    assert job._tls_context() is made["ctx"]


def test_the_github_pre_check_falls_back_to_a_default_context_without_truststore(monkeypatch):
    import ssl
    import sys
    monkeypatch.setitem(sys.modules, "truststore", None)
    monkeypatch.setitem(sys.modules, "certifi", None)
    assert isinstance(job._tls_context(), ssl.SSLContext)


# ---------------------------------------------------------------- system packages and the plan (HQ #222)

def _create(account):
    return next(c for c in account.calls if c[2] == "create")


def test_a_job_with_packages_gets_them_at_first_boot_and_opens_its_pull_request(jw):
    (jw.home / "box-packages").write_text("ok\n")
    res, out, err, account = jw(box_extra={"packages": ["libnss3", "libgbm1"], "plan": "vc2-4c-8gb"})
    assert res.pr_url and res.finished, out + err
    create = _create(account)
    assert create[create.index("--plan") + 1] == "vc2-4c-8gb"
    ud = create[create.index("--userdata") + 1]
    assert f"  - ['{box.PACKAGES_RUNNER}', 'libnss3', 'libgbm1']\n" in ud and box.AGENT_RUNNER in ud
    assert res.box.gone


def test_a_package_that_does_not_install_ends_the_job_with_no_pull_request_and_names_it(jw):
    (jw.home / "box-packages").write_text("bad libnosuch\n")
    res, out, err, account = jw(box_extra={"packages": ["libnosuch"]})
    assert res.pr_url is None and res.code == job.NO_PR
    assert "these system packages did not install: libnosuch" in res.why
    assert "libnosuch" in out
    assert res.box.gone and account.ours() == []
    assert not (jw.logs / "box-argv.log").exists() or "clone" not in (jw.logs / "box-argv.log").read_text()


def test_a_bad_package_name_is_refused_before_github_is_asked_or_a_box_is_rented(jw):
    account = FakeAccount()
    with pytest.raises(job.JobRefused, match="not a plain package name"):
        jw(account=account, box_extra={"packages": ["libnss3", "--force-yes"]})
    assert account.calls == [] and jw.gh.requests == []


def test_packages_count_in_the_limit_the_box_gets(jw):
    opts = {"packages": ["libnss3"]}
    with_pk = job.box_limit(3600 * 3, 600, opts) or box.DEFAULT_LIMIT_MIN
    without = job.box_limit(3600 * 3, 600, {}) or box.DEFAULT_LIMIT_MIN
    assert with_pk - without == box.PACKAGES_SECS // 60


def test_main_hands_the_plan_and_packages_to_the_box(monkeypatch, tmp_path, capsys):
    _env(monkeypatch)
    seen = {}

    def fake_run_job(repo, commit, text, **kw):
        seen.update(kw)
        r = job.JobResult(box=box.Result(code=0, output="", gone=True, label="l", box_id="x"), branch="b",
                          pr_url="https://github.example/p/1", finished=True)
        r.code = job.exit_code(r)
        return r
    monkeypatch.setattr(job, "run_job", fake_run_job)
    f = tmp_path / "pkgs"
    f.write_text("libnss3\nlibgbm1 # chromium\n")
    assert job.main(["--repo", REPO, "--commit", "main", "--job", "x", "--plan", "vc2-4c-8gb",
                     "--package", "libcairo2", "--packages-file", str(f)]) == 0
    assert seen["box_opts"]["plan"] == "vc2-4c-8gb"
    assert seen["box_opts"]["packages"] == ["libcairo2", "libnss3", "libgbm1"]
    assert job.main(["--repo", REPO, "--commit", "main", "--job", "x"]) == 0
    assert seen["box_opts"]["packages"] == [] and seen["box_opts"]["plan"] == box.PLAN
    monkeypatch.setattr(job, "run_job", lambda *a, **k: pytest.fail("ran with a bad package"))
    assert job.main(["--repo", REPO, "--commit", "main", "--job", "x", "--package", "a;b"]) == job.NOTHING_RENTED
    assert "not a plain package name" in capsys.readouterr().err


# ---------------------------------------------------------------- the ticket on the box (HQ #225)

def test_an_issue_puts_its_note_in_the_prompt_and_a_bad_number_is_refused():
    cmd = job.job_command(repo=REPO, start="a" * 40, base="main", branch="box/job-x", job="do it", agent_timeout=60,
                          issue="225")
    assert subprocess.run(["bash", "-n"], input=cmd, capture_output=True, text=True).returncode == 0
    head = cmd[:cmd.index('job_git="$HOME/job-repo.git"')]
    got = subprocess.run(["bash", "-c", head + 'printf "%s\\0" "$job_prompt" "$job_issue"'], capture_output=True, text=True)
    prompt, issue = got.stdout.split("\0")[:2]
    assert issue == "225" and job.ISSUE_PATH in prompt and "issue #225" in prompt
    plain = job.job_command(repo=REPO, start="a" * 40, base="main", branch="box/job-x", job="do it", agent_timeout=60)
    assert job.ISSUE_PATH not in plain.split("job_issue_dir=")[0]
    for bad in ("0", "12a", "-1", "1;rm"):
        with pytest.raises(ValueError):
            job.job_command(repo=REPO, start="a" * 40, base="main", branch="box/job-x", job="x", agent_timeout=60, issue=bad)


def test_the_issue_reader_writes_the_body_and_every_comment_readable_to_all(tmp_path):
    seen = []

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append((self.path, self.headers.get("Authorization")))
            if self.path.endswith("/issues/7"):
                body = {"title": "Fix it", "state": "open", "user": {"login": "dom"}, "created_at": "t0", "body": "The body"}
            elif "page=1" in self.path:
                body = [{"user": {"login": "dom"}, "created_at": "t1", "body": "First comment"}]
            else:
                body = []
            data = json.dumps(body).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        out = tmp_path / "issue.md"
        env = dict(os.environ, GITHUB_TOKEN_BOX="tok-x")
        r = subprocess.run([sys.executable, "-c", job.ISSUE_PY, "http://127.0.0.1:%d" % srv.server_port, REPO, "7", str(out)],
                           capture_output=True, text=True, env=env, timeout=30)
    finally:
        srv.shutdown()
    assert r.returncode == 0, r.stdout + r.stderr
    text = out.read_text(encoding="utf-8")
    assert "# #7 Fix it" in text and "The body" in text and "Comment by dom at t1" in text and "First comment" in text
    assert "tok-x" not in text and oct(out.stat().st_mode & 0o777) == "0o644"
    assert all(auth == "Bearer tok-x" for _, auth in seen)
