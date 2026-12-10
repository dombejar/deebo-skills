#!/usr/bin/env python3
"""A job on a box (HQ #215): an agent on a rented box does a job on a GitHub repo, and the result comes back as a
pull request before the box is deleted.

    python job.py --repo OWNER/NAME --commit SHA_OR_REF --job "what to do" [--base BRANCH] [--timeout 3600]
                  [--region lax] [--plan vc2-2c-4gb] [--os 2284] [--up-timeout 900]
                  [--package NAME ...] [--packages-file FILE]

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

System packages (--package, --packages-file, HQ #222) are installed as root at the box's first boot, before the script
starts, as box.py does them: a bad name is refused before anything is rented or GitHub is asked, and one that does not
install ends the job with no pull request and a line that names it.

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
import inspect
import io
import json
import os
import re
import secrets as _random
import shlex
import sys
import tarfile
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
# Agent: helpers and the Claude stand-in reviews run on the box, so its window stays small (HQ #225; a box run on
# 2026-12-09 showed a haiku helper ran and its answer came back).
AGENT_TOOLS = "Bash,Read,Edit,Write,Glob,Grep,Agent"
AGENT_RUNNER_PATH = box.AGENT_RUNNER

# Sizes, checked before anything is rented. The box's script reaches bash as one command-line string, which Linux
# caps at 128 KiB, and holds the job twice (as itself and in the prompt). GitHub caps a pull request's body at 65536
# characters; the body holds the job, and the report is cut to fit.
JOB_MAX_BYTES = 20_000
SCRIPT_MAX_BYTES = 100_000
BUNDLE_BACK_MAX = 50_000_000  # the most a failed push's work may be, to come back over ssh's output
RETRY_PAUSE = 10  # seconds before the 2nd try of a push or pull request; 2x that before the 3rd
# The agent writes its work into files the box made. Each bundle it writes there is at most OUT_MAX_BYTES (more, and
# the work does not come back). Before the box reads them back it needs FREE_MIN_BYTES free, plus twice their size;
# short of that, it first deletes every file of the agent's (its home and its files in the shared temp folders).
OUT_MAX_BYTES = 1_000_000_000
FREE_MIN_BYTES = 1_000_000_000
JOIN_SUBJECT = "The agent left its work on more than one branch: this joins them (box job)"
# The shared folder (HQ #216): a folder here that reaches the box at SHARE_PATH before the agent starts. The agent
# reads it and adds files to it; the files it added come back here after it stops. Sizes: what goes, packed, and what
# may come back, each file and in all.
SHARE_PATH = "/tmp/box-share"
SHARE_MAX_BYTES = 2_000_000
SHARE_FILE_MAX = 1_000_000
SHARE_BACK_MAX = 5_000_000
SHARE_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]{0,99}(/[A-Za-z0-9_][A-Za-z0-9._-]{0,99}){0,9}")
# Names Windows takes for a device, whatever follows the first dot (NUL.txt is NUL), in any case
WINDOWS_DEVICES = {"CON", "PRN", "AUX", "NUL"} | {f"{d}{n}" for d in ("COM", "LPT") for n in range(10)}
PICK_NAME = box.PICK_NAME  # a model or an effort, as claude takes it


@dataclass(frozen=True)
class Limits:
    """Seconds each bounded step on the box may take. Every step that waits on the network or on the agent has one,
    so the box's whole script ends inside the agent's time plus budget()."""
    clone: int = 300      # git clone of the repo from GitHub
    fetch: int = 120      # git fetch of the starting commit by its sha, when no branch or tag holds it
    setup: int = 600      # box-agent setup: clone the starting bundle, install Claude Code
    run_extra: int = 60   # the run step's limit past the agent's own
    save: int = 300       # box-agent save: bundle the work
    clear: int = 60       # box-agent clear, only when the box is short of space
    push: int = 120       # each of the three push tries
    pr: int = 300         # opening the pull request, all three tries
    grace: int = 30       # after any of these limits, the time a step gets to stop before it is killed
    back: int = 270       # bringing the work back over ssh when the push fails, and the box's own short steps

    def tail(self) -> int:
        """Seconds kept after the last push try: the pull request, or bringing the work back."""
        return self.pr + self.grace + self.back

    def budget(self, pause: float = RETRY_PAUSE) -> int:
        """The most the box's script takes past the agent's own time: every limit, a grace after each of the ten
        bounded steps (four on agent's side, six on the network), the two pauses between push tries, and the tail."""
        steps = self.clone + self.fetch + self.setup + self.run_extra + self.save + self.clear + 3 * self.push
        return int(steps + 9 * self.grace + 3 * pause) + self.tail()


LIMITS = Limits()
SETUP_TIMEOUT = LIMITS.budget()  # 2700 s: the box's time past the agent's own (SKILL.md says this number)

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

def _tls_context():
    """The TLS check for GitHub on the starting machine. Python's own check reads only the roots saved on disk,
    and on Windows a newer root (for example Sectigo's E46, 2026-12-08) may not be saved yet, though Windows trusts it.
    truststore, when installed, asks the operating system to check instead, as a browser does. Without it, certifi's
    roots are used when installed, and else Python's default."""
    import ssl
    try:
        import truststore  # type: ignore[import-not-found]
        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except ImportError:
        pass
    try:
        import certifi  # type: ignore[import-not-found]
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def _urlopen(method: str, url: str, headers: dict, body: bytes | None) -> tuple[int, bytes]:
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30, context=_tls_context()) as r:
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
commit early. You have {time_left} from when you start. Then you are stopped with no warning, so leave time to \
commit and to write your report. Never print or write any token or key.

