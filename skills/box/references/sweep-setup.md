# Setting up the box sweep on hq-bot

How the sweep runs, and why, is in the `box` skill's `SKILL.md`, "The sweep". This file holds the one-time install on `hq-bot` (done for HQ #213), how to update or stop it, and why no Vultr login can keep a box's caller off the other servers. Paths below are from a deebo-skills checkout.

## Install

As root on `hq-bot`:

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

## Update or stop

To update, copy the two files again. To stop it, `systemctl disable --now box-sweep.timer`.

## A login that cannot touch the other servers

Vultr has none that fits (checked against Vultr's docs, 2026-12-08). Its older sub-users get account-wide permissions ("Manage Servers", "Deploy New Servers"): a sub-user that may delete a box may delete every server. Its newer IAM can scope a policy to resource UUIDs, or `*`, and to nothing else: no tags, no conditions. A box's UUID does not exist until it is made, so no policy can say "only boxes". The nearest is a user allowed `compute.instance.*` on `*` with a Deny on each live server's UUID, which Vultr's docs do not say wins over the Allow, and which must be updated by hand for every new live server. A wall that holds is a second Vultr account for boxes only. Until then the mark is the guard.
