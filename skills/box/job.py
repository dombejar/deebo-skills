#!/usr/bin/env python3
"""A job on a box (HQ #215): an agent on a rented box does a job on a GitHub repo, and the result comes back as a
pull request before the box is deleted.

    python job.py --repo OWNER/NAME --commit SHA_OR_REF --job "what to do" [--base BRANCH] [--timeout 3600]
                  [--region lax] [--plan vc2-2c-4gb] [--os 2284] [--up-timeout 900]

Needs VULTR_API_KEY, CLAUDE_CODE_OAUTH_TOKEN and GITHUB_TOKEN_BOX in the environment.

1. Before anything is rented, the job's size is checked, and GitHub is asked, with GITHUB_TOKEN_BOX, whether the token
   covers the repo and may push to it, the commit is in it, and the base branch exists. Any "no" stops here, with a
   message that names the repo.
2. box.run_box (HQ #212) rents a box with a second user, `agent`, and runs one fixed script on it as the non-root user
   `box`. The two secrets go on ssh's input, as every box secret does, so they are in box's processes only. The script
   clones the repo into box's own home (closed to agent) and hands agent a copy as a git bundle. Agent runs Claude
   Code headless (`claude -p`, input closed, AskUserQuestion refused) under its own time limit, through the one
   program box may run as agent (AGENT_RUNNER, made at first boot). Agent gets the Claude token on that program's
   input and never gets GITHUB_TOKEN_BOX: it is another user, so it cannot read box's processes or home.
3. However the agent stops (done, failed, out of time), agent's processes are killed, its work (with anything left
   uncommitted as one more commit) comes back to box as a bundle, which is data only: box runs no git command in a
   repo agent could write. Box pushes the branch and opens the pull request, retrying each a few times, marked
   `[unfinished]` unless the agent finished. If the push fails for good, the work comes back to this machine as a
   bundle file. The agent's report goes in the pull request's body and on this machine's stdout.
4. box.run_box deletes the box and confirms it is gone.

GITHUB_TOKEN_BOX reaches git through a credential helper that reads it from the environment each time, answers only
for the repo's host, and stores nothing. No credential file, no .netrc, no remote URL and no command line holds it, on
the box or here.

Doors to the outside, each one a seam a test swaps for a fake: GitHub (the pre-check) goes through GitHub.opener;
the box goes through box.run_box and its own seams (box_opts); the box's git and API addresses are git_base and
api_base.

Exit codes: 0 the agent finished and the pull request is open; 3 the pull request is open but the job did not finish;
4 no pull request came back; 2 nothing was rented (a key, a tool, the job's size or the token's cover is wrong);
90 the box could not be confirmed gone (this beats every other code).
"""
from __future__ import annotations

import argparse
import base64
import binascii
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
INDENT = "    "  # every line the agent's side prints, and every report line, starts with this, so none is a MARK line
LEFTOVER_SUBJECT = "Work the agent left uncommitted when it stopped (box job)"
EMPTY_SUBJECT = "The agent made no commits (box job)"
AGENT_TOOLS = "Bash,Read,Edit,Write,Glob,Grep"
AGENT_RUNNER_PATH = box.AGENT_RUNNER

# Sizes, checked before anything is rented. The box's script reaches bash as one command-line string, which Linux
# caps at 128 KiB, and holds the job twice (as itself and in the prompt). GitHub caps a pull request's body at 65536
# characters; the body holds the job, and the report is cut to fit.
JOB_MAX_BYTES = 20_000
SCRIPT_MAX_BYTES = 100_000
BUNDLE_BACK_MAX = 50_000_000  # the most a failed push's work may be, to come back over ssh's output
RETRY_PAUSE = 10  # seconds before the 2nd try of a push or pull request; 2x that before the 3rd

REPO_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+")
REF_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,199}")
PLACEHOLDER = re.compile(r"@@([A-Z_]+)@@")