When you stop, write a short report to the file $HOME/job-report.md (outside the repo). Its first line is exactly \
`Finished: yes` if the whole job is done, or `Finished: no` if it is not. Then say what you did, what you checked, \
and anything left to do.
"""


def time_words(secs: float) -> str:
    """The agent's own time limit, as its prompt says it: whole seconds under two minutes, else whole minutes, rounded
    down so the agent never thinks it has more time than it does (HQ #235)."""
    secs = int(secs)
    return f"{secs} seconds" if secs < 120 else f"about {secs // 60} minutes"


# The one program the user `box` may run as the user `agent` (box.py's cloud-init puts it at AGENT_RUNNER_PATH, owned
# by root, with a sudoers rule that allows only it). Everything the agent's side does is in here.
AGENT_RUNNER = r'''#!/bin/bash
# box-agent (HQ #215). The user `box` may run this one program as the user `agent`, and nothing else (sudoers). It
# runs Claude Code for a box job in agent's own home. agent holds no GitHub credential, and as another user it cannot
# read the processes or the home of `box`, which hold GITHUB_TOKEN_BOX.
#   box-agent setup BUNDLE BRANCH       clone the starting commit from BUNDLE; install Claude Code if it is missing
#   box-agent run LIMIT TOOLS PROMPT [MODEL [EFFORT]]
#                                       run Claude Code for up to LIMIT s; its token is the first line of input
#   box-agent save REPORT OUT OUT2 START SUBJECT JOIN MAX
#                                       copy the report into REPORT. Write the agent's commits as a git bundle into
#                                       OUT first; then, if it left work uncommitted, the commits and that work (one
#                                       more commit named SUBJECT) into OUT2. Each bundle is at most MAX bytes.
#   box-agent clear                     delete every file of agent's: its home, and its files in the temp folders
#   box-agent stop                      kill every process of agent's
set -u
umask 022
export PATH="$HOME/.local/bin:$PATH" GIT_TERMINAL_PROMPT=0
cd "$HOME" || exit 1
repo="$HOME/repo"
say() { printf 'box-agent: %s\n' "$*"; }
g() { git -c core.hooksPath=/dev/null -c core.fsmonitor=false -c commit.gpgSign=false \
  -c user.name="Box agent" -c user.email=box-agent@users.noreply.github.com "$@"; }
# pick HEAD: set tip to the one commit that holds all the agent's committed work: HEAD (a commit, or empty when the
# repo has none checked out) and the tip of each branch. A tip that another holds drops out, and so does one the
# starting commit holds. If more than one is left, a commit joins them, so every commit is in its history; its files
# are the first one's (HEAD's when HEAD is left). If the starting commit is in none of them, it is joined in too, so
# the pull request has a common base with the repo.
pick() {
  local c o i j held
  local cands=() keep=() parents=()
  [ -n "$1" ] && cands+=("$1")
  while IFS= read -r c; do
    c=$(g rev-parse -q --verify "$c^{commit}") && cands+=("$c")
  done < <(g for-each-ref --count=50 --sort=-committerdate --format='%(objectname)' refs/heads/)
  for i in "${!cands[@]}"; do
    c=${cands[$i]} held=no
    if [ "$c" = "$start" ] || { [ "$start_ok" = yes ] && g merge-base --is-ancestor "$c" "$start" 2>/dev/null; }; then continue; fi
    for j in "${!cands[@]}"; do
      [ "$i" = "$j" ] && continue
      o=${cands[$j]}
      if [ "$c" = "$o" ]; then [ "$j" -lt "$i" ] && { held=yes; break; }; continue; fi
      g merge-base --is-ancestor "$c" "$o" 2>/dev/null && { held=yes; break; }
    done
    [ "$held" = no ] && keep+=("$c")
  done
  if [ ${#keep[@]} = 0 ]; then tip=$start; return 0; fi
  local based=no
  if [ "$start_ok" = yes ]; then
    for c in "${keep[@]}"; do g merge-base --is-ancestor "$start" "$c" 2>/dev/null && { based=yes; break; }; done
  else
    based=yes
  fi
  if [ ${#keep[@]} = 1 ] && [ "$based" = yes ]; then tip=${keep[0]}; return 0; fi
  for c in "${keep[@]}"; do parents+=(-p "$c"); done
  [ "$based" = yes ] || parents+=(-p "$start")
  tip=$(g commit-tree "${keep[0]}^{tree}" "${parents[@]}" -m "$join") || { say "could not join the agent's branches"; return 1; }
}
# bundle FILE: write the commits from the start to tip into FILE, at most max bytes. Nothing new: FILE stays empty.
bundle() {
  local f=$1 size st
  : > "$f"
  [ "$tip" = "$start" ] && return 0
  if [ "$start_ok" = yes ] && g merge-base --is-ancestor "$tip" "$start" 2>/dev/null; then return 0; fi
  g update-ref refs/box/out "$tip" || { say "could not mark the work"; return 1; }
  if [ "$start_ok" = yes ]; then
    g bundle create -q - refs/box/out "^$start" | head -c "$((max + 1))" > "$f"; st=${PIPESTATUS[0]}
  else
    g bundle create -q - refs/box/out | head -c "$((max + 1))" > "$f"; st=${PIPESTATUS[0]}
  fi
  size=$(wc -c < "$f")
  if [ "$size" -gt "$max" ]; then : > "$f"; say "the work is over $max bytes, the most that may come back"; return 4; fi
  [ "$st" = 0 ] || { : > "$f"; say "could not bundle the work"; return 1; }
}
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
  [ $# = 5 ] && [ -n "$4" ] && [ -n "$5" ] || { say "run takes LIMIT TOOLS PROMPT MODEL EFFORT"; exit 2; }
  IFS= read -r CLAUDE_CODE_OAUTH_TOKEN || true
  export CLAUDE_CODE_OAUTH_TOKEN
  export PYTHONDONTWRITEBYTECODE=1  # no __pycache__ in the repo or the shared folder (HQ #225)
  cd "$repo" || { say "the repo folder is gone"; exit 1; }
  exec timeout -k 30 "$1" claude -p "$3" --allowedTools "$2" --disallowedTools AskUserQuestion --model "$4" --effort "$5" </dev/null ;;
save)
  [ $# = 7 ] || { say "save takes REPORT OUT OUT2 START SUBJECT JOIN MAX"; exit 2; }
  report=$1 out=$2 out2=$3 start=$4 subject=$5 join=$6 max=$7 code=0 tip=
  : > "$report"; : > "$out"; : > "$out2"
  if [ -f "$HOME/job-report.md" ]; then head -c 200000 "$HOME/job-report.md" > "$report"; fi
  cd "$repo" || { say "the repo folder is gone"; exit 1; }
  start_ok=no
  g cat-file -e "$start^{commit}" 2>/dev/null && start_ok=yes
  head=$(g rev-parse -q --verify 'HEAD^{commit}') || { head=; say "the repo has no commit checked out; its branches are saved"; }
  # First the commits, which are quick to save: if the slow look for uncommitted work below runs out of time, they
  # are already in OUT.
  pick "$head" || exit 1
  bundle "$out" || exit $?
  first=$tip
  # Then any work left uncommitted, as one more commit on HEAD (on the commits above when nothing is checked out).
  idx="$HOME/.box-save-index"
  rm -f "$idx"
  if [ -n "$head" ]; then GIT_INDEX_FILE=$idx g read-tree "$head"; else GIT_INDEX_FILE=$idx g read-tree --empty; fi \
    && GIT_INDEX_FILE=$idx g add -A . && tree=$(GIT_INDEX_FILE=$idx g write-tree); ok=$?
  rm -f "$idx"
  if [ "$ok" != 0 ]; then say "could not gather the work the agent left uncommitted"; exit 3; fi
  parent=${head:-$first}
  [ "$tree" = "$(g rev-parse "$parent^{tree}")" ] && exit 0
  left=$(g commit-tree "$tree" -p "$parent" -m "$subject") || { say "could not commit the work the agent left uncommitted"; exit 3; }
  pick "$left" || exit 3
  bundle "$out2" || exit $?
  exit 0 ;;
clear)
  cd / || exit 1
  find "$HOME" -mindepth 1 -delete 2>/dev/null
  # In the shared temp folders, only the files of the user named agent: never anyone else's.
  if [ "$(id -un 2>/dev/null)" = agent ]; then
    find /tmp /var/tmp /dev/shm -xdev -mindepth 1 -user agent -delete 2>/dev/null
  fi
  exit 0 ;;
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
        report = f.read(200000).strip()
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

# The shared folder on the box (HQ #216), run by box.
#   open SHARE TAR LIST   make SHARE (it must not exist yet), unpack TAR into it, open every folder in it to the agent
#                         (1777: the agent may add files, and may not move or change box's) and make every file sent
#                         read-only (644); write the names sent into LIST, in box's home.
#   back SHARE LIST FILE_MAX ALL_MAX
#                         print each file the agent added, as a box-job: share-file line, base64. Only plain files with
#                         plain names: no folder or file is followed through a link (fwalk, O_NOFOLLOW), a pipe is never
#                         waited on (O_NONBLOCK), and nothing sent comes back. Run only once every process of agent's
#                         is gone, so nothing changes under it.
SHARE_PY = r'''
import base64, os, re, stat, sys, tarfile
mode, root = sys.argv[1], sys.argv[2]
NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9._-]{0,99}")
if mode == "open":
    os.makedirs(os.path.dirname(root.rstrip("/")) or "/", exist_ok=True)
    os.mkdir(root, 0o700)
    with tarfile.open(sys.argv[3], "r:gz") as t:
        members = [m for m in t.getmembers() if m.isfile() or m.isdir()]
        kw = {"filter": "data"} if hasattr(tarfile, "data_filter") else {}
        t.extractall(root, members=members, **kw)
    sent = []
    for d, dirs, files in os.walk(root):
        os.chmod(d, 0o1777)
        for f in files:
            os.chmod(os.path.join(d, f), 0o644)
            sent.append(os.path.relpath(os.path.join(d, f), root).replace(os.sep, "/"))
    with open(sys.argv[4], "w", encoding="utf-8") as f:
        f.write("\n".join(sent) + "\n")
