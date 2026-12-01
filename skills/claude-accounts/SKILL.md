---
name: claude-accounts
description: >-
  Use before starting, checking, or choosing a Claude Code account for work
  on a workstation or a managed box.
---
# Claude accounts

Account identity lives in profile files under `$HQ_ROOT/accounts/` (or `$TARGET_ROOT/accounts/` if that is where the operator keeps them). Read the profile before you work on an account, and follow its `Data:` line. This plugin does not ship those profiles.

The checker in this skill folder can verify a live session against a named profile without printing tokens:

```
python -I $SKILL_DIR/check.py live <profile> --root "$HQ_ROOT/accounts"
python -I $SKILL_DIR/check.py signin
```

- Exit 0 means pass, 1 means a block failed, 2 means an unknown name.
- Never trust bare `auth status`. It prints a cached name that another account's process can overwrite.
- `signin` reads the stored sign-in tier with no token, using `CLAUDE_CONFIG_DIR` or `~/.claude`.
- Add `--record` only from a session that just ran the check, and only when the operator wants a record written under the target tree.

A machine-profile checker is vendored next to it at `$SKILL_DIR/machines/check.py`. Machine profiles stay in `$HQ_ROOT/machines/` and are not shipped here.

## How an account is chosen

The launcher sets the config folder, and the folder is the account. Typical layout (override with `CLAUDE_CONFIG_DIR`):

- A personal account often uses a dedicated config directory such as `~/.claude-personal` on a PC, or `~/.claude-me` on a managed box.
- Other team accounts each have their own config directory. Set the path with the launcher or `CLAUDE_CONFIG_DIR`; do not hardcode machine-specific paths.

## A managed box

- Launchers, when present, live under a setup directory the operator names (for example `$BOX_SETUP/launchers/<account>`). Each one should set `CLAUDE_CONFIG_DIR` and run the local Claude Code install.
- Never run a client-restricted account, or that client's data, on a shared box or in the cloud. Follow the profile's `Data:` line.
- Always pass a model and an effort, such as `--model opus --effort medium`.

PHI, census, and member data never enter a Claude session on any account.