# git runs this as `sh -c '<helper> get'` (or store, erase), with what it wants on the input. It reads the token from
# the environment at that moment, answers only `get` and only for the host in JOB_GIT_HOST, so nothing is stored and
# nothing goes to another host. With the token unset, it offers nothing.
CREDENTIAL_HELPER = ('!f() { test "$1" = get || return 0; test -n "${GITHUB_TOKEN_BOX:-}" || return 0; h=; '
                     'while IFS= read -r l; do case "$l" in host=*) h=${l#host=} ;; esac; done; '
                     'test -n "$h" && test "$h" = "${JOB_GIT_HOST:-}" || return 0; '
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

    @staticmethod
    def _refuse_odd(status: int, data: dict, repo: str) -> None:
        """The answers that mean the same whatever was asked: a bad token, a refusal, a GitHub fault."""
        said = str(data.get("message") or "").strip()
        if status == 401:
            raise JobRefused(f"GitHub refused GITHUB_TOKEN_BOX while checking {repo} (401: the token is wrong or "
                             "past its end date)")
        if status == 429 or (status == 403 and "rate limit" in said.lower()):
            raise JobRefused(f"GitHub's rate limit stopped the check of {repo} ({status}: {said or 'no message'}). "
                             "Try again later")
        if status == 403:
            raise JobRefused(f"GitHub refused GITHUB_TOKEN_BOX on {repo} ({status}: {said or 'no message'}). The "
                             f"token may lack read on {repo}'s code, or an organization may block it")
        if status >= 500:
            raise JobRefused(f"GitHub had a fault while checking {repo} (it answered {status}). Try again later")

    def check(self, repo: str, commit: str, base: str | None = None) -> tuple[str, str]:
        """Does the token cover the repo and may it push, is the commit in it, and is there a base branch? Returns (the
        commit's full sha, the base branch). Raises JobRefused, naming the repo, on any no."""
        status, data = self.get(f"/repos/{repo}")
        self._refuse_odd(status, data, repo)
        if status != 200:
            raise JobRefused(f"GITHUB_TOKEN_BOX does not cover {repo} (GitHub answered {status}). Add {repo} to the "
                             "token's repositories, with read and write on code and pull requests")
        perms = data.get("permissions")
        if not isinstance(perms, dict):
            raise JobRefused(f"GitHub did not say whether GITHUB_TOKEN_BOX may push to {repo}, so the job would "
                             "likely fail at the push")
        if perms.get("push") is not True:
            raise JobRefused(f"GITHUB_TOKEN_BOX can read {repo} but cannot push to it")
        base = base or data.get("default_branch") or "main"
        status, c = self.get(f"/repos/{repo}/commits/{urllib.parse.quote(commit, safe='/')}")
        self._refuse_odd(status, c, repo)
        if status != 200 or not c.get("sha"):
            raise JobRefused(f"{commit} is not a commit in {repo} (GitHub answered {status})")
        status, b = self.get(f"/repos/{repo}/branches/{urllib.parse.quote(base, safe='/')}")
        self._refuse_odd(status, b, repo)
        if status != 200:
            raise JobRefused(f"{repo} has no branch {base} for the pull request to go into (GitHub answered {status})")
        return c["sha"], base


def check_names(repo: str, commit: str, base: str | None) -> None:
    if not REPO_NAME.fullmatch(repo or "") or repo.endswith(".git"):
        raise JobRefused(f"{repo!r} is not a repo name: give it as OWNER/NAME")
    for what, ref in (("commit", commit), ("base branch", base)):
        if ref is not None and (not REF_NAME.fullmatch(ref) or ".." in ref):
            raise JobRefused(f"{ref!r} is not a {what} name")


def check_job(text: str) -> None:
    if not text.strip():
        raise JobRefused("the job has no words")
    size = len(text.encode("utf-8"))
    if size > JOB_MAX_BYTES:
        raise JobRefused(f"the job is {size} bytes; the most a job may be is {JOB_MAX_BYTES} bytes (the box gets it "
                         "on one command line, and the pull request's body holds it). Shorten it, or put the long "
                         "part in the repo and point the job at it")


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

# The one program the user `box` may run as the user `agent` (box.py's cloud-init puts it at AGENT_RUNNER_PATH, owned
# by root, with a sudoers rule that allows only it). Everything the agent's side does is in here.
AGENT_RUNNER = r'''#!/bin/bash
# box-agent (HQ #215). The user `box` may run this one program as the user `agent`, and nothing else (sudoers). It
# runs Claude Code for a box job in agent's own home. agent holds no GitHub credential, and as another user it cannot
# read the processes or the home of `box`, which hold GITHUB_TOKEN_BOX.
#   box-agent setup BUNDLE BRANCH            clone the starting commit from BUNDLE; install Claude Code if it is missing
#   box-agent run LIMIT TOOLS PROMPT         run Claude Code for up to LIMIT s; its token is the first line of input
#   box-agent save REPORT OUT START SUBJECT  copy the report into REPORT; write the work as a git bundle into OUT, with
#                                            anything left uncommitted as one more commit named SUBJECT
#   box-agent stop                           kill every process of agent's
set -u
umask 022
export PATH="$HOME/.local/bin:$PATH" GIT_TERMINAL_PROMPT=0
repo="$HOME/repo"
say() { printf 'box-agent: %s\n' "$*"; }
g() { git -c core.hooksPath=/dev/null -c core.fsmonitor=false -c commit.gpgSign=false "$@"; }
mode=${1:-}
[ $# -gt 0 ] && shift
case "$mode" in
setup)
  [ $# = 2 ] || { say "setup takes BUNDLE BRANCH"; exit 2; }
  rm -rf "$repo" "$HOME/job-report.md"
  git clone -q -b "$2" "$1" "$repo" || { say "could not clone the starting commit"; exit 1; }
  git -C "$repo" remote remove origin
  git -C "$repo" config user.name "Box agent"
  git -C "$repo" config user.email "box-agent@users.noreply.github.com"
  if ! command -v claude >/dev/null 2>&1; then
    say "installing Claude Code"
    curl -fsSL https://claude.ai/install.sh -o "$HOME/claude-install.sh" || { say "could not download the Claude Code installer"; exit 1; }
    bash "$HOME/claude-install.sh" >"$HOME/claude-install.log" 2>&1 || { tail -n 20 "$HOME/claude-install.log"; say "could not install Claude Code"; exit 1; }
    command -v claude >/dev/null 2>&1 || { say "Claude Code is not on the path after installing it"; exit 1; }
  fi ;;
run)
  [ $# = 3 ] || { say "run takes LIMIT TOOLS PROMPT"; exit 2; }
  IFS= read -r CLAUDE_CODE_OAUTH_TOKEN || true
  export CLAUDE_CODE_OAUTH_TOKEN
  cd "$repo" || { say "the repo folder is gone"; exit 1; }
  exec timeout -k 30 "$1" claude -p "$3" --allowedTools "$2" --disallowedTools AskUserQuestion </dev/null ;;
save)
  [ $# = 4 ] || { say "save takes REPORT OUT START SUBJECT"; exit 2; }
  report=$1 out=$2 start=$3 subject=$4 code=0
  : > "$out"
  if [ -f "$HOME/job-report.md" ]; then head -c 200000 "$HOME/job-report.md" > "$report"; fi
  cd "$repo" || { say "the repo folder is gone"; exit 1; }
  head=$(g rev-parse -q --verify 'HEAD^{commit}') || { say "the repo has no commit checked out"; exit 1; }
  tip=$head idx="$HOME/.box-save-index"
  rm -f "$idx"
  if GIT_INDEX_FILE=$idx g read-tree "$head" && GIT_INDEX_FILE=$idx g add -A . && tree=$(GIT_INDEX_FILE=$idx g write-tree); then
    if [ "$tree" != "$(g rev-parse "$head^{tree}")" ]; then
      tip=$(g -c user.name="Box agent" -c user.email=box-agent@users.noreply.github.com commit-tree "$tree" -p "$head" -m "$subject") \
        || { tip=$head; code=3; say "could not commit the work the agent left uncommitted"; }
    fi
  else
    code=3; say "could not gather the work the agent left uncommitted"
  fi
  rm -f "$idx"
  g update-ref refs/box/out "$tip" || { say "could not mark the work"; exit 1; }
  [ "$tip" = "$start" ] && exit "$code"
  g bundle create -q - refs/box/out "^$start" > "$out" 2>/dev/null \
    || g bundle create -q - refs/box/out > "$out" || { say "could not bundle the work"; exit 1; }
  exit "$code" ;;
stop)
  kill -KILL -1 2>/dev/null
  exit 0 ;;
*)
  say "no such step: $mode"; exit 2 ;;
esac
'''

# Opens the pull request from the box. The token comes from the environment into a header in this process. A fault
# or a lost answer is tried again; a pull request that already exists for the branch is found and given back.
PR_PY = r'''
import json, os, sys, time, urllib.error, urllib.parse, urllib.request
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
head = ("**Finished: " + ("yes" if done else "no") + "** (" + e["BOX_WHY"] + ")\n\n"
        "**Started from:** `" + e["BOX_START"] + "`, with " + e["BOX_COMMITS"] + " commit(s) on top\n\n"
        "**The job:**\n\n" + quoted + "\n\n## What the agent reported\n\n")
tail = "\n\n---\nMade by an agent on a rented box (HQ #215). The box is deleted when the job ends.\n"
room = 65000 - len(head) - len(tail)
report = report or "(The agent wrote no report.)"
if len(report) > room:
    cut = "\n\n(The report was cut here to fit in a pull request.)"
    report = report[:max(0, room - len(cut))] + cut
body = head + report + tail
api = e["BOX_API"].rstrip("/") + "/repos/" + e["BOX_REPO"]
hdrs = {"Authorization": "Bearer " + e["GITHUB_TOKEN_BOX"], "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28", "Content-Type": "application/json", "User-Agent": "box-job"}
def call(method, url, data=None):
    req = urllib.request.Request(url, data=data, method=method, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as x:
        return x.code, x.read(2000).decode("utf-8", "replace")
    except (urllib.error.URLError, OSError) as x:
        return 0, str(x)
def existing():
    owner = e["BOX_REPO"].split("/")[0]
    q = urllib.parse.urlencode({"head": owner + ":" + e["BOX_HEAD"], "state": "all"})
    status, text = call("GET", api + "/pulls?" + q)
    try:
        found = json.loads(text) if status == 200 else []
        return found[0]["html_url"] if found else None
    except (ValueError, KeyError, IndexError, TypeError):
        return None
data = json.dumps({"title": title, "head": e["BOX_HEAD"], "base": e["BOX_BASE"], "body": body}).encode()
pause, last = float(e["BOX_PAUSE"]), ""
for attempt in range(3):
    status, text = call("POST", api + "/pulls", data)
    if 200 <= status < 300:
        try:
            print(json.loads(text)["html_url"])
            sys.exit(0)
        except (ValueError, KeyError, TypeError):
            last = "GitHub answered %s without a link" % status
    elif status == 422 and "already exists" in text:
        url = existing()
        if url:
            print(url)
            sys.exit(0)
        last = "GitHub says a pull request already exists, but it could not be found"
    else:
        last = "GitHub answered %s: %s" % (status, text[:500]) if status else "could not reach GitHub: " + text
        if status and status < 500 and status not in (403, 429):
            break
    if attempt < 2:
        print("pull request try %d of 3 failed (%s); trying again" % (attempt + 1, last[:200]), file=sys.stderr)
        time.sleep(pause * (attempt + 1))
    else:
        url = existing()
        if url:
            print(url)
            sys.exit(0)
sys.exit("could not open the pull request: " + last)
'''

# The fixed script. Each @@NAME@@ is replaced, in one pass, by a shell-quoted value; none of them is a secret. Both
# secrets are already in this script's environment (box.py exports them from ssh's input), and stay in box's processes.
SCRIPT = r'''set -u
umask 077
export GIT_TERMINAL_PROMPT=0 GIT_ASKPASS=/bin/false SSH_ASKPASS=/bin/false
job_repo=@@REPO@@
job_url=@@URL@@
export JOB_GIT_HOST=@@GIT_HOST@@
job_start=@@START@@
job_base=@@BASE@@
job_branch=@@BRANCH@@
job_text=@@JOB@@
job_prompt=@@PROMPT@@
job_limit=@@LIMIT@@
job_api=@@API@@
job_helper=@@HELPER@@
job_pr_py=@@PR_PY@@
job_runner=@@RUNNER@@
job_tools=@@TOOLS@@
job_leftover=@@LEFTOVER@@
job_empty=@@EMPTY@@
job_pause=@@PAUSE@@
job_back_max=@@BACK_MAX@@
job_git="$HOME/job-repo.git"
say() { printf 'box-job: %s\n' "$*"; }
fail() { say "failed: $*"; exit 1; }
indent() { while IFS= read -r job_l || [ -n "$job_l" ]; do printf '    %s\n' "$job_l"; done; }
# Every git command here runs in box's own repo, which agent cannot write; still, none runs a hook, an fsmonitor, an
# ssh or askpass program, a signing program or the ext transport, and only this job's credential helper is asked.
sg() { git -c core.hooksPath=/dev/null -c core.fsmonitor=false -c core.sshCommand=false \
  -c core.askPass=/bin/false -c protocol.ext.allow=never -c commit.gpgSign=false -c tag.gpgSign=false \
  -c credential.helper= "$@"; }
safe_git() { sg -C "$job_git" "$@"; }
gh_git() { safe_git -c "credential.helper=$job_helper" "$@"; }
# One step on agent's side, under a time limit. Its lines are printed indented, so none can pass for a box-job: line.
# Afterwards every process of agent's is killed, so nothing it left running can print or write later.
agent_step() {
  local job_secs=$1; shift
  { timeout -k 30 "$job_secs" sudo -n -H -u agent -- "$job_runner" "$@" 2>&1; echo "$?" > "$HOME/job-step-exit"
    sudo -n -H -u agent -- "$job_runner" stop </dev/null >/dev/null 2>&1; } | indent
  return "$(cat "$HOME/job-step-exit" 2>/dev/null || echo 125)"
}
bring_back() {
  safe_git bundle create -q "$HOME/job-back.bundle" "refs/heads/$job_branch" "^$job_start" 2>/dev/null \
    || safe_git bundle create -q "$HOME/job-back.bundle" "refs/heads/$job_branch" || { say "note: could not bundle the work to bring it back"; return; }
  job_size=$(wc -c < "$HOME/job-back.bundle")
  if [ "$job_size" -gt "$job_back_max" ]; then
    say "note: the work is $job_size bytes, over the $job_back_max that can come back; it is lost with the box"
    return
  fi
  say "bundle begins"
  base64 -w 76 "$HOME/job-back.bundle" | sed 's/^/box-job: bundle-data /'
  say "bundle ends"
}

[ -n "${GITHUB_TOKEN_BOX:-}" ] || fail "GITHUB_TOKEN_BOX did not reach the box"
[ -n "${CLAUDE_CODE_OAUTH_TOKEN:-}" ] || fail "CLAUDE_CODE_OAUTH_TOKEN did not reach the box"
for job_tool in git python3 timeout curl sudo base64 sed; do
  command -v "$job_tool" >/dev/null 2>&1 || fail "$job_tool is not installed on the box"
done
sudo -n -l -u agent -- "$job_runner" >/dev/null 2>&1 || fail "the box may not run $job_runner as the user agent (the box's first boot sets that up)"
chmod 700 "$HOME" || fail "could not close $HOME to the agent"
job_hand=$(mktemp -d "${TMPDIR:-/tmp}/box-job.XXXXXX") || fail "could not make the hand-off folder"
trap 'rm -rf "$job_hand"' EXIT

say "cloning $job_repo"
sg -c "credential.helper=$job_helper" clone -q --bare "$job_url" "$job_git" || fail "could not clone $job_repo"
if ! safe_git cat-file -e "$job_start^{commit}" 2>/dev/null; then
  gh_git fetch -q "$job_url" "$job_start" || fail "could not fetch $job_start from $job_repo"
fi
safe_git update-ref "refs/heads/$job_branch" "$job_start" || fail "could not make the branch $job_branch"
# The hand-off folder is box's. agent may read the starting bundle and write the two empty files, nothing more.
safe_git bundle create -q "$job_hand/start.bundle" "refs/heads/$job_branch" || fail "could not hand the repo to the agent"
: > "$job_hand/report.md" && : > "$job_hand/out.bundle" || fail "could not make the hand-off files"
chmod 755 "$job_hand" && chmod 644 "$job_hand/start.bundle" && chmod 666 "$job_hand/report.md" "$job_hand/out.bundle" \
  || fail "could not open the hand-off folder to the agent"

say "setting up the agent"
agent_step 600 setup "$job_hand/start.bundle" "$job_branch" </dev/null || fail "could not set up the agent (the box-agent lines above say why)"

say "agent starting as the user agent, for up to $job_limit s"
printf '%s\n' "$CLAUDE_CODE_OAUTH_TOKEN" | agent_step "$((job_limit + 60))" run "$job_limit" "$job_tools" "$job_prompt"
job_exit=$?
say "agent stopped (exit $job_exit)"

agent_step 300 save "$job_hand/report.md" "$job_hand/out.bundle" "$job_start" "$job_leftover" </dev/null
job_save=$?
case "$job_save" in
  0) ;;
  3) say "note: the work the agent left uncommitted could not be saved; its commits were" ;;
  *) say "note: the agent's work could not be saved (step exit $job_save); the box-agent lines above say why" ;;
esac
if [ -s "$job_hand/out.bundle" ]; then
  safe_git fetch -q "$job_hand/out.bundle" "+refs/box/out:refs/heads/$job_branch" \
    || say "note: the agent's work could not be read back; the branch holds only the starting commit"
fi
[ "$(safe_git log -1 --format=%s "refs/heads/$job_branch")" = "$job_leftover" ] && say "committed the work the agent left uncommitted"

job_first=$(head -n 1 "$job_hand/report.md" 2>/dev/null | tr -d '*#_` \t\r' | tr '[:upper:]' '[:lower:]')
if [ "$job_exit" = 124 ] || [ "$job_exit" = 137 ]; then job_done=no; job_why="the agent ran out of time after $job_limit s"
elif [ "$job_exit" != 0 ]; then job_done=no; job_why="the agent exited $job_exit"
elif [ ! -s "$job_hand/report.md" ]; then job_done=no; job_why="the agent wrote no report"
elif [ "$job_first" = "finished:yes" ]; then job_done=yes; job_why="the agent says it finished"
else job_done=no; job_why="the agent's report does not say it finished"
fi

job_tip=$(safe_git rev-parse "refs/heads/$job_branch") || fail "the branch $job_branch is gone"
if [ "$(safe_git rev-list --count "$job_start..$job_tip")" = 0 ]; then
  job_tip=$(safe_git -c user.name="Box agent" -c user.email=box-agent@users.noreply.github.com \
    commit-tree "$job_tip^{tree}" -p "$job_tip" -m "$job_empty") && safe_git update-ref "refs/heads/$job_branch" "$job_tip" \
    || fail "could not make the empty commit that carries the report"
fi
job_commits=$(safe_git rev-list --count "$job_start..$job_tip" 2>/dev/null || echo "?")

say "head $job_tip"
say "finished $job_done $job_why"
say "report begins"
if [ -s "$job_hand/report.md" ]; then indent < "$job_hand/report.md"; else echo "    (The agent wrote no report.)"; fi
say "report ends"

say "pushing $job_branch ($job_commits commits)"
job_pushed=no
for job_try in 1 2 3; do
  if gh_git push -q "$job_url" "refs/heads/$job_branch:refs/heads/$job_branch"; then job_pushed=yes; break; fi
  if [ "$job_try" != 3 ]; then say "note: push try $job_try of 3 failed; trying again"; sleep "$((job_pause * job_try))"; fi
done
if [ "$job_pushed" != yes ]; then
  bring_back
  fail "could not push $job_branch to $job_repo"
fi
job_pr=$(BOX_API="$job_api" BOX_REPO="$job_repo" BOX_HEAD="$job_branch" BOX_BASE="$job_base" BOX_JOB="$job_text" \
  BOX_START="$job_start" BOX_DONE="$job_done" BOX_WHY="$job_why" BOX_REPORT="$job_hand/report.md" \
  BOX_COMMITS="$job_commits" BOX_PAUSE="$job_pause" python3 -c "$job_pr_py") \
  || fail "could not open the pull request (the branch $job_branch is pushed)"
say "pr $job_pr"
'''


def job_command(*, repo: str, start: str, base: str, branch: str, job: str, agent_timeout: float,
                git_base: str = GIT, api_base: str = API, pause: float = RETRY_PAUSE,
                back_max: int = BUNDLE_BACK_MAX) -> str:
    """The script the box runs. It holds no secret. Every @@NAME@@ in SCRIPT is replaced in one pass, so a marker
    inside a value (the job may quote one) is left as it is."""
    values = {
        "REPO": repo, "URL": f"{git_base.rstrip('/')}/{repo}.git",
        "GIT_HOST": urllib.parse.urlsplit(git_base).hostname or "", "START": start, "BASE": base, "BRANCH": branch,
        "JOB": job, "PROMPT": PROMPT.format(repo=repo, start=start, branch=branch, job=job.strip()),
        "LIMIT": str(int(agent_timeout)), "API": api_base, "HELPER": CREDENTIAL_HELPER, "PR_PY": PR_PY,
        "RUNNER": AGENT_RUNNER_PATH, "TOOLS": AGENT_TOOLS, "LEFTOVER": LEFTOVER_SUBJECT, "EMPTY": EMPTY_SUBJECT,
        "PAUSE": str(int(pause)), "BACK_MAX": str(int(back_max)),
    }
    return PLACEHOLDER.sub(lambda m: shlex.quote(values[m.group(1)]), SCRIPT)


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
    head: str | None = None          # the branch's last commit on the box
    saved: Path | None = None        # where the work was saved here, when the push failed for good
    notes: list[str] = field(default_factory=list)
    secret_names: list[str] = field(default_factory=list)


def exit_code(r: JobResult) -> int:
    if not r.box.gone:
        return box.GONE_NOT_CONFIRMED
    if r.pr_url:
        return OK if r.finished else UNFINISHED
    return NO_PR


def read_markers(output: str) -> dict:
    """What the box's script said, from its `box-job:` lines. Everything the agent's side printed, and every line of
    its report, is indented on the box, so no such line starts with `box-job:`. Lines are split on newlines only (a
    carriage return inside a line cannot start a new one), and only lines after the last `agent stopped` count."""
    lines = [ln[:-1] if ln.endswith("\r") else ln for ln in output.split("\n")]
    stops = [i for i, ln in enumerate(lines) if ln == MARK + "agent stopped" or ln.startswith(MARK + "agent stopped (")]
    first = stops[-1] if stops else 0
    got: dict = {"started": bool(stops), "notes": [], "bundle": []}
    begin = None
    for i in range(first, len(lines)):
        ln = lines[i]
        if not ln.startswith(MARK):
            continue
        rest = ln[len(MARK):]
        if begin is not None and rest != "report ends":
            continue
        if rest.startswith("finished "):
            parts = rest.split(" ", 2)
            got["finished"], got["why"] = parts[1] == "yes", (parts[2] if len(parts) > 2 else "")
        elif rest.startswith("pr "):
            got["pr"] = rest[3:].strip() or None
        elif rest.startswith("head "):
            got["head"] = rest[5:].strip() or None
        elif rest.startswith("failed: "):
            got["failed"] = rest[len("failed: "):]
        elif rest.startswith("note: "):
            got["notes"].append(rest[len("note: "):])
        elif rest.startswith("bundle-data "):
            got["bundle"].append(rest[len("bundle-data "):].strip())
        elif rest == "report begins":
            begin = i
        elif rest == "report ends" and begin is not None:
            got["report"] = "\n".join(ln[len(INDENT):] if ln.startswith(INDENT) else ln
                                      for ln in lines[begin + 1:i]).strip()
            begin = None
    return got


class _HideBundle:
    """Passes the box's output to `out`, but not the base64 lines of a bundle coming back: they go to a file."""

    def __init__(self, out):
        self.out = out

    def write(self, text: str):
        if not text.startswith(MARK + "bundle-data "):
            self.out.write(text)

    def flush(self):
        self.out.flush()


def new_branch(now: datetime | None = None) -> str:
    stamp = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).strftime(box.STAMP)
    return f"box/job-{stamp}-{_random.token_hex(3)}"