elif mode == "back":
    with open(sys.argv[3], encoding="utf-8") as f:
        sent = set(f.read().split("\n"))
    file_max, all_max = int(sys.argv[4]), int(sys.argv[5])
    total, odd, big = 0, 0, []
    for d, dirs, files, dfd in os.fwalk(root, follow_symlinks=False):
        rel_d = os.path.relpath(d, root).replace(os.sep, "/")
        keep = sorted(x for x in dirs if NAME.fullmatch(x))
        odd += len(dirs) - len(keep)
        dirs[:] = keep
        for name in sorted(files):
            rel = name if rel_d == "." else rel_d + "/" + name
            if rel in sent:
                continue
            if not NAME.fullmatch(name):
                odd += 1
                continue
            try:
                fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=dfd)
            except OSError:
                odd += 1
                continue
            try:
                if not stat.S_ISREG(os.fstat(fd).st_mode):
                    odd += 1
                    continue
                data, chunk = b"", b"x"
                while chunk and len(data) <= file_max:
                    chunk = os.read(fd, 65536)
                    data += chunk
            finally:
                os.close(fd)
            if len(data) > file_max or total + len(data) > all_max:
                big.append(rel)
                continue
            total += len(data)
            print("box-job: share-file %s %s" % (rel, base64.b64encode(data).decode("ascii")), flush=True)
    if odd:
        print("box-job: note: %d thing(s) the agent left in the shared folder are not plain files with plain names, "
              "so they did not come back" % odd)
    for rel in big:
        print("box-job: note: %s in the shared folder is over the size that may come back" % rel)
