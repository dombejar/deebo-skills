# deebo-skills

Dom Bejar's personal agent skills, as a git-tracked plugin you can install in Cursor, Claude Code, and (when the product supports it) Grok Bot. Skills live in this repo, not as one-off files on a single PC.

pstack and Matt Pocock skills are **not** copied here. Install those from their own plugins.

## Install

### Claude Code

```
/plugin marketplace add dombejar/deebo-skills
/plugin install deebo-skills@deebo-skills
```

Updates follow the plugin version in `.claude-plugin/plugin.json`. Bump that version when you want installed copies to pick up a release. Set the same version in `plugin.json` and `.cursor-plugin/plugin.json`.

### Cursor (public repo)

This repo is public. On a personal Cursor plan there is no team marketplace, so install from the GitHub URL:

```
/add-plugin deebo-skills@https://github.com/dombejar/deebo-skills
```

Or, in the Cursor agent CLI:

```
cursor-agent plugin marketplace add https://github.com/dombejar/deebo-skills
```

Then enable `deebo-skills` from the Customize / plugin UI, or with `/plugin` in the CLI.

A later listing on the official Cursor marketplace would go through [cursor.com/marketplace/publish](https://cursor.com/marketplace/publish) (public open-source repo plus review). That is optional and not required to install from this URL.

### Grok Bot

Grok Bot can load third-party skill plugins, but there is no documented, supported command yet for adding a GitHub plugin to a bot the way Claude Code and Cursor do. Treat Grok Bot install as TBD until that path is published.

## What is in the plugin

| Skill | Class | Notes |
|---|---|---|
| `box` | B — portable | Rents a Vultr box for one job, runs a command or an agent on it, deletes it. `job.py` has an agent on a box do a job on a GitHub repo and open a pull request. `sweep.py` deletes any box past its time limit, on a schedule. Needs `vultr-cli`, OpenSSH, and `VULTR_API_KEY` in the environment; `job.py` also needs `CLAUDE_CODE_OAUTH_TOKEN` and `GITHUB_TOKEN_BOX` |
| `drawing-set` | B — portable | Turns a spec or plan into a systems-engineering drawing set page. `drawing.py` draws the sheets, `example/example.py` is a whole set to copy, `look.py` screenshots it at desktop, phone and dark. `look.py` needs Playwright for Python |
| `magician-catalog` | A — prose | Builder briefing and merge-receipt catalog |
| `magician-mistakes-playbook` | A — prose | One-line rules, each with its check, from past coordinate and review misses (write-ups in `HISTORY.md`) |
| `content-intake` | B — portable | Scripts live in the skill folder. Hermes linking is optional (`HERMES_HOME` / `HERMES_ROOT`) |
| `walkthrough` | B — portable | Runners in the skill folder. Chart/map fixtures via `--chart` / `--map` / `$CHARTS_HOME` or `$HQ_ROOT/charts`. ElevenLabs key from `$ELEVENLABS_API_KEY` only |
| `local-gpu-audio-transcription` | B — portable | Uses `$TRANSCRIBE_RUNNER` and `$TRANSCRIBE_PY`; no hardcoded machine path |
| `claude-accounts` | C — live profiles | Vendored checkers; profiles stay in `$HQ_ROOT/accounts` and `$HQ_ROOT/machines` |
| `coordinate` | C — live state | Vendored scripts in this folder (`$C`). Run state, `decisions.md`, and house charts stay in an HQ checkout (`$HQ_ROOT`) |
| `draft-chart` | C — live charts | Vendored `check.py` and `FORMAT.md`. Charts live in `$CHARTS_HOME` or `$HQ_ROOT/charts` |
| `ui-ux-rules` | A — prose | House UI and UX rules a builder reads before it makes or changes a screen. Written from the Rule and Person lines of `ui-ux/lines.jsonl` by `rules.py`, whose lint fails when the two disagree |
| `verify-model` | C — live models | Vendored `verify.py`. Models stay in `$CHARTS_HOME` or `$HQ_ROOT/charts` |

## Target trees and environment

Several skills need a live **HQ checkout** (rulings, profiles, charts, run state) that this plugin does not ship. `$HQ_ROOT` must be an HQ checkout: a tree with a `charts/` folder, and usually `accounts/`, `machines/`, and `decisions.md`. It is not this plugin repo.

Scripts that locate those files resolve in this order:

1. `$CHARTS_HOME` — the charts folder itself (chart files, `registry.json`, and `charts/check.py`; the folder need not be named `charts`)
2. `$HQ_ROOT/charts` (and `$HQ_ROOT/accounts`, `$HQ_ROOT/machines`, `$HQ_ROOT/decisions.md` for those files). `$TARGET_ROOT` is accepted as an alias of `$HQ_ROOT`.
3. A walk up from the current working directory to a folder that looks like an HQ checkout
4. A clear error that names `HQ_ROOT`

They never walk up from the skill script's own path (which, in a plugin install, is the plugin cache, not HQ).

After that HQ lookup, `charts/check.py` and `machines/check.py` may also fall back to the copies vendored in this plugin, so a skill can still load the checker when the checkout has the data files but not those scripts. `page.house_chart()` falls back to a `ticket.chart.json` beside `page.py`, as a last resort for a builder on another machine. `chartline.py`, `friction.py`, and walkthrough `driver.py` fall back to the vendored `draft-chart/check.py`. `friction.py` does not error when no HQ checkout is found: the weekly report still prints, and the charts section ends with `registry not read`.

- `$HQ_ROOT` — an HQ checkout
- `$CHARTS_HOME` — folder of `*.chart.json` and TLA models, when it is not `$HQ_ROOT/charts`
- `$ELEVENLABS_API_KEY` — optional, for walkthrough voice; never committed
- `$TRANSCRIBE_RUNNER` / `$TRANSCRIBE_PY` — local GPU transcription runner and script
- `$HERMES_HOME` or `$HERMES_ROOT` — optional Hermes install for content-intake linking
- `$BOX_SETUP` — optional directory of Claude launchers on a managed box
- `$CLAUDE_CONFIG_DIR` — selects which Claude Code account a session uses
- `$VULTR_API_KEY` — for `box`; read by `vultr-cli` from the environment, never committed
- `$CLAUDE_CODE_OAUTH_TOKEN` — for `box agent` and `box`'s `job.py`; passed to the box on SSH's input, never committed
- `$GITHUB_TOKEN_BOX` — for `box`'s `job.py`: a fine-grained GitHub token for the repos a box job may work on; passed to the box on SSH's input, never committed
- `$BOX_SWEEP_NOTIFY_URL` (and optional `$BOX_SWEEP_NOTIFY_TOKEN`) — where the box sweep tells Dom of a delete or a failure; never committed

## Layout

```
.cursor-plugin/plugin.json
.cursor-plugin/marketplace.json
.claude-plugin/plugin.json
.claude-plugin/marketplace.json
plugin.json
skills/<name>/SKILL.md
skills/<name>/...          # that skill's scripts and references
scripts/selfcheck.py
tests/
```

## Check the tree

No CI is required. From the repo root:

```
python -I scripts/selfcheck.py
python -m pytest -q
```

`selfcheck.py` also scans the tree for secrets and for names that must not appear in this public repo.

## License

MIT