def save_bundle(chunks: list[str], branch: str, save_dir: Path) -> Path | None:
    try:
        data = base64.b64decode("".join(chunks), validate=True)
    except (binascii.Error, ValueError):
        return None
    if not data.startswith(b"# v2 git bundle") and not data.startswith(b"# v3 git bundle"):
        return None
    path = Path(save_dir) / (branch.replace("/", "-") + ".bundle")
    path.write_bytes(data)
    return path


def run_job(repo: str, commit: str, text: str, *, github: GitHub, secrets: dict[str, str], base: str | None = None,
            branch: str | None = None, agent_timeout: float = 3600, setup_timeout: float = 1500, git_base: str = GIT,
            api_base: str = API, retry_pause: float = RETRY_PAUSE, save_dir: Path | None = None,
            box_opts: dict | None = None, out=None, err=None, now: datetime | None = None) -> JobResult:
    """Check with GitHub, then rent a box that does the job and opens the pull request, then delete the box.
    Raises JobRefused before anything is rented; after that it never raises for a failed step."""
    out = out or sys.stdout
    check_names(repo, commit, base)
    missing = [n for n in SECRETS if not secrets.get(n)]
    if missing:
        raise JobRefused(f"not set: {', '.join(missing)}")
    check_job(text)
    branch = branch or new_branch(now)
    # The size, before GitHub is asked: the script's size does not depend on the answers but for the sha's length.
    probe = job_command(repo=repo, start="0" * 40, base=base or "main", branch=branch, job=text,
                        agent_timeout=agent_timeout, git_base=git_base, api_base=api_base, pause=retry_pause)
    if len(probe.encode("utf-8")) > SCRIPT_MAX_BYTES:
        raise JobRefused(f"the box's script would be {len(probe.encode('utf-8'))} bytes, over the {SCRIPT_MAX_BYTES} "
                         "it may be. Shorten the job")
    sha, base = github.check(repo, commit, base)
    command = job_command(repo=repo, start=sha, base=base, branch=branch, job=text, agent_timeout=agent_timeout,
                          git_base=git_base, api_base=api_base, pause=retry_pause)
    sent = {n: secrets[n] for n in SECRETS}  # the only GitHub credential that goes to the box is GITHUB_TOKEN_BOX
    opts = dict(box_opts or {})
    opts.update(secrets=sent, cmd_timeout=agent_timeout + setup_timeout, out=_HideBundle(out),
                agent_runner=AGENT_RUNNER)
    if err is not None:
        opts["err"] = err
    res = box.run_box(command, **opts)

    got = read_markers(res.output)
    jr = JobResult(box=res, branch=branch, pr_url=got.get("pr"), finished=bool(got.get("finished")),
                   report=got.get("report", ""), head=got.get("head"), notes=got["notes"], secret_names=sorted(sent))
    jr.why = got.get("why") or ""
    if not jr.pr_url:
        failed = got.get("failed") or res.error or f"the box's script ended with code {res.code} before it said why"
        jr.finished = False
        jr.why = f"{jr.why}; {failed}" if jr.why else failed
    if got["bundle"]:
        try:
            jr.saved = save_bundle(got["bundle"], branch, save_dir or Path.cwd())
        except OSError as e:
            jr.notes.append(f"the work came back but could not be saved here ({e})")
        if jr.saved is None and not any("could not be saved here" in n for n in jr.notes):
            jr.notes.append("the work came back damaged, so it was not saved")
    jr.code = exit_code(jr)
    summary(jr, out, repo)
    return jr


def summary(jr: JobResult, out, repo: str = "") -> None:
    lines = [f"job: finished: {'yes' if jr.finished else 'no'} ({jr.why})"]
    if jr.pr_url:
        lines.append(f"job: pull request: {jr.pr_url}")
    else:
        lines.append("job: no pull request came back")
    lines.append(f"job: branch: {jr.branch}")
    if jr.head:
        lines.append(f"job: commit: {jr.head}")
    if jr.saved:
        lines.append(f"job: the work is saved here: {jr.saved}. In a clone of {repo or 'the repo'}, get it with: "
                     f"git fetch {shlex.quote(str(jr.saved))} {jr.branch}:{jr.branch}")
    lines += [f"job: note: {n}" for n in jr.notes]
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