'''

# The ticket on the box (HQ #225): box reads the GitHub issue and its comments with its own token, and writes them to
# ISSUE_PATH, which the agent may read and not write, again every ISSUE_EVERY seconds while the agent works. So the
# builder reads later comments itself, and never gets a token.
ISSUE_DIR = "/tmp/box-issue"
ISSUE_PATH = ISSUE_DIR + "/issue.md"
ISSUE_EVERY = 300
ISSUE_NOTE = ("\n\nThe ticket, GitHub issue #{issue} in {repo}, with every comment, is in the file {path}. The box "
              "writes it again every {every} seconds while you work: read it before you start, and again before you "
              "report, for later comments.")
ISSUE_PY = r"""
import json, os, sys, urllib.error, urllib.request
e = os.environ
api, repo, num, out = sys.argv[1].rstrip("/"), sys.argv[2], sys.argv[3], sys.argv[4]
hdrs = {"Authorization": "Bearer " + e["GITHUB_TOKEN_BOX"], "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "box-job"}
def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=hdrs), timeout=30) as r:
        return json.loads(r.read(5_000_000).decode("utf-8", "replace"))
try:
    issue = get("%s/repos/%s/issues/%s" % (api, repo, num))
    notes, page = [], 1
    while page <= 10:
        got = get("%s/repos/%s/issues/%s/comments?per_page=100&page=%d" % (api, repo, num, page))
        notes += got
        if len(got) < 100:
            break
        page += 1
except (urllib.error.URLError, OSError, ValueError) as x:
    print("box-job: note: could not read issue #%s: %s" % (num, str(x)[:200]), flush=True)
    sys.exit(1)
def who(d):
    return (d.get("user") or {}).get("login") or "?"
parts = ["# #%s %s" % (num, issue.get("title") or ""), "",
         "State: %s. Opened by %s at %s." % (issue.get("state"), who(issue), issue.get("created_at")), "",
         issue.get("body") or "(no body)"]
for c in notes:
    parts += ["", "---", "", "## Comment by %s at %s" % (who(c), c.get("created_at")), "", c.get("body") or ""]
text = "\n".join(parts) + "\n"
with open(out, "w", encoding="utf-8") as f:
    f.write(text[:2_000_000])
os.chmod(out, 0o644)
"""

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
job_join=@@JOIN@@
job_out_max=@@OUT_MAX@@
job_free_min=@@FREE_MIN@@
job_grace=@@GRACE@@
job_share=@@SHARE@@
job_share_py=@@SHARE_PY@@
job_model=@@MODEL@@
job_effort=@@EFFORT@@
job_issue=@@ISSUE@@
job_issue_py=@@ISSUE_PY@@
job_issue_dir=@@ISSUE_DIR@@
job_issue_every=@@ISSUE_EVERY@@
# By job_end (seconds from this script's start) the last push try is over, leaving the time to open the pull request
# or bring the work back before the box is deleted.
job_end=@@END@@
job_git="$HOME/job-repo.git"
say() { printf 'box-job: %s\n' "$*"; }
fail() { say "failed: $*"; exit 1; }
indent() { while IFS= read -r job_l || [ -n "$job_l" ]; do printf '    %s\n' "$job_l"; done; }
# Every git command here runs in box's own repo, which agent cannot write; still, none runs a hook, an fsmonitor, an
# ssh or askpass program, a signing program or the ext transport, and only this job's credential helper is asked.
job_sg=(git -c core.hooksPath=/dev/null -c core.fsmonitor=false -c core.sshCommand=false
  -c core.askPass=/bin/false -c protocol.ext.allow=never -c commit.gpgSign=false -c tag.gpgSign=false
  -c credential.helper=)
sg() { "${job_sg[@]}" "$@"; }
safe_git() { sg -C "$job_git" "$@"; }
# net SECS ARGS...: a git command that talks to GitHub, with this job's credential helper, under a time limit of SECS,
# cut to the time left before job_end. Exit 124 when it ran out of time, or when no time was left to start it.
net() {
  local job_t=$1 job_left=$((job_end - SECONDS)); shift
  [ "$job_left" -lt "$job_t" ] && job_t=$job_left
  if [ "$job_t" -lt 5 ]; then say "note: no time was left for git $(net_verb "$@")"; return 124; fi
  timeout -k "$job_grace" "$job_t" "${job_sg[@]}" -c "credential.helper=$job_helper" "$@"
}
net_verb() { while [ $# -gt 0 ]; do case "$1" in -c|-C) shift 2 ;; *) echo "$1"; return ;; esac; done; }
# One step on agent's side, under a time limit. Its lines are printed indented, so none can pass for a box-job: line.
# Afterwards every process of agent's is killed, so nothing it left running can print or write later.
agent_step() {
  local job_secs=$1; shift
  { timeout -k "$job_grace" "$job_secs" sudo -n -H -u agent -- "$job_runner" "$@" 2>&1; echo "$?" > "$HOME/job-step-exit"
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
net @@CLONE_SECS@@ clone -q --bare "$job_url" "$job_git"; job_rc=$?
[ "$job_rc" = 124 ] && fail "could not clone $job_repo (no end in @@CLONE_SECS@@ s)"
[ "$job_rc" = 0 ] || fail "could not clone $job_repo"
if ! safe_git cat-file -e "$job_start^{commit}" 2>/dev/null; then
  net @@FETCH_SECS@@ -C "$job_git" fetch -q "$job_url" "$job_start"; job_rc=$?
  [ "$job_rc" = 124 ] && fail "could not fetch $job_start from $job_repo (no end in @@FETCH_SECS@@ s)"
  [ "$job_rc" = 0 ] || fail "could not fetch $job_start from $job_repo"
fi
safe_git update-ref "refs/heads/$job_branch" "$job_start" || fail "could not make the branch $job_branch"
# The hand-off folder is box's. agent may read the starting bundle; it gets three empty files to write only after
# its run, when every process of its own is gone, so only box-agent's save step writes them, each to a size limit.
safe_git bundle create -q "$job_hand/start.bundle" "refs/heads/$job_branch" || fail "could not hand the repo to the agent"
chmod 755 "$job_hand" && chmod 644 "$job_hand/start.bundle" || fail "could not open the hand-off folder to the agent"

if [ -n "$job_share" ]; then
  { [ -n "${BOX_FILES:-}" ] && [ -s "$BOX_FILES" ]; } || fail "the shared folder did not reach the box"
  timeout -k "$job_grace" 60 python3 -c "$job_share_py" open "$job_share" "$BOX_FILES" "$HOME/job-share-list" \
    || fail "could not make the shared folder $job_share on the box"
  say "the shared folder is at $job_share"
fi

say "setting up the agent"
agent_step @@SETUP_SECS@@ setup "$job_hand/start.bundle" "$job_branch" </dev/null || fail "could not set up the agent (the box-agent lines above say why)"

job_feed=
if [ -n "$job_issue" ]; then
  rm -rf "$job_issue_dir" && mkdir -m 755 "$job_issue_dir" || fail "could not make $job_issue_dir for the ticket"
  issue_once() {
    timeout -k "$job_grace" 60 python3 -c "$job_issue_py" "$job_api" "$job_repo" "$job_issue" "$job_issue_dir/next.md" \
      && mv -f "$job_issue_dir/next.md" "$job_issue_dir/issue.md"
  }
  issue_once || fail "could not read issue #$job_issue from $job_repo"
  say "issue #$job_issue is at $job_issue_dir/issue.md, written again every $job_issue_every s"
  ( while sleep "$job_issue_every"; do issue_once; done ) &
  job_feed=$!
fi

say "agent starting as the user agent, for up to $job_limit s, model $job_model, effort $job_effort"
printf '%s\n' "$CLAUDE_CODE_OAUTH_TOKEN" | agent_step "$((job_limit + @@RUN_EXTRA@@))" run "$job_limit" "$job_tools" "$job_prompt" "$job_model" "$job_effort"
job_exit=$?
say "agent stopped (exit $job_exit)"
if [ -n "$job_feed" ]; then kill "$job_feed" 2>/dev/null; wait "$job_feed" 2>/dev/null; fi
if [ -n "$job_share" ]; then
  timeout -k "$job_grace" 60 python3 -c "$job_share_py" back "$job_share" "$HOME/job-share-list" @@SHARE_FILE_MAX@@ @@SHARE_BACK_MAX@@ \
    || say "note: the files the agent left in the shared folder could not all come back"
fi

for job_f in report.md out.bundle out-2.bundle; do : > "$job_hand/$job_f" || fail "could not make the hand-off files"; done
chmod 666 "$job_hand/report.md" "$job_hand/out.bundle" "$job_hand/out-2.bundle" || fail "could not open the hand-off files to the agent"
agent_step @@SAVE_SECS@@ save "$job_hand/report.md" "$job_hand/out.bundle" "$job_hand/out-2.bundle" "$job_start" \
  "$job_leftover" "$job_join" "$job_out_max" </dev/null
job_save=$?
[ "$job_save" = 4 ] && say "note: the agent's work is over $job_out_max bytes, the most that may come back from it"
job_size=0
for job_f in out.bundle out-2.bundle; do
  job_n=$(wc -c < "$job_hand/$job_f" 2>/dev/null || echo 0)
  if [ "$job_n" -gt "$job_out_max" ]; then : > "$job_hand/$job_f"; job_n=0; fi
  job_size=$((job_size + job_n))
done
free_bytes() { df --output=avail -B1 "$HOME" 2>/dev/null | tail -n 1 | tr -dc 0-9; }
job_free=$(free_bytes)
if [ "$job_size" -gt 0 ] && [ -n "$job_free" ] && [ "$job_free" -lt "$((job_free_min + 2 * job_size))" ]; then
  say "note: the box had $job_free bytes free, too few to read back the agent's work; every file of the agent's was deleted to make room"
  agent_step @@CLEAR_SECS@@ clear </dev/null
  job_free=$(free_bytes)
  if [ -n "$job_free" ] && [ "$job_free" -lt "$((job_free_min + 2 * job_size))" ]; then
    say "note: the box still has only $job_free bytes free; reading back the agent's work may fail"
  fi
fi
# The last bundle the save step wrote holds the most: try it first.
job_got=
for job_f in out-2.bundle out.bundle; do
  if [ -s "$job_hand/$job_f" ] && safe_git fetch -q "$job_hand/$job_f" "+refs/box/out:refs/heads/$job_branch"; then
    job_got=$job_f; break
  fi
done
if [ "$job_got" = out.bundle ] && [ -s "$job_hand/out-2.bundle" ]; then
  say "note: the agent's commits came back, but the work it left uncommitted could not be read back"
elif [ "$job_got" = out.bundle ] && [ "$job_save" != 0 ]; then
  say "note: the agent's commits came back, but the work it left uncommitted could not be saved (the save step exited $job_save)"
elif [ -z "$job_got" ] && [ "$job_save" != 0 ]; then
  say "note: the agent's work could not be saved (the save step exited $job_save; the box-agent lines above say why)"
elif [ -z "$job_got" ] && [ "$job_size" -gt 0 ]; then
  say "note: the agent's work could not be read back; the branch holds only the starting commit"
fi
[ -n "$job_got" ] && safe_git log --format=%s "$job_start..refs/heads/$job_branch" 2>/dev/null | grep -qxF "$job_leftover" \
  && say "committed the work the agent left uncommitted"
if [ -n "$job_got" ] && [ "$(safe_git log -1 --format=%s "refs/heads/$job_branch")" = "$job_join" ]; then
  say "note: the agent left its commits on more than one branch; the pull request holds them all, with the files of one (the checked-out one when it could)"
fi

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
if [ -s "$job_hand/report.md" ]; then head -c 200000 "$job_hand/report.md" | indent; else echo "    (The agent wrote no report.)"; fi
say "report ends"

say "pushing $job_branch ($job_commits commits)"
job_pushed=no
for job_try in 1 2 3; do
  net @@PUSH_SECS@@ -C "$job_git" push -q "$job_url" "refs/heads/$job_branch:refs/heads/$job_branch"; job_rc=$?
  if [ "$job_rc" = 0 ]; then job_pushed=yes; break; fi
  [ "$job_rc" = 124 ] && job_how="had no end in time" || job_how=failed
  if [ "$job_try" != 3 ]; then say "note: push try $job_try of 3 $job_how; trying again"; sleep "$((job_pause * job_try))"; fi
done
if [ "$job_pushed" != yes ]; then
  bring_back
  fail "could not push $job_branch to $job_repo"
fi
job_pr=$(BOX_API="$job_api" BOX_REPO="$job_repo" BOX_HEAD="$job_branch" BOX_BASE="$job_base" BOX_JOB="$job_text" \
  BOX_START="$job_start" BOX_DONE="$job_done" BOX_WHY="$job_why" BOX_REPORT="$job_hand/report.md" \
  BOX_COMMITS="$job_commits" BOX_PAUSE="$job_pause" timeout -k "$job_grace" @@PR_SECS@@ python3 -c "$job_pr_py") \
  || fail "could not open the pull request (the branch $job_branch is pushed)"
say "pr $job_pr"
'''


