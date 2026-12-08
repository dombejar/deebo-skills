"""job.py (HQ #215) against a fake Vultr, a fake box and a fake GitHub. No test rents a box or calls GitHub.

The fake Vultr account and the fake box come from test_box.py: the box is a local bash with a HOME that stands for
the box's own disk. The fake GitHub has two halves, as the real one does:
- git: a bare repo on this machine, which the box clones from and pushes to (`file://`);
- the API: a small HTTP server on 127.0.0.1, which the starting machine's pre-check and the box's pull request call
  both use. It answers only to the fake token, and covers only the repos the test names.
The agent is a fake `claude` on the box's PATH, which commits, fails or hangs as each test asks.
"""
from __future__ import annotations

import io
import json
import os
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
        if method == "POST" and rest == ["pulls"]:
            if not self.rev(repo, f"refs/heads/{body['head']}"):
                return 422, {"message": "Validation Failed", "errors": [{"field": "head", "code": "invalid"}]}
            self.pulls.append(dict(body, repo=repo))
            n = len(self.pulls)
            return 201, {"number": n, "html_url": f"https://github.example/{repo}/pull/{n}"}
        return 404, {"message": "Not Found"}


FAKE_CLAUDE = r'''#!/bin/bash
# A fake Claude Code on the fake box. It notes how it was started, then acts as FAKE_CLAUDE says.
printf '%s\0' "$@" > "$FAKE_LOGS/claude-args.txt"
readlink /proc/self/fd/0 > "$FAKE_LOGS/claude-stdin.txt" 2>/dev/null || echo unknown > "$FAKE_LOGS/claude-stdin.txt"
env > "$HOME/claude-env.txt"   # on the box's disk on purpose: the GitHub token must not be in it
id -u > "$FAKE_LOGS/claude-uid.txt"
commit() { printf 'apple: red\nbanana: yellow\n' > fruit.txt; git add fruit.txt; git commit -q -m "Add made-up fruit"; }
case "$FAKE_CLAUDE" in
  finish)  commit; printf 'Finished: yes\nAdded fruit.txt with two made-up fruit.\n' > "$HOME/job-report.md"
           echo "I added fruit.txt."; exit 0 ;;
  fail)    commit; printf 'Finished: no\nAdded fruit.txt, then got stuck on the colours.\n' > "$HOME/job-report.md"
           echo "giving up"; exit 1 ;;
  timeout) commit; echo "half done" > wip.txt; echo "working..."; exec sleep 60 ;;
  nothing) printf 'Finished: yes\nNothing needed changing.\n' > "$HOME/job-report.md"; exit 0 ;;
  liar)    commit; printf 'All good, I think.\n' > "$HOME/job-report.md"; exit 0 ;;
esac
'''


def logging_wrapper(real: str, log: Path) -> str:
    """A stand-in for a box tool that writes its command line to a log off the box's disk, then runs the real one."""
    return f'#!/bin/bash\nprintf "%s\\0" "$0" "$@" >> {log}\nprintf "\\n" >> {log}\nexec {real} "$@"\n'


