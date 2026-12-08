---
name: box
description: >-
  Rent a Vultr server for one job: one command rents it, runs a shell command or a headless Claude agent on it as a
  non-root user, prints the output, exits with the command's code, and deletes the server. Use when a session or
  script needs a clean throwaway Linux machine, or an agent run away from this machine. `sweep.py` deletes any box
  past its time limit, hourly on hq-bot, and tells Dom.
---
# Box

A **box** is a rented Vultr server that lives for one job and is then deleted. `$SKILL_DIR/box.py` does the whole loop in one command: rent, wait until SSH answers, run the command as the non-root user `box`, print its output, delete the box, and ask Vultr again to confirm it is gone.

```
python3 $SKILL_DIR/box.py run   --cmd "uname -a"
python3 $SKILL_DIR/box.py run   --cmd 'curl -s -H "Authorization: Bearer $API_TOKEN" https://example.test' --secret API_TOKEN
python3 $SKILL_DIR/box.py agent --prompt "Use Bash to print the kernel name, then say it in one line."
```

`agent` installs Claude Code on the box with its official install script and runs `claude -p <prompt> --allowedTools Bash`, with its input closed. It needs `CLAUDE_CODE_OAUTH_TOKEN` in the environment, and passes it to the box as a secret.

Options for both: `--secret NAME` (repeat it), `--region` (default `lax`), `--plan` (default `vc2-2c-4gb`), `--os` (default `2284`, Ubuntu 24.04), `--timeout` (seconds the command may run, default 1800), `--up-timeout` (seconds to rent the box and reach SSH, default 900), `--limit` (minutes the sweep lets this box live; see The sweep).

The command's output goes to stdout. The box's own messages go to stderr, each starting `box:`, with the time each step took.

## What it needs

- `vultr-cli` (3.4.0 was tested), `ssh` and `ssh-keygen` (OpenSSH) on the path, and Python 3.
- `VULTR_API_KEY` in the environment. `vultr-cli` reads it from there, so it is never on a command line.
- For `agent`: `CLAUDE_CODE_OAUTH_TOKEN` in the environment.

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

## Exit codes

The command's own exit code, or:

| Code | Meaning |
|---|---|
| 2 | A tool, key or secret is missing. Nothing was rented. |
| 1 | A Vultr error. The box was deleted. |
| 124 | A step timed out. The box was deleted. |
| 130 | Interrupted. The box was deleted. |
| 97 | The command would have run as root, so it did not run. |
| 90 | The box could not be confirmed gone. This beats every other code. |

The command's own code shares these numbers. A command that itself exits 1, 2, 90, 97, 124 or 130 looks like the box's code of that number, and `ssh` exits 255 when the connection drops mid-run. To tell them apart, read the `box:` lines on stderr. `timed out`, `interrupted`, `failed` or `BOX NOT CONFIRMED GONE` mean the code is the box's. `command exited <n>` means the code came back over SSH: the command's own, unless a line says `refusing to run the command as root` (97) or an `ssh:` line says the connection dropped (255).

## Traps

- Claude Code refuses to skip its permission prompts as root. That is one reason the command runs as `box`.
- An agent whose input is open reads the rest of the script. `box.py` closes the command's input.
- The box waits for its first-boot setup (cloud-init) to end before the command starts.
- A known-hosts setting of `nul` makes Git's ssh write a file named `nul` in the working folder. `box.py` uses `/dev/null`.
- The user `box` has no sudo. A job that needs packages installed as root does not fit yet.

## Tests

`python3 -m pytest $SKILL_DIR/tests -q`. The tests play Vultr with a fake account behind `Vultr.runner`, and the box with a local bash. No test rents a real box, calls Vultr or sends a notice.