def job_command(*, repo: str, start: str, base: str, branch: str, job: str, agent_timeout: float,
                setup_timeout: float | None = None, git_base: str = GIT, api_base: str = API,
                pause: float = RETRY_PAUSE, back_max: int = BUNDLE_BACK_MAX, limits: Limits = LIMITS,
                out_max: int = OUT_MAX_BYTES, free_min: int = FREE_MIN_BYTES, share_path: str = "",
                model: str = box.MODEL, effort: str = box.EFFORT, issue: str = "") -> str:
    """The script the box runs. It holds no secret. Every @@NAME@@ in SCRIPT is replaced in one pass, so a marker
    inside a value (the job may quote one) is left as it is. setup_timeout is the box's time past the agent's own
    (default: limits.budget()); the last push try ends limits.tail() before that runs out. share_path: where the
    shared folder goes on the box, or "" for none (HQ #216). model, effort: claude's, always named (HQ #238). issue: the
    ticket's issue number in the repo, which the box reads and keeps fresh for the agent (HQ #225), or "" for none."""
    if issue and not re.fullmatch(r"[1-9][0-9]{0,8}", issue):
        raise ValueError("--issue %r is not an issue number" % issue)
    for what, value in (("model", model), ("effort", effort)):
        if not PICK_NAME.fullmatch(value or ""):
            raise ValueError("%r is not a %s name" % (value, what))
    if setup_timeout is None:
        setup_timeout = limits.budget(pause)
    values = {
        "REPO": repo, "URL": f"{git_base.rstrip('/')}/{repo}.git",
        "GIT_HOST": urllib.parse.urlsplit(git_base).hostname or "", "START": start, "BASE": base, "BRANCH": branch,
        "JOB": job, "PROMPT": PROMPT.format(repo=repo, start=start, branch=branch, job=job.strip(),
                                            time_left=time_words(agent_timeout))
        + (ISSUE_NOTE.format(issue=issue, repo=repo, path=ISSUE_PATH, every=ISSUE_EVERY) if issue else ""),
        "LIMIT": str(int(agent_timeout)), "API": api_base, "HELPER": CREDENTIAL_HELPER, "PR_PY": PR_PY,
        "RUNNER": AGENT_RUNNER_PATH, "TOOLS": AGENT_TOOLS, "LEFTOVER": LEFTOVER_SUBJECT, "EMPTY": EMPTY_SUBJECT,
        "PAUSE": str(int(pause)), "BACK_MAX": str(int(back_max)), "JOIN": JOIN_SUBJECT,
        "OUT_MAX": str(int(out_max)), "FREE_MIN": str(int(free_min)), "GRACE": str(limits.grace),
        "END": str(int(agent_timeout + setup_timeout) - limits.tail()),
        "CLONE_SECS": str(limits.clone), "FETCH_SECS": str(limits.fetch), "SETUP_SECS": str(limits.setup),
        "RUN_EXTRA": str(limits.run_extra), "SAVE_SECS": str(limits.save), "CLEAR_SECS": str(limits.clear),
        "PUSH_SECS": str(limits.push), "PR_SECS": str(limits.pr),
        "SHARE": share_path, "SHARE_PY": SHARE_PY, "MODEL": model, "EFFORT": effort,
        "SHARE_FILE_MAX": str(SHARE_FILE_MAX), "SHARE_BACK_MAX": str(SHARE_BACK_MAX),
        "ISSUE": issue, "ISSUE_PY": ISSUE_PY, "ISSUE_DIR": ISSUE_DIR, "ISSUE_EVERY": str(ISSUE_EVERY),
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
    shared: list[str] = field(default_factory=list)  # files the agent added to the shared folder, saved here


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
    got: dict = {"started": bool(stops), "notes": [], "bundle": [], "share": []}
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
        elif rest.startswith("share-file "):
            parts = rest.split(" ")
            if len(parts) == 3:
                got["share"].append((parts[1], parts[2]))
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
        if not text.startswith((MARK + "bundle-data ", MARK + "share-file ")):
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


def pack_share(folder: Path) -> bytes:
    """The shared folder as a gzip'd tar: its folders and plain files, never a link."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        for p in sorted(Path(folder).rglob("*")):
            if not p.is_symlink() and (p.is_dir() or p.is_file()):
                t.add(p, arcname=p.relative_to(folder).as_posix(), recursive=False)
    return buf.getvalue()


def share_name_ok(rel: str) -> bool:
    """A name a file from the shared folder may be saved under, on Linux, macOS and Windows alike: plain parts, none
    of them a Windows device name, and none ending in a dot (Windows drops it, so the file would land elsewhere)."""
    return bool(SHARE_NAME.fullmatch(rel)) and not any(
        part.endswith(".") or part.split(".")[0].upper() in WINDOWS_DEVICES for part in rel.split("/"))


def save_share(entries: list[tuple[str, str]], folder: Path) -> tuple[list[str], list[str]]:
    """Write the files that came back from the shared folder into folder. Returns (the names saved, notes). A name
    that is not plain, or that would land on anything but a plain file inside folder, is not written."""
    saved, notes = [], []
    root = Path(folder).resolve()
    for rel, data in entries:
        dest = root / rel
        if not share_name_ok(rel) or dest.resolve().parent != dest.parent.resolve() \
                or root not in dest.resolve().parents or dest.is_symlink() or (dest.exists() and not dest.is_file()):
            notes.append("a file from the shared folder had a name that cannot be saved here, so it was not")
            continue
        try:
            body = base64.b64decode(data, validate=True)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(body)
            saved.append(rel)
        except (binascii.Error, ValueError, OSError) as e:
            notes.append(f"{rel} came back from the shared folder but could not be saved here ({e})")
    return saved, notes


_BOX_DEFAULTS = {k: p.default for k, p in inspect.signature(box.run_box).parameters.items()}


def box_limit(agent_timeout: float, setup_timeout: float, opts: dict) -> int | None:
    """The minutes the sweep (sweep.py, HQ #213) lets this job's box live, or None for its default (120). The box's
    command runs for agent_timeout + setup_timeout, so the default covers a job only when the agent has under about
    an hour; a longer job gets a limit tag of its own. A limit in opts shorter than that, or a job past the 24-hour
    cap, is refused before anything is rented or GitHub is asked. Raises JobRefused."""
    get = lambda k: opts.get(k, _BOX_DEFAULTS[k])  # noqa: E731
    try:
        return box.box_limit(opts.get("limit"), up_timeout=get("up_timeout"),
                             cmd_timeout=agent_timeout + setup_timeout + box.packages_time(opts.get("packages")),
                             gone_timeout=get("gone_timeout"), unseen_wait=get("unseen_wait"),
                             unseen_tries=get("unseen_tries"))
    except box.BoxError as e:
        raise JobRefused(str(e)) from None


def run_job(repo: str, commit: str, text: str, *, github: GitHub, secrets: dict[str, str], base: str | None = None,
            branch: str | None = None, agent_timeout: float = 3600, setup_timeout: float | None = None,
            git_base: str = GIT, api_base: str = API, retry_pause: float = RETRY_PAUSE, save_dir: Path | None = None,
            limits: Limits = LIMITS, out_max: int = OUT_MAX_BYTES, free_min: int = FREE_MIN_BYTES,
            box_opts: dict | None = None, out=None, err=None, now: datetime | None = None,
            share: Path | None = None, share_path: str = SHARE_PATH, model: str = box.MODEL,
            effort: str = box.EFFORT, issue: int | None = None) -> JobResult:
    """Check with GitHub, then rent a box that does the job and opens the pull request, then delete the box.
    Raises JobRefused before anything is rented; after that it never raises for a failed step.
    share (HQ #216): a folder here that reaches the box at share_path before the agent starts; the files the agent
    adds to it come back into it. model, effort: passed to claude on the box, always (HQ #238: default box.MODEL and
    box.EFFORT, never Claude Code's default of the day); the first line out names them. issue (HQ #225): the ticket's issue number
    in the repo; the box reads it with its comments, keeps it fresh for the agent, and refuses to start without it."""
    out = out or sys.stdout
    check_names(repo, commit, base)
    missing = [n for n in SECRETS if not secrets.get(n)]
    if missing:
        raise JobRefused(f"not set: {', '.join(missing)}")
    check_job(text)
    for what, value in (("model", model), ("effort", effort)):
        if not PICK_NAME.fullmatch(value or ""):
            raise JobRefused(f"{value!r} is not a {what} name")
    if branch is not None and (not REF_NAME.fullmatch(branch) or ".." in branch):
        raise JobRefused(f"{branch!r} is not a branch name")
    if issue is not None and not 0 < issue < 10**9:
        raise JobRefused(f"{issue!r} is not an issue number")
    files = None
    if share is not None:
        files = pack_share(Path(share))
        if len(files) > SHARE_MAX_BYTES:
            raise JobRefused(f"the shared folder {share} is {len(files)} bytes packed; the most it may be is "
                             f"{SHARE_MAX_BYTES}")
    branch = branch or new_branch(now)
    if setup_timeout is None:
        setup_timeout = limits.budget(retry_pause)
    opts = dict(box_opts or {})
    try:
        box.check_packages(list(opts.get("packages") or []))
    except box.BoxError as e:
        raise JobRefused(str(e)) from None
    opts["limit"] = box_limit(agent_timeout, setup_timeout, opts)
    sizes = dict(agent_timeout=agent_timeout, setup_timeout=setup_timeout, git_base=git_base, api_base=api_base,
                 pause=retry_pause, limits=limits, out_max=out_max, free_min=free_min,
                 share_path=share_path if share is not None else "", model=model, effort=effort,
                 issue=str(issue) if issue else "")
    # The size, before GitHub is asked: the script's size does not depend on the answers but for the sha's length.
    probe = job_command(repo=repo, start="0" * 40, base=base or "main", branch=branch, job=text, **sizes)
    if len(probe.encode("utf-8")) > SCRIPT_MAX_BYTES:
        raise JobRefused(f"the box's script would be {len(probe.encode('utf-8'))} bytes, over the {SCRIPT_MAX_BYTES} "
                         "it may be. Shorten the job")
    sha, base = github.check(repo, commit, base)
    command = job_command(repo=repo, start=sha, base=base, branch=branch, job=text, **sizes)
    sent = {n: secrets[n] for n in SECRETS}  # the only GitHub credential that goes to the box is GITHUB_TOKEN_BOX
    opts.update(secrets=sent, cmd_timeout=agent_timeout + setup_timeout, out=_HideBundle(out),
                agent_runner=AGENT_RUNNER)
    if files is not None:
        opts["files"] = files
    if err is not None:
        opts["err"] = err
    try:  # HQ #238: the run's first line names what the agent runs at
        out.write(f"job: model={model} effort={effort}\n")
        out.flush()
    except (OSError, ValueError):
        pass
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
    if got["share"] and share is not None:
        jr.shared, more = save_share(got["share"], Path(share))
        jr.notes += more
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
    if jr.shared:
        lines.append(f"job: came back in the shared folder: {', '.join(sorted(jr.shared))}")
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
    ap.add_argument("--limit", type=int, default=None, metavar="MINUTES",
                    help=f"minutes the sweep lets this box live (default {box.DEFAULT_LIMIT_MIN}, or longer when "
                         f"the timeouts need it; at most {box.MAX_LIMIT_MIN})")
    ap.add_argument("--branch", help="the branch to push (default: box/job-<time>-<hex>); it must not exist yet")
    ap.add_argument("--share", type=Path, help=f"a folder that reaches the box at {SHARE_PATH} before the agent "
                    "starts; the files the agent adds come back into it (HQ #216)")
    ap.add_argument("--expose", type=Path, help="a folder that holds the way in to the box while it lives: host, "
                    "user, key, known_hosts, label (HQ #216)")
    ap.add_argument("--stop-file", type=Path, help="a file whose appearing stops the job and deletes the box "
                    "(default: stop in the --expose folder); the stop for a job that no signal reaches (HQ #216)")
    ap.add_argument("--model", default=box.MODEL, help=f"claude's model on the box (default {box.MODEL})")
    ap.add_argument("--effort", default=box.EFFORT, help=f"claude's effort on the box (default {box.EFFORT})")
    ap.add_argument("--issue", type=int, help="the ticket's issue number in --repo: the box reads it and its comments "
                    "and keeps them fresh for the agent at %s (HQ #225)" % ISSUE_PATH)
    box.add_package_options(ap)
    a = ap.parse_args(argv)
    try:
        return _run(a)
    finally:
        if a.expose is not None:
            mark_ended(a.expose)


ENDED = "ended"  # the done marker in the --expose folder (HQ #216); remote.py reads it by this name


def mark_ended(folder: Path) -> None:
    """job.py's last step when it has a way in folder (HQ #216): an `ended` file there. It is the proof, for remote.py,
    that this job.py will touch its box no more (the box was deleted, reported not gone, or never rented), so a box
    still named in the folder may be deleted by its label. A job.py that is killed writes none, and then only the
    operating system's word that its PID is gone counts."""
    try:
        folder.mkdir(parents=True, exist_ok=True)
        tmp = folder / (ENDED + ".new")
        tmp.write_bytes(b"ended\n")
        os.replace(tmp, folder / ENDED)
    except OSError as e:
        print(f"job: could not write {folder / ENDED} ({e})", file=sys.stderr)


def _run(a) -> int:
    if sys.version_info < box.PY_MIN:
        print(f"job: needs Python {box.PY_MIN[0]}.{box.PY_MIN[1]} or newer; this is {sys.version.split()[0]}. "
              "Nothing was rented.", file=sys.stderr)
        return NOTHING_RENTED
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
        packages = box.packages_from(a)
    except box.BoxError as e:
        print(f"job: {e}. Nothing was rented.", file=sys.stderr)
        return NOTHING_RENTED
    try:
        jr = run_job(a.repo, a.commit, text, github=GitHub(secrets["GITHUB_TOKEN_BOX"], api=API), secrets=secrets,
                     base=a.base, agent_timeout=a.timeout, branch=a.branch, share=a.share, model=a.model,
                     effort=a.effort, issue=a.issue,
                     box_opts=dict(region=a.region, plan=a.plan, os_id=a.os_id, up_timeout=a.up_timeout,
                                   limit=a.limit, expose=a.expose, packages=packages,
                                   stop_file=a.stop_file or (a.expose / "stop" if a.expose else None)))
    except JobRefused as e:
        print(f"job: {e}. Nothing was rented.", file=sys.stderr)
        return NOTHING_RENTED
    return jr.code


if __name__ == "__main__":
    sys.exit(main())