@pytest.fixture
def jw(tmp_path, monkeypatch):
    """A job world: fake Vultr, fake box, fake GitHub with REPO covered and OTHER not, fake agent."""
    home = tmp_path / "the-box-disk"
    home.mkdir()
    bin_dir = tmp_path / "fake-bin"
    bin_dir.mkdir()
    logs = tmp_path / "logs"
    logs.mkdir()
    here = tmp_path / "starting-machine"
    (here / "tmp").mkdir(parents=True)
    for name, text in {
        "id": '#!/bin/bash\nif [ "$1" = "-u" ]; then echo "$FAKE_UID"; else echo "uid=$FAKE_UID"; fi\n',
        "claude": FAKE_CLAUDE,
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
    monkeypatch.setenv("FAKE_CLAUDE", "finish")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(tmp_path / "no-global-gitconfig"))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    FakeSsh.argvs, FakeSsh.seen_files = [], {}
    FakeSsh.probe_ok, FakeSsh.as_root, FakeSsh.interrupt = True, False, False

    def go(job_text="Add a file of made-up fruit.", *, repo=REPO, commit="main", account=None, agent_timeout=20,
           **kw):
        account = account or FakeAccount()
        out, err = io.StringIO(), io.StringIO()
        box_opts = dict(FAST, vultr=box.Vultr(runner=account), make_keys=fake_keys,
                        ssh_class=lambda *a: FakeSsh(*a, home=home, bin_dir=bin_dir))
        res = job.run_job(repo, commit, job_text, github=job.GitHub(GH_TOKEN, api=gh.url),
                          secrets={"GITHUB_TOKEN_BOX": GH_TOKEN, "CLAUDE_CODE_OAUTH_TOKEN": OAUTH},
                          agent_timeout=agent_timeout, setup_timeout=30, git_base=f"file://{root}", api_base=gh.url,
                          box_opts=box_opts, out=out, err=err, **kw)
        return res, out.getvalue(), err.getvalue(), account
    go.home, go.here, go.logs, go.gh, go.root, go.tmp = home, here, logs, gh, root, tmp_path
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


def test_a_branch_that_cannot_be_pushed_says_no_pull_request_came_back(jw):
    hook = jw.gh.bare(REPO) / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\necho 'push refused by the test' >&2\nexit 1\n")
    hook.chmod(0o755)
    res, out, err, account = jw()
    assert res.code == job.NO_PR and res.pr_url is None, out + err
    assert "could not push" in res.why
    assert "job: no pull request came back" in out
    assert jw.gh.pulls == []
    assert res.box.gone and account.ours() == []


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
    # not on the box's disk: no credential store, no .netrc, no remote URL holding it, not in the agent's environment
    for p in jw.home.rglob("*"):
        if p.is_file():
            assert GH_TOKEN not in p.read_text(encoding="utf-8", errors="replace"), p
    assert not (jw.home / ".git-credentials").exists() and not (jw.home / ".netrc").exists()
    assert GH_TOKEN not in git("remote", "get-url", "origin", cwd=jw.home / "repo")
    assert "GITHUB_TOKEN_BOX" not in (jw.home / "claude-env.txt").read_text()
    # not in any file on the starting machine, in this run's temp folder while it ran or anywhere after
    assert FakeSsh.seen_files and all(GH_TOKEN not in t for t in FakeSsh.seen_files.values())
    for p in jw.here.rglob("*"):
        if p.is_file():
            assert GH_TOKEN not in p.read_text(encoding="utf-8", errors="replace"), p


def test_the_credential_helper_hands_git_the_token_from_the_environment_and_stores_nothing(tmp_path):
    env = {"PATH": os.environ["PATH"], "HOME": str(tmp_path), "GITHUB_TOKEN_BOX": GH_TOKEN,
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"}
    helper = ["-c", "credential.helper=", "-c", f"credential.helper={job.CREDENTIAL_HELPER}"]
    assert GH_TOKEN not in job.CREDENTIAL_HELPER

    def cred(action, extra=b"", e=env):
        return subprocess.run(["git", *helper, "credential", action], input=b"protocol=https\nhost=github.com\n" + extra,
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


# ---------------------------------------------------------------- the agent

def test_the_agent_runs_as_a_non_root_user_and_cannot_ask_a_person_anything(jw):
    res, out, err, account = jw()
    assert res.code == job.OK, out + err
    assert (jw.logs / "claude-uid.txt").read_text().strip() == "1000"
    assert (jw.logs / "claude-stdin.txt").read_text().strip() == "/dev/null"
    args = (jw.logs / "claude-args.txt").read_text().split("\0")
    assert args[0] == "-p"
    assert args[args.index("--disallowedTools") + 1] == "AskUserQuestion"
    prompt = args[1]
    assert "No person will read or answer" in prompt and "Add a file of made-up fruit." in prompt
    assert "Finished: yes" in prompt and "$HOME/job-report.md" in prompt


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
