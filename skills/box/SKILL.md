---
name: box
description: >-
  Rent a Vultr server for one job: one command rents it, runs a shell command or a headless Claude agent on it as a
  non-root user, prints the output, exits with the command's code, and deletes the server. Use when a session or
  script needs a clean throwaway Linux machine, or an agent run away from this machine. `job.py` has an agent on a
  box do a job on a GitHub repo and open a pull request. `sweep.py` deletes any box past its time limit, hourly on
  hq-bot, and tells Dom.
---
# Box

A **box** is a rented Vultr server that lives for one job and is then deleted. `$SKILL_DIR/box.py` does the whole loop in one command: rent, wait until SSH answers, run the command as the non-root user `box`, print its output, delete the box, and ask Vultr again to confirm it is gone.

```
python3 $SKILL_DIR/box.py run   --cmd "uname -a"
python3 $SKILL_DIR/box.py run   --cmd 'curl -s -H "Authorization: Bearer $API_TOKEN" https://example.test' --secret API_TOKEN
python3 $SKILL_DIR/box.py agent --prompt "Use Bash to print the kernel name, then say it in one line."
```

`agent` installs Claude Code on the box with its official install script and runs `claude -p <prompt> --allowedTools Bash`, with its input closed. It needs `CLAUDE_CODE_OAUTH_TOKEN` in the environment, and passes it to the box as a secret.

Options for both: `--secret NAME` (repeat it), `--region` (default `lax`), `--plan` (default `vc2-2c-4gb`), `--os` (default `2284`, Ubuntu 24.04), `--timeout` (seconds the command may run, default 1800), `--up-timeout` (seconds to rent the box and reach SSH, default 900), `--limit` (minutes the sweep lets this box live; see The sweep), `--package NAME` and `--packages-file FILE` (system packages; see System packages at first boot).

A `--cmd` built on Windows can carry CR line ends, which bash on the box refuses (`set: -: invalid option`). `box.py` turns them into plain line ends and says so on stderr.

The command's output goes to stdout. The box's own messages go to stderr, each starting `box:`, with the time each step took.

## What it needs

- `vultr-cli` (3.4.0 was tested), `ssh` and `ssh-keygen` (OpenSSH) on the path, and Python 3.10 or newer (`box.py` and `job.py` refuse an older one before anything is rented).
- `VULTR_API_KEY` in the environment. `vultr-cli` reads it from there, so it is never on a command line.
- For `agent`: `CLAUDE_CODE_OAUTH_TOKEN` in the environment.
- For `job.py` on Windows: `pip install truststore`. Python's own TLS check reads only the roots saved on disk, and Windows may not have saved a newer root yet (GitHub's chain moved to Sectigo's E46 root by 2026-12-08), so the pre-check fails with `CERTIFICATE_VERIFY_FAILED`. With truststore, Windows does the check. Without it, certifi's roots are used when installed.

Nothing is rented when a tool or a key is missing.

## Getting the keys

Both keys are in Doppler. The project and config are named in HQ issue #212. On a machine signed in to Doppler:

```
doppler run --project <project> --config <config> -- python3 $SKILL_DIR/box.py agent --prompt "..."
```

A Claude session on the PC cannot open Doppler's login. It reads the keys through the studio, as HQ issue #212 says.

The Vultr key works only from the IP addresses on its allowed list. From any other address Vultr answers "Unauthorized IP address", and `box.py` says so plainly and rents nothing. Add the address in the Vultr dashboard, under Account, API.

## What it costs

