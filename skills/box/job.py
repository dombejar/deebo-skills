#!/usr/bin/env python3
"""A job on a box (HQ #215): an agent on a rented box does a job on a GitHub repo, and the result comes back as a
pull request before the box is deleted.

    python job.py --repo OWNER/NAME --commit SHA_OR_REF --job "what to do" [--base BRANCH] [--timeout 3600]
                  [--region lax] [--plan vc2-2c-4gb] [--os 2284] [--up-timeout 900]

Needs VULTR_API_KEY, CLAUDE_CODE_OAUTH_TOKEN and GITHUB_TOKEN_BOX in the environment.

1. Before anything is rented, GitHub is asked, with GITHUB_TOKEN_BOX, whether the token covers the repo, the commit is
   in it, and the base branch exists. Any "no" stops here, with a message that names the repo.
2. box.run_box (HQ #212) rents a box and runs one fixed script on it as the non-root user `box`. The two secrets go
   on ssh's input, as every box secret does. The script clones the repo, checks out the commit on a new branch, and
   runs Claude Code headless (`claude -p`, input closed, AskUserQuestion refused) under its own time limit, with
   GITHUB_TOKEN_BOX taken out of the agent's environment.
3. However the agent stops (done, failed, out of time), the script commits any work it left uncommitted, pushes the
   branch, and opens the pull request, marked `[unfinished]` unless the agent finished. Its report goes in the pull
   request's body and on this machine's stdout.
4. box.run_box deletes the box and confirms it is gone.

GITHUB_TOKEN_BOX reaches git through a credential helper that reads it from the environment each time and stores
nothing. No credential file, no .netrc, no remote URL and no command line holds it, on the box or here.

Doors to the outside, each one a seam a test swaps for a fake: GitHub (the pre-check) goes through GitHub.opener;
the box goes through box.run_box and its own seams (box_opts); the box's git and API addresses are git_base and
api_base.

Exit codes: 0 the agent finished and the pull request is open; 3 the pull request is open but the job did not finish;
4 no pull request came back; 2 nothing was rented (a key, a tool or the token's cover is missing); 90 the box could
not be confirmed gone (this beats every other code).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import secrets as _random
import shlex
import sys
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import box  # noqa: E402

API = "https://api.github.com"
GIT = "https://github.com"
SECRETS = ("GITHUB_TOKEN_BOX", "CLAUDE_CODE_OAUTH_TOKEN")

OK, NOTHING_RENTED, UNFINISHED, NO_PR = 0, 2, 3, 4

MARK = "box-job: "
LEFTOVER_SUBJECT = "Work the agent left uncommitted when it stopped (box job)"
EMPTY_SUBJECT = "The agent made no commits (box job)"
AGENT_TOOLS = "Bash,Read,Edit,Write,Glob,Grep"

REPO_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+")
REF_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,199}")

# git runs this as `sh -c '<helper> get'` (or store, erase). It reads the token from the environment at that moment
# and answers only `get`, so nothing is stored. With the token unset, as it is for the agent, it offers nothing.
CREDENTIAL_HELPER = ('!f() { test "$1" = get || return 0; test -n "${GITHUB_TOKEN_BOX:-}" || return 0; '
                     "echo username=x-access-token; printf '%s=%s\\n' password \"$GITHUB_TOKEN_BOX\"; }; f")


class JobRefused(Exception):
    """The job cannot start. Nothing was rented."""


# ---------------------------------------------------------------- GitHub, before renting

def _urlopen(method: str, url: str, headers: dict, body: bytes | None) -> tuple[int, bytes]:
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


class GitHub:
    """The starting machine's one door to GitHub: self.opener(method, url, headers, body) -> (status, body bytes).
    The token is in a header inside this process, never on a command line. Tests pass a fake opener or api."""

    def __init__(self, token: str, api: str | None = None, opener=None):
        self.token, self.api, self.opener = token, (api or API).rstrip("/"), opener or _urlopen

    def get(self, path: str) -> tuple[int, dict]:
        headers = {"Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json",
                   "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "box-job"}
        try:
            status, raw = self.opener("GET", self.api + path, headers, None)
        except (OSError, urllib.error.URLError) as e:
            raise JobRefused(f"could not reach GitHub ({e})") from None
        try:
            data = json.loads(raw or b"null")
        except ValueError:
            data = None
        return status, data if isinstance(data, dict) else {}

    def check(self, repo: str, commit: str, base: str | None = None) -> tuple[str, str]:
        """Does the token cover the repo, is the commit in it, and is there a base branch? Returns (the commit's
        full sha, the base branch). Raises JobRefused, naming the repo, on any no."""
        status, data = self.get(f"/repos/{repo}")
        if status == 401:
            raise JobRefused(f"GitHub refused GITHUB_TOKEN_BOX while checking {repo} (401: the token is wrong or "
                             "past its end date)")
        if status != 200:
            raise JobRefused(f"GITHUB_TOKEN_BOX does not cover {repo} (GitHub answered {status}). Add {repo} to the "
                             "token's repositories, with read and write on code and pull requests")
        if (data.get("permissions") or {}).get("push") is False:
            raise JobRefused(f"GITHUB_TOKEN_BOX can read {repo} but cannot push to it")
        base = base or data.get("default_branch") or "main"
        status, c = self.get(f"/repos/{repo}/commits/{urllib.parse.quote(commit, safe='/')}")
        if status != 200 or not c.get("sha"):
            raise JobRefused(f"{commit} is not a commit in {repo} (GitHub answered {status})")
        status, _ = self.get(f"/repos/{repo}/branches/{urllib.parse.quote(base, safe='/')}")
        if status != 200:
            raise JobRefused(f"{repo} has no branch {base} for the pull request to go into (GitHub answered {status})")
        return c["sha"], base


def check_names(repo: str, commit: str, base: str | None) -> None:
    if not REPO_NAME.fullmatch(repo or "") or repo.endswith(".git"):
        raise JobRefused(f"{repo!r} is not a repo name: give it as OWNER/NAME")
    for what, ref in (("commit", commit), ("base branch", base)):
        if ref is not None and (not REF_NAME.fullmatch(ref) or ".." in ref):
            raise JobRefused(f"{ref!r} is not a {what} name")


# ---------------------------------------------------------------- what runs on the box

PROMPT = """You are an agent on a rented server, working alone. No person will read or answer anything you ask, so \
do not ask questions: decide for yourself, and say what you decided in your report.