The default box is plan `vc2-2c-4gb`: 2 cores, 4 GB, $0.03 an hour, in Los Angeles. Vultr bills a server until it is deleted, whether or not anything runs on it. A run of a few minutes costs a few cents at most (the first real run took 1.8 minutes, start to delete). A box left behind costs about $0.72 a day, which is why the delete is confirmed and the sweep deletes any box past its limit (HQ #213).

## A bigger box

`--plan` picks the Vultr plan. `vc2-4c-8gb` is 4 cores and 8 GB, about $0.06 an hour; Dom ruled it for one project's builders (2026-12-08), whose test suite took 386 s on the default box and 77 s on 4 cores. `job.py` and `remote.py start --machine box` take `--plan` too; a `/coordinate` run reads it from the project's machine file.

## System packages at first boot (HQ #222)

`--package NAME` (repeat it) and `--packages-file FILE` (names by spaces or lines; `#` starts a note) give the box system packages. `box.py`, `job.py` and `remote.py start --machine box` all take them. The box's first boot installs them as root with `apt-get install -y --no-install-recommends`, from cloud-init's `runcmd`, before the command or the agent starts: `box` and `agent` still have no root. A Playwright Chromium needs this (see the list below).

- **A name is checked before anything is rented.** Only a plain package name passes: small letters, digits, and `+ . -` after the first, at most 100 characters and 300 names. No version (`=1.0`), no architecture (`:amd64`), no option (`-y`). `box.py` and `job.py` exit 2; `remote.py` refuses, and starts nothing.
- **A package that does not install stops the run.** The install fetches apt's lists (trying for up to 5 minutes, since the image's own daily apt job may hold their lock at first boot), installs all the names at once, and if that fails asks apt, name by name and without installing (`apt-get -s`), which would not install. Its word goes to `/var/lib/box-packages`: `ok`, `update` (apt could not fetch its lists) or `bad <names>`. The command starts only on `ok`. Otherwise the run exits 96 with a `box: ssh: box: these system packages did not install: <names>` line and the last lines of apt's log (`/var/log/box-packages.log`), and the box is deleted. In `job.py` it is a job with no pull request (exit 4), and the `job:` lines name the package.
- **Time.** apt waits up to 600 s for its lock (the image's own updates may hold it at first boot). The command gets 900 s more for the install (`PACKAGES_SECS`), and the box's limit for the sweep counts them.
- **With no package, a box is made exactly as before:** no `runcmd`, no install script.

What Playwright's Chromium needs on Ubuntu 24.04 (the default image), Playwright's own list for that release (HQ #222; a project's first tries on a box named eleven of these missing):

```
libasound2t64 libatk-bridge2.0-0t64 libatk1.0-0t64 libatspi2.0-0t64 libcairo2 libcups2t64 libdbus-1-3 libdrm2
libgbm1 libglib2.0-0t64 libnspr4 libnss3 libpango-1.0-0 libx11-6 libxcb1 libxcomposite1 libxdamage1 libxext6
libxfixes3 libxkbcommon0 libxrandr2
```

The same list is in `$SKILL_DIR/chromium-packages.txt`, for `--packages-file`. Then, as the box's user: `npx playwright install chromium` (or `uv run playwright install chromium`), and a launch.

## The host key: how a caller knows it reached the right box

Each run makes a fresh host key with `ssh-keygen` and puts it on the box in the cloud-init user data. The user data also deletes the image's own host keys. `box.py` then trusts only that key: a known-hosts file holding just that key and the box's address, `StrictHostKeyChecking=yes`, and `GlobalKnownHostsFile=/dev/null`. So SSH answers only from a machine that holds the key this run made, and a box that shows any other key never gets the command or a secret. If the key never matches, the run times out and the box is deleted.

The user data goes to `vultr-cli --userdata` as plain text: `vultr-cli` 3.4.0 base64-encodes it itself (its `instance create` code), so `box.py` does not.

The cost of this choice: the host's private key goes to Vultr in the user data, and is on `vultr-cli`'s command line while the create call runs (another user on this machine could read it in `ps` then). It is made for this one box, lives in this run's temp folder, and is worth nothing once the box is deleted. Vultr, which holds it, runs the box anyway.

Each run also makes a fresh client key. The box's only login is the user `box`, with that key. Root login and passwords are turned off. Every `ssh` call runs with `-F /dev/null`, so the caller's `~/.ssh/config` never applies, and with agent, X and port forwarding off: nothing of this machine's reaches the box. Nothing is added to the Vultr account but the server itself, so there is no SSH key object to clean up.

## Cleanup

- The delete runs whatever happens first: the command fails, a step times out, an error, Ctrl+C, a closed terminal, or a kill signal. Only the first such signal stops the run. Any later one, and any that lands after a step has already failed, is ignored with a message, so no signal can skip the delete.
- No error stops the cleanup. A `vultr-cli` call that hangs past its 90 s limit, or fails any other way, only means the box is not confirmed gone. A slow call while waiting for the box to come up does not end the wait either.
- Cleanup can only match this run's box. A server is this run's when its id is the one the create call returned, or its label is this run's label exactly. The label is `box-<made time>-<12 random hex digits>`, so no other server has it. If the create call fails or times out after Vultr made the server, the label still finds it. Because such a server can show in the list late, a create that gave no id is called gone only after three empty lists, 15 s apart.
- After deleting, `box.py` lists the whole account again, every page, until no server with this run's id or label is left. If Vultr still lists it, or the account cannot be listed, it prints `BOX NOT CONFIRMED GONE`, the delete command to run by hand, and exits 90.

## The mark

Every box carries a mark that says it is a box and when it was made:

- tags `box` and `box-made-<time>`, for example `box-made-20261208t153012z` (UTC);
- the label `box-<the same time>-<12 hex digits>`;
- only when the box has a limit of its own: the tag `box-limit-<minutes>m`.

`made_at(instance)` in `box.py` reads it, and returns nothing unless the first three parts are there and agree. Live servers have plain labels and never carry the mark (`decisions.md`, 2026-12-07).

## The sweep

A box left behind costs money until it is deleted. `$SKILL_DIR/sweep.py` lists the whole account, every page, and deletes every box older than its limit, then lists again until Vultr no longer shows it. It prints one line for each box it deleted, kept or could not delete.

```
python3 $SKILL_DIR/sweep.py --dry-run        # say what it would delete; delete and tell nothing
python3 $SKILL_DIR/sweep.py                  # delete, and tell Dom
```

- **Only boxes.** A server is a box only when `made_at` reads the whole mark. Every other server is left alone, whatever its age or name. The sweep only lists and deletes; it deletes by id.
- **The limit.** The default is 120 minutes (`DEFAULT_LIMIT_MIN` in `box.py`); `--default-limit` changes it for one sweep. A caller sets another limit for one box with `box.py --limit MINUTES` (or `run_box(limit=...)`), which writes the tag `box-limit-<minutes>m`. A box must outlive its own job: when `--up-timeout` plus `--timeout` (and the cleanup's time, plus 15 minutes) need longer than 120 minutes, `box.py` writes that limit by itself, and it refuses a `--limit` shorter than that before renting anything. No limit may pass 24 hours.
- **Telling Dom.** When the sweep deletes a box or fails, it sends one plain-text POST to `$BOX_SWEEP_NOTIFY_URL`: an [ntfy](https://ntfy.sh) topic, which Dom reads in the ntfy phone app. It is the simplest channel that reaches his phone from a server: one HTTPS call from the standard library, no account, no library, nothing to sign in to or renew. The topic's name works as its password, so make it long and random; the message holds box labels and ids, never a key. `$BOX_SWEEP_NOTIFY_TOKEN`, when set, goes as a Bearer token, for a reserved topic.
- **No way to tell Dom, no sweep.** With `$BOX_SWEEP_NOTIFY_URL` unset, empty, still env.example's placeholder, or not an http(s) URL, the sweep stops at the start with `FAILED before it started` on stderr and exit 1, before it lists or deletes anything. `--dry-run` needs no URL. When the alert cannot send (no URL, or ntfy down), it says `COULD NOT TELL DOM` in its journal (`journalctl -u box-sweep-alert.service`) and exits 1; nothing tells Dom of that, so step 6 below checks the URL by hand.
- **A server it cannot read.** A server that carries the whole mark but whose time is not a real date (such as month 13), or one not shaped like a Vultr server, is left alone and named in the notice as a failure; the rest of the account is still swept. It is named again every hour until someone fixes or deletes it by hand.
- **Exit codes.** 0 done (Dom heard of any delete). 1 failed, and Dom was not told. 3 failed, and Dom was told.

### The schedule on hq-bot

The sweep runs every hour on the bot server `hq-bot` (`decisions.md`, 2026-12-07), from the systemd units in `$SKILL_DIR/systemd/`. A box left behind lives at most its limit plus about an hour. `box-sweep.service` reads the Vultr key from Doppler with a service token, so it needs no one's terminal. When the service fails for any reason (Doppler, Vultr, a crash, a time-out), `OnFailure=` starts `box-sweep-alert.service`, which tells Dom, unless the sweep already did (exit 3). The alert reads only the notify URL from the env file, so it works when Doppler does not. It needs systemd 251 or later to see the sweep's exit code (Ubuntu 24.04 has 255; `hq-bot` runs Ubuntu 26.04.1, with a systemd well past 251); on an older systemd, a failure the sweep already told Dom about is told twice.

Install, as root on `hq-bot`:

1. Tools: `apt-get install -y python3`, the Doppler CLI from its apt source ([Doppler's install page](https://docs.doppler.com/docs/cli)), and `vultr-cli` 3.4.0 from its GitHub release, put at `/usr/local/bin/vultr-cli`.
2. In Vultr (Account, API), add `hq-bot`'s public IP to the key's allowed list.
3. In Doppler, make a read-only service token on a config that holds `VULTR_API_KEY`. A service token reads every secret in its config, so the narrowest is a project of its own that holds only `VULTR_API_KEY`.
4. In ntfy, pick a long random topic and subscribe to it in the app.
5. The user, the code and the settings:
   ```
   useradd --system --no-create-home --shell /usr/sbin/nologin box-sweep
   install -d -m 755 /srv/box-sweep
   install -m 644 skills/box/box.py skills/box/sweep.py /srv/box-sweep/        # from a deebo-skills checkout
   install -d -m 700 /etc/box-sweep
   install -m 600 skills/box/systemd/env.example /etc/box-sweep/env            # then fill in the two values
   install -m 644 skills/box/systemd/box-sweep*.service skills/box/systemd/box-sweep.timer /etc/systemd/system/
   systemctl daemon-reload
   ```
6. Check it by hand: `systemctl start box-sweep.service`, then `journalctl -u box-sweep.service -n 20`. It should list the account and delete nothing that is not a box.
   Then check the alert reaches Dom: `systemctl start box-sweep-alert.service`. His phone shows `Box sweep on hq-bot FAILED` with `result unknown, exit unknown` (that is this test), and `journalctl -u box-sweep-alert.service -n 5` shows `told Dom`, not `COULD NOT TELL DOM`.
7. Turn the schedule on: `systemctl enable --now box-sweep.timer`, and check `systemctl list-timers box-sweep.timer`.
8. Add a row for the sweep to `hq-bot`'s "What runs here" in HQ's `machines/`.

To update, copy the two files again. To stop it, `systemctl disable --now box-sweep.timer`.

### A login that cannot touch the other servers

Vultr has none that fits (checked against Vultr's docs, 2026-12-08). Its older sub-users get account-wide permissions ("Manage Servers", "Deploy New Servers"): a sub-user that may delete a box may delete every server. Its newer IAM can scope a policy to resource UUIDs, or `*`, and to nothing else: no tags, no conditions. A box's UUID does not exist until it is made, so no policy can say "only boxes". The nearest is a user allowed `compute.instance.*` on `*` with a Deny on each live server's UUID, which Vultr's docs do not say wins over the Allow, and which must be updated by hand for every new live server. A wall that holds is a second Vultr account for boxes only. Until then the mark is the guard.

## Secrets

`--secret NAME` passes the environment variable `NAME` to the command on the box. The value travels on SSH's input, never on a command line. Nothing here writes it to a file or a log, and any line of output or message that holds it is printed with `[secret NAME]` in its place. On the box, the command sees it as an ordinary environment variable. Every newline at the very end of a value is dropped on the way (the box reads it with `$(...)`). A secret name uses capitals, digits and `_`, and cannot be a shell setting such as `PATH`.

## A job on a repo (`job.py`, HQ #215)

`$SKILL_DIR/job.py` has an agent on a box do a job on a GitHub repo. The result comes back as a pull request, and then the box is deleted:

```
python3 $SKILL_DIR/job.py --repo OWNER/NAME --commit main --job "Add a NOTES.md that lists three made-up fruit."
```

Options: `--job-file FILE` in place of `--job`, `--share`, `--expose`, `--stop-file`, `--branch`, `--model` and `--effort` (see A builder for /coordinate, below), `--base BRANCH` (default: the repo's default branch), `--timeout` (seconds the agent may work, default 3600; the box gets 2700 s more, see below), and `--region`, `--plan`, `--os`, `--up-timeout`, `--limit` as for `box.py`.

It needs `VULTR_API_KEY`, `CLAUDE_CODE_OAUTH_TOKEN` and `GITHUB_TOKEN_BOX` in the environment. `GITHUB_TOKEN_BOX` is a fine-grained token Dom makes: only the repos he picks, read and write on code and pull requests, read on issues, with an end date. It is in Doppler, project `brain`, config `prd`.

What happens:

1. Before anything is rented, `job.py` checks the job's size (at most 20,000 bytes) and asks GitHub, with the token, whether the token covers the repo and may push to it, the commit is in it, and the base branch exists. Any "no" stops the job with a message that names the repo, and exits 2. A rate limit, a refusal (403) and a GitHub fault (5xx) are each said as what they are.
2. A box is rented as for `box.py`, with a second user, `agent` (see below). Both secrets go on SSH's input. The box clones the repo into the home of `box`, fetches the commit by its sha if no branch or tag holds it (a commit on a pull request's ref), and makes a new branch `box/job-<time>-<6 hex digits>` there. It hands `agent` a copy as a git bundle. `agent` runs Claude Code in its own home: `claude -p`, its input closed, the tools Bash, Read, Edit, Write, Glob and Grep, and `AskUserQuestion` refused, under `timeout`. Its prompt says no person will answer.
3. However the agent stops (it finishes, fails or runs out of time), every process of `agent`'s is killed, and its work comes back to `box` as a bundle, in two goes. First its commits: its checked-out commit (a detached head too) and the tip of every branch it made, so a head left with no commit (`git checkout --orphan`) or left at the start loses nothing. If its commits sit on more than one branch, one more commit joins them: the pull request holds every commit, with the files of one branch (the checked-out one when it can), and a `job: note:` line says so. Then, in a second bundle, the same plus one more commit for any work it left uncommitted. The look for uncommitted work can be slow, so if it runs out of time, the commits still come back. If any of it cannot be saved, a `job: note:` line says what came back and what did not. If the agent made no commits, an empty commit carries the report. `box` pushes the branch and opens the pull request itself, each tried up to three times. A pull request that GitHub made but whose answer was lost is found, not made twice. The agent writes its report to `$HOME/job-report.md`, first line `Finished: yes` or `Finished: no`. The job counts as finished only when the agent exited 0 and its report says `Finished: yes`. Otherwise the pull request's title starts `[unfinished]`, and its body says why. A long report is cut to fit GitHub's limit on a pull request's body.
4. Each bundle the agent's side writes for `box` is at most 1,000,000,000 bytes. Work over that does not come back, and a `job: note:` line says so. Before `box` reads the bundles back, it checks that the box has 1,000,000,000 bytes free plus twice their size. If not (the agent may have filled the disk), it first deletes every file of `agent`'s: its home, and its files in `/tmp`, `/var/tmp` and `/dev/shm`. A `job: note:` line says so.
5. If the push fails all three times, the work comes back to this machine: the box prints it as a bundle, and `job.py` saves it in the current folder as `box-job-<time>-<hex>.bundle`. The `job:` lines give the commit's sha and the `git fetch` line that gets it, in a clone of the repo. A bundle over 50 MB does not come back, and a line says so.
6. The box is deleted and confirmed gone.

Every step that waits on the network or on the agent has a time limit, so a stalled connection cannot use up the box's time before the work is saved. The box gets 2700 s more than `--timeout`, the sum of these limits: 300 s to clone the repo, 120 s to fetch a commit by its sha, 600 s to set up the agent (install Claude Code), 60 s past the agent's own time, 300 s to save its work, 60 s to delete its files when space is short, 120 s for each of the three push tries with 10 s and 20 s between them, and 300 s to open the pull request; 30 s after each limit for the step to stop; and 270 s to bring the work back and for the box's own short steps. The clone, the fetch and each push run under `timeout`, cut to the time left before the last 600 s, which are kept for the pull request or for bringing the work back. A push that has no time left does not start, and the work comes back as in step 5. The sweep must not delete the box mid-job, so `job.py` works out the box's limit (see The sweep) from `--up-timeout` plus `--timeout` plus these 2700 s, before anything is rented or GitHub is asked: a job with the default hour gets the tag `box-limit-139m`, a job whose agent has under about 40 minutes keeps the sweep's 120, and a `--limit` too short for the job, or a job past 24 hours, is refused with exit 2.

The report comes back on stdout: lines starting `job:` say whether the job finished and why, the pull request's link, the branch, the commit, any notes, and what the agent reported.

Exit codes: 0 finished, with a pull request; 3 a pull request, but the job did not finish; 4 no pull request came back (the `job:` lines say why, and where the work is); 2 nothing was rented; 90 the box could not be confirmed gone (this beats every other code).

What the pre-check cannot prove: GitHub answers the repo call for a public repo whatever the token covers, and its `permissions` there describe Dom's account, not the token. So for a public repo, a token that does not list it passes the check, and the job fails at the push, after the box is rented. The work then comes back as a bundle. For a private repo the token does not list, GitHub answers 404 and the job stops before renting.

### A builder for /coordinate (HQ #216)

`/coordinate` runs `job.py` for a ticket marked for a box (`remote.py start --machine box`, in the `coordinate` skill). Six options are there for it, plus `--plan` and the system packages (HQ #222), which `remote.py` hands on as they are; a job that uses none of them runs as before.

- `--share DIR`: a folder here that reaches the box at `/tmp/box-share` before the agent starts (the mirror run folder: the build rules, the scripts, `reports/`, `handovers/`). It goes packed on SSH's input, at most 2,000,000 bytes; a bigger one is refused before anything is rented. On the box, every folder in it is open to `agent` (mode 1777: it may add files, and may not move or change the ones sent) and every file sent is read-only (644). If `/tmp/box-share` is already there, the job stops before the agent starts. After the agent stops and all its processes are killed, each file it added comes back into `DIR`: only plain files with plain names (letters, digits, `.`, `_`, `-`), never through a link (`os.fwalk`, `O_NOFOLLOW`), never a pipe, at most 1,000,000 bytes each and 5,000,000 in all, under a 60 s limit (part of the 270 s for the box's own short steps). Here a file is not saved under a Windows device name (`CON`, `NUL.txt`, `COM1` and the like) or a name with a part that ends in a dot. A `job: note:` line counts what did not come back, and a `job: came back in the shared folder:` line names what did.
- `--expose DIR`: while the box lives, `DIR` (mode 700) holds the way in: `host`, `user`, `key` (a copy of this run's client key, mode 600), `known_hosts` (this run's host key only) and `label`. They are written once SSH answers with this run's host key, and removed before the box is deleted, whatever happens, with the stop file there. As its last step `job.py` writes `ended` in `DIR`: the proof that it will touch its box no more. The coordinator reads the builder's report over SSH with them. Anyone who can read `DIR` can log in as `box`, whose processes hold `GITHUB_TOKEN_BOX`, so keep it in a folder only this machine's user can read, never on a shared drive.
- `--stop-file FILE` (default: `stop` in the `--expose` folder): when this file appears, the job stops as Ctrl+C stops it, and the box is deleted. `job.py` looks for it at most a second apart. It is the stop that needs no signal: on Windows `job.py` runs with a console of its own and no window, which no Ctrl+Break from another console reaches.
- `--branch NAME`: the branch to push, in place of `box/job-<time>-<hex>`. It must not exist yet in the repo.
- `--model NAME`, `--effort LEVEL`: passed to `claude -p` on the box as `--model` and `--effort`.

`box.py` has the parts this needs, as `run_box` options: `files` (bytes that reach the box with the command, in `$HOME/box-files`, mode 600, named by `$BOX_FILES`), `expose` (the folder above, written as bytes, so the key keeps its plain line ends on Windows) and `stop_file`.

What `remote.py --machine box` does with them (the coordinate skill says when and how the coordinator uses it):

- `start` runs `job.py` here in the background, with its output in `~/.coordinate/<run folder name>/box/<ticket id>/logs/<ticket id>-<n>.log`. That folder also holds `share/` (the mirror run folder: `BUILD-RULES.md`, `coordinator.txt`, `run-state.json` and the coordinate scripts, with every path of the run folder turned into `/tmp/box-share`'s), `way/` (`--expose`) and `job.json`. A bundle of work that could not be pushed lands there too.
- The box clones the repo at `--commit`, and the builder works on a new branch, `box/<ticket id>-<time>-<6 hex digits>`. The pull request goes into `--base` (default: `--commit`). The builder may work for 10800 s (`--timeout`). It has the tools Bash, Read, Edit, Write, Glob, Grep and Agent, so it starts helpers and runs the Claude stand-in reviews on the box (HQ #225). It has no messages, and no remote to fetch from. `start` adds a note to its brief: on a box, do not push; the box pushes. With `--issue <number>` (job.py and `remote.py start`), the box reads that issue in the repo and its comments with its own token, writes them to `/tmp/box-issue/issue.md` (the builder may read it, not write it), and writes them again every 5 minutes while the builder works (HQ #225). The builder never gets a token. A start whose issue cannot be read fails before the builder starts.
- `status` reads the report and handovers over SSH through `way/` while the box lives (at most 1,000,000 bytes a file, 4,000,000 in all, the last 20 handovers), and from `share/` once the job ended. It prints only the first 64 KB and the last 1 MB of the log. `agent=` and the box lines come from `job.py`'s own log lines (those at a line's start), found by a scan of the whole log that each status takes on from where the last stopped (`log-scan.json`).
- `stop` writes the stop file, and sends SIGTERM where there are signals (never on Windows, so no reused PID is signalled). Whether the PID is still this `job.py` is checked by its command line, or on Windows by the time the process was made, saved at start. `job.py` counts as gone only on proof: its `ended` file in `way/`, or the system's word that no process has the PID or that another program has it. A failed check, or on Windows no saved start time, is unknown: `status` says `alive=unknown`, `start` refuses, and `stop` writes only the stop file, waits for `ended`, and deletes nothing without it. When `job.py` is gone and `way/label` is still there, `stop` (or the next `start`, before it clears `way/`) deletes that box by its label, as `box.py`'s cleanup does, writes `box: BOX CONFIRMED GONE` in the log, and removes `way/`; a box not confirmed gone keeps its label for the next stop, and the log says `BOX NOT CONFIRMED GONE`. `status` takes the last of those two lines.

### Where the GitHub token goes

The token is the only GitHub credential that goes to the box. It is never on a command line, in the output, or in a file, on the box or here. Git gets it from a credential helper that reads it from the environment each time it is asked, answers only for the repo's own host (`github.com`), and stores nothing. So there is no credential store, no `.netrc`, and the remote URL is the plain `https://github.com/OWNER/NAME.git`. The pull request is opened by a short Python script on the box that puts the token in a header. Here, the pre-check does the same inside `job.py`.

On the box, the token is only in the processes of the user `box`. The agent runs as the user `agent`:

- The box's first boot (`box.py`'s cloud-init, when `job.py` asks for it) makes `agent`, with no login, and puts one program, `/usr/local/bin/box-agent`, owned by root. A sudoers rule lets `box` run that program as `agent`, and nothing else. `agent` has no sudo at all. The program's text is `AGENT_RUNNER` in `job.py`.
- `sudo` resets the environment, so the token does not reach `agent`. The Claude token goes to the program on its input.
- Linux lets a user read another process's environment only if it is that process's own user (or root), so `agent` cannot read the token from the processes of `box`. The script closes the home of `box` (mode 700), where its copy of the repo is.
- The work moves between the two users only as git bundles and the report's text, through files `box` makes and owns. `box` makes the files `agent` may write only after the agent's run, when none of its processes is left, so only `box-agent`'s save step writes them, each to a size limit. `box` never runs git in a repo `agent` could write, so no hook, fsmonitor, filter or config of `agent`'s ever runs with the token. Every git command `box` runs also turns off hooks, fsmonitor, `core.sshCommand`, askpass, signing and the `ext` transport, and asks only this job's credential helper.
- After each step, every process of `agent`'s is killed, so nothing it left running can act later. Every line `agent` prints, and every line of its report, comes back indented, so none can pass for the box's own `box-job:` lines.

What this does not cover: the two users share one machine and one kernel. A kernel or `sudo` flaw that lets a user become root would let the agent reach the token. The token's narrow cover and end date still limit what anyone could do with it. Not yet run on a real box: the tests use a fake `sudo` that cannot change the user, and the sudoers rule was checked with `visudo`.

## Exit codes

The command's own exit code, or:

| Code | Meaning |
|---|---|
| 2 | A tool, key or secret is missing. Nothing was rented. |
| 1 | A Vultr error. The box was deleted. |
| 124 | A step timed out. The box was deleted. |
| 130 | Interrupted. The box was deleted. |
| 97 | The command would have run as root, so it did not run. |
| 96 | A system package asked for did not install, so the command did not run (HQ #222). The box was deleted. |
| 90 | The box could not be confirmed gone. This beats every other code. |

The command's own code shares these numbers. A command that itself exits 1, 2, 90, 96, 97, 124 or 130 looks like the box's code of that number, and `ssh` exits 255 when the connection drops mid-run. To tell them apart, read the `box:` lines on stderr. `timed out`, `interrupted`, `failed` or `BOX NOT CONFIRMED GONE` mean the code is the box's. `command exited <n>` means the code came back over SSH: the command's own, unless a line says `refusing to run the command as root` (97), `did not install` (96) or an `ssh:` line says the connection dropped (255).

## Traps

- Claude Code refuses to skip its permission prompts as root. That is one reason the command runs as `box`.
- An agent whose input is open reads the rest of the script. `box.py` closes the command's input.
- The box waits for its first-boot setup (cloud-init) to end before the command starts.
- A known-hosts setting of `nul` makes Git's ssh write a file named `nul` in the working folder. `box.py` uses `/dev/null`.
- The user `box` has no sudo, except that on a `job.py` box it may run `/usr/local/bin/box-agent` as `agent`. Neither can install packages as root: name them with `--package`, and first boot installs them (HQ #222).
- Package names differ between Ubuntu releases: on 24.04 many libraries carry `t64` (`libasound2t64`, not `libasound2`). A name the release does not have stops the run with exit 96, before the command.
- Keep `box.py` in a process that outlives your shell. On 2026-12-08 the PC ran short of memory and Claude Code stopped the background shell that held `box.py`: the box stayed up with nothing left to delete it, and was deleted by hand by its label about 25 minutes later. The sweep deletes such a box once it is past its limit (120 minutes by default). If you see the run die, delete the box by its label at once (`vultr-cli instance list`, then `vultr-cli instance delete <id>`).
- A job is at most 20,000 bytes: the box's whole script reaches bash as one command line, which Linux caps at 128 KiB, and the pull request's body holds the job.

## Tests

`python3 -m pytest $SKILL_DIR/tests -q`. The tests play Vultr with a fake account behind `Vultr.runner`, and the box with a local bash. No test rents a real box, calls Vultr or sends a notice. `test_job.py` also plays GitHub: a bare repo the box clones from and pushes to, an API server on 127.0.0.1, a fake `claude` that commits, fails, hangs or prints look-alike lines, and a `git` on the box that can hang, as a stalled connection would, to test the time limits. The agent runs through the real `box-agent` program, started by a fake `sudo` that allows only it, resets the environment and gives it a home of its own. The fake cannot change the user, so it notes `stop` rather than run it. No test calls GitHub.