The repo {repo} is cloned in the current folder, checked out at commit {start} on the branch {branch}.

The job:
{job}

Commit your work with git as you go, in small commits with clear messages. Do not push and do not open a pull \
request: when you stop, your branch is pushed and a pull request is opened for you, even if you run out of time, so \
commit early. Never print or write any token or key.

When you stop, write a short report to the file $HOME/job-report.md (outside the repo). Its first line is exactly \
`Finished: yes` if the whole job is done, or `Finished: no` if it is not. Then say what you did, what you checked, \
and anything left to do.
"""

# Opens the pull request from the box. The token comes from the environment into a header in this process.
PR_PY = r'''
import json, os, sys, urllib.error, urllib.request
e = os.environ
try:
    with open(e["BOX_REPORT"], encoding="utf-8", errors="replace") as f:
        report = f.read().strip()
except OSError:
    report = ""
done = e["BOX_DONE"] == "yes"
job = e["BOX_JOB"].strip()
short = " ".join(job.split())
short = short if len(short) <= 60 else short[:57].rstrip() + "..."
title = ("" if done else "[unfinished] ") + "Box job: " + (short or "(no words)")
quoted = "\n".join("> " + ln for ln in job.splitlines()) or "> (empty)"
body = ("**Finished: " + ("yes" if done else "no") + "** (" + e["BOX_WHY"] + ")\n\n"
        "**Started from:** `" + e["BOX_START"] + "`, with " + e["BOX_COMMITS"] + " commit(s) on top\n\n"
        "**The job:**\n\n" + quoted + "\n\n"
        "## What the agent reported\n\n" + (report or "(The agent wrote no report.)")[:60000] + "\n\n"
        "---\nMade by an agent on a rented box (HQ #215). The box is deleted when the job ends.\n")
data = json.dumps({"title": title, "head": e["BOX_HEAD"], "base": e["BOX_BASE"], "body": body}).encode()
req = urllib.request.Request(e["BOX_API"].rstrip("/") + "/repos/" + e["BOX_REPO"] + "/pulls", data=data,
                             method="POST", headers={"Authorization": "Bearer " + e["GITHUB_TOKEN_BOX"],
                                                     "Accept": "application/vnd.github+json",
                                                     "X-GitHub-Api-Version": "2022-11-28",
                                                     "Content-Type": "application/json", "User-Agent": "box-job"})
try:
    with urllib.request.urlopen(req, timeout=60) as r:
        print(json.load(r)["html_url"])
except urllib.error.HTTPError as x:
    sys.exit("GitHub answered %s: %s" % (x.code, x.read(500).decode("utf-8", "replace")))
except (urllib.error.URLError, OSError, ValueError, KeyError) as x:
    sys.exit("could not open the pull request: %s" % x)
'''

# The fixed script. Every @@NAME@@ is replaced by a shell-quoted value; none of them is a secret. Both secrets are
# already in the environment (box.py exports them from ssh's input).
SCRIPT = r'''set -u
export GIT_TERMINAL_PROMPT=0 GIT_ASKPASS=/bin/false SSH_ASKPASS=/bin/false
job_repo=@@REPO@@
job_url=@@URL@@
job_start=@@START@@
job_base=@@BASE@@
job_branch=@@BRANCH@@
job_text=@@JOB@@
job_prompt=@@PROMPT@@
job_limit=@@LIMIT@@
job_api=@@API@@
job_helper=@@HELPER@@
job_pr_py=@@PR_PY@@
job_report="$HOME/job-report.md"
say() { printf 'box-job: %s\n' "$*"; }
fail() { say "failed: $*"; exit 1; }
gh_git() { git -c credential.helper= -c "credential.helper=$job_helper" "$@"; }

[ -n "${GITHUB_TOKEN_BOX:-}" ] || fail "GITHUB_TOKEN_BOX did not reach the box"
for job_tool in git python3 timeout curl; do
  command -v "$job_tool" >/dev/null 2>&1 || fail "$job_tool is not installed on the box"
done
rm -f "$job_report"
say "cloning $job_repo"
gh_git clone -q --no-checkout "$job_url" "$HOME/repo" || fail "could not clone $job_repo"
cd "$HOME/repo" || fail "the clone made no folder"
git checkout -q -b "$job_branch" "$job_start" || fail "could not check out $job_start"
git config user.name "Box agent"
git config user.email "box-agent@users.noreply.github.com"

export PATH="$HOME/.local/bin:$PATH"
if ! command -v claude >/dev/null 2>&1; then
  say "installing Claude Code"
  curl -fsSL https://claude.ai/install.sh -o "$HOME/claude-install.sh" || fail "could not download the Claude Code installer"
  bash "$HOME/claude-install.sh" >"$HOME/claude-install.log" 2>&1 || { tail -n 20 "$HOME/claude-install.log"; fail "could not install Claude Code"; }
fi

say "agent starting, for up to $job_limit s"
timeout -k 30 "$job_limit" env -u GITHUB_TOKEN_BOX claude -p "$job_prompt" --allowedTools @@TOOLS@@ \
  --disallowedTools AskUserQuestion </dev/null
job_exit=$?
say "agent stopped (exit $job_exit)"
cd "$HOME/repo" || fail "the repo folder is gone"

job_first=$(head -n 1 "$job_report" 2>/dev/null | tr -d '*#_` \t\r' | tr '[:upper:]' '[:lower:]')
if [ "$job_exit" = 124 ] || [ "$job_exit" = 137 ]; then job_done=no; job_why="the agent ran out of time after $job_limit s"
elif [ "$job_exit" != 0 ]; then job_done=no; job_why="the agent exited $job_exit"
elif [ ! -s "$job_report" ]; then job_done=no; job_why="the agent wrote no report"
elif [ "$job_first" = "finished:yes" ]; then job_done=yes; job_why="the agent says it finished"
else job_done=no; job_why="the agent's report does not say it finished"
fi

if [ -n "$(git status --porcelain 2>/dev/null)" ]; then
  git add -A && git commit -q --no-verify -m @@LEFTOVER@@ && say "committed the work the agent left uncommitted"
fi
if [ "$(git rev-list --count "$job_start..HEAD" 2>/dev/null)" = 0 ]; then
  git commit -q --no-verify --allow-empty -m @@EMPTY@@
fi
job_commits=$(git rev-list --count "$job_start..HEAD" 2>/dev/null || echo "?")

say "finished $job_done $job_why"
say "report begins"
if [ -s "$job_report" ]; then cat "$job_report"; printf '\n'; else echo "(The agent wrote no report.)"; fi
say "report ends"

say "pushing $job_branch ($job_commits commits)"
gh_git push -q origin "HEAD:refs/heads/$job_branch" || fail "could not push $job_branch to $job_repo"
job_pr=$(BOX_API="$job_api" BOX_REPO="$job_repo" BOX_HEAD="$job_branch" BOX_BASE="$job_base" BOX_JOB="$job_text" \
  BOX_START="$job_start" BOX_DONE="$job_done" BOX_WHY="$job_why" BOX_REPORT="$job_report" \
  BOX_COMMITS="$job_commits" python3 -c "$job_pr_py") || fail "could not open the pull request"
say "pr $job_pr"
'''


def job_command(*, repo: str, start: str, base: str, branch: str, job: str, agent_timeout: float,
                git_base: str = GIT, api_base: str = API) -> str:
    """The script the box runs. It holds no secret."""
    values = {
        "REPO": repo, "URL": f"{git_base.rstrip('/')}/{repo}.git", "START": start, "BASE": base, "BRANCH": branch,
        "JOB": job, "PROMPT": PROMPT.format(repo=repo, start=start, branch=branch, job=job.strip()),
        "LIMIT": str(int(agent_timeout)), "API": api_base, "HELPER": CREDENTIAL_HELPER, "PR_PY": PR_PY,
        "TOOLS": AGENT_TOOLS, "LEFTOVER": LEFTOVER_SUBJECT, "EMPTY": EMPTY_SUBJECT,
    }
    script = SCRIPT
    for k, v in values.items():
        script = script.replace(f"@@{k}@@", shlex.quote(v))
    return script


# ---------------------------------------------------------------- the job

@dataclass
class JobResult:
    box: box.Result
    branch: str
    pr_url: str | None = None
    finished: bool = False
    why: str = ""
    report: str = ""
    code: int = NO_PR
    secret_names: list[str] = field(default_factory=list)


def exit_code(r: JobResult) -> int:
    if not r.box.gone:
        return box.GONE_NOT_CONFIRMED
    if r.pr_url:
        return OK if r.finished else UNFINISHED
    return NO_PR


def read_markers(output: str) -> dict:
    """What the box's script said, from its `box-job:` lines. Only lines after the last `agent stopped` count for
    the ending, so nothing the agent printed can stand in for them."""
    lines = output.splitlines()
    stops = [i for i, ln in enumerate(lines) if ln == MARK + "agent stopped" or ln.startswith(MARK + "agent stopped (")]
    first = stops[-1] if stops else 0
    got: dict = {"started": bool(stops)}
    begin = None
    for i in range(first, len(lines)):
        ln = lines[i]
        if not ln.startswith(MARK):
            continue
        rest = ln[len(MARK):]
        if rest.startswith("finished "):
            parts = rest.split(" ", 2)
            got["finished"], got["why"] = parts[1] == "yes", (parts[2] if len(parts) > 2 else "")
        elif rest.startswith("pr "):
            got["pr"] = rest[3:].strip() or None
        elif rest.startswith("failed: "):
            got["failed"] = rest[len("failed: "):]
        elif rest == "report begins":
            begin = i
        elif rest == "report ends" and begin is not None:
            got["report"] = "\n".join(lines[begin + 1:i]).strip()
            begin = None
    return got


def new_branch(now: datetime | None = None) -> str:
    stamp = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).strftime(box.STAMP)
    return f"box/job-{stamp}-{_random.token_hex(3)}"


def run_job(repo: str, commit: str, text: str, *, github: GitHub, secrets: dict[str, str], base: str | None = None,
            branch: str | None = None, agent_timeout: float = 3600, setup_timeout: float = 900, git_base: str = GIT,
            api_base: str = API, box_opts: dict | None = None, out=None, err=None,
            now: datetime | None = None) -> JobResult:
    """Check with GitHub, then rent a box that does the job and opens the pull request, then delete the box.
    Raises JobRefused before anything is rented; after that it never raises for a failed step."""
    out = out or sys.stdout
    check_names(repo, commit, base)
    missing = [n for n in SECRETS if not secrets.get(n)]
    if missing:
        raise JobRefused(f"not set: {', '.join(missing)}")
    if not text.strip():
        raise JobRefused("the job has no words")
    sha, base = github.check(repo, commit, base)
    branch = branch or new_branch(now)
    command = job_command(repo=repo, start=sha, base=base, branch=branch, job=text, agent_timeout=agent_timeout,
                          git_base=git_base, api_base=api_base)
    sent = {n: secrets[n] for n in SECRETS}  # the only GitHub credential that goes to the box is GITHUB_TOKEN_BOX
    opts = dict(box_opts or {})
    opts.update(secrets=sent, cmd_timeout=agent_timeout + setup_timeout, out=out)
    if err is not None:
        opts["err"] = err
    res = box.run_box(command, **opts)

    got = read_markers(res.output)
    jr = JobResult(box=res, branch=branch, pr_url=got.get("pr"), finished=bool(got.get("finished")),
                   report=got.get("report", ""), secret_names=sorted(sent))
    jr.why = got.get("why") or ""
    if not jr.pr_url:
        failed = got.get("failed") or res.error or f"the box's script ended with code {res.code} before it said why"
        jr.finished = False
        jr.why = f"{jr.why}; {failed}" if jr.why else failed
    jr.code = exit_code(jr)
    summary(jr, out)
    return jr


def summary(jr: JobResult, out) -> None:
    lines = [f"job: finished: {'yes' if jr.finished else 'no'} ({jr.why})"]
    if jr.pr_url:
        lines.append(f"job: pull request: {jr.pr_url}")
    else:
        lines.append("job: no pull request came back")
    lines.append(f"job: branch: {jr.branch}")
    lines.append("job: what the agent reported:")
    lines += ["    " + ln for ln in (jr.report or "(no report came back)").splitlines()]
    if not jr.box.gone:
        lines.append("job: the box was NOT confirmed gone: see the BOX NOT CONFIRMED GONE lines above")
    try:
        out.write("\n".join(lines) + "\n")
        out.flush()
    except (OSError, ValueError):
        pass


# ---------------------------------------------------------------- the command line

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="job.py", description="An agent on a box does a job on a repo and opens a "
                                 "pull request; then the box is deleted.")
    ap.add_argument("--repo", required=True, help="OWNER/NAME on GitHub; GITHUB_TOKEN_BOX must cover it")
    ap.add_argument("--commit", required=True, help="the starting commit: a sha, a branch or a tag")
    src = ap.add_mutually_exclusive_group(required=True)
    src.add_argument("--job", help="the job, in words")
    src.add_argument("--job-file", help="a file holding the job, in words")
    ap.add_argument("--base", help="the branch the pull request goes into (default: the repo's default branch)")
    ap.add_argument("--timeout", type=float, default=3600, help="seconds the agent may work (default 3600)")
    ap.add_argument("--region", default=box.REGION)
    ap.add_argument("--plan", default=box.PLAN)
    ap.add_argument("--os", type=int, default=box.OS_ID, dest="os_id")
    ap.add_argument("--up-timeout", type=float, default=900, help="seconds to rent the box and reach ssh")
    a = ap.parse_args(argv)

    missing = [t for t in ("vultr-cli", "ssh", "ssh-keygen") if not box.shutil.which(t)]
    if missing:
        print(f"job: not installed here: {', '.join(missing)}. Nothing was rented.", file=sys.stderr)
        return NOTHING_RENTED
    unset = [n for n in ("VULTR_API_KEY",) + SECRETS if not os.environ.get(n)]
    if unset:
        print(f"job: not set in the environment: {', '.join(unset)}. Nothing was rented.", file=sys.stderr)
        return NOTHING_RENTED
    try:
        text = a.job if a.job is not None else Path(a.job_file).read_text(encoding="utf-8")
    except OSError as e:
        print(f"job: cannot read the job file ({e}). Nothing was rented.", file=sys.stderr)
        return NOTHING_RENTED
    secrets = {n: os.environ[n] for n in SECRETS}
    try:
        jr = run_job(a.repo, a.commit, text, github=GitHub(secrets["GITHUB_TOKEN_BOX"], api=API), secrets=secrets,
                     base=a.base, agent_timeout=a.timeout,
                     box_opts=dict(region=a.region, plan=a.plan, os_id=a.os_id, up_timeout=a.up_timeout))
    except JobRefused as e:
        print(f"job: {e}. Nothing was rented.", file=sys.stderr)
        return NOTHING_RENTED
    return jr.code


if __name__ == "__main__":
    sys.exit(main())
