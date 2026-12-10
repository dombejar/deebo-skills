# The coordinator's starting size (HQ #87)

The handover limit is half the running model's context window (Dom, 2026-12-01: "switch that 250k limit to 50% of the context window"; HQ #71, HQ PR 149). `run.py size` prints `limit=`, `model=` and `window=` from the table in `run.py`. That supersedes the old fixed limit. The measurements below were taken while the limit was a fixed 250,000, so their "room" figures are under that old number. #97 is not this change. Made-up data only. No health records were read.

The start steps in `SKILL.md` use the 2026-11-29 table. The 2026-11-28 table is kept below it.

`context=` is the number `run.py size` prints. It is the last assistant message's `input_tokens` + `cache_creation_input_tokens` + `cache_read_input_tokens` + `output_tokens`.

## Measured on 2026-11-29 with `run.py size`

Dom's PC, Claude Code 2.1.332, account `claude-me` (personal; `auth status` said `subscriptionType` pro). Model `claude-opus-5-5` (`--model opus --effort high`), 1M window, `--no-chrome`. HQ at `2138cca`. Each session was a fresh `claude-me -p` in the HQ checkout, one word `ok`, no tools on the first-call rows. Then, at once, `py -3.12 -I skills/coordinate/run.py size --worktree` of that checkout. The newest transcript was that session.

| Setup | `run.py size` | Session |
|---|---|---|
| Connectors on: the account's claude.ai connectors (13 connected, 660 MCP tool names, 83 skills) | `context=68629 total=68629 fresh=48606` | `74d29a5b-11d6-4d05-9aa3-43013f49960d` |
| No connectors: `--strict-mcp-config --mcp-config skills/coordinate/coordinator-mcp.json` (0 MCP tool names, 83 skills) | `context=34565 total=34565 fresh=19542` | `150f5407-afab-45cc-ab70-a203b6e38308` |
| Connectors on, after the four start reads | `context=115607 total=275513 fresh=95850` | `92051883-633a-4ae4-8289-a874e65e7af5` |
| No connectors, after the four start reads | `context=81543 total=173321 fresh=66964` | `e16b1ecb-9a8d-4d8f-9889-962b5264e52b` |

The four reads are `SKILL.md`, `STATE.md`, `MODELS.md` and `BUILD-RULES-template.md` (123,902 bytes). Each of those two sessions used Read on those four files and on no other file. `context=` is the window after the reads. `total=` counts every turn, so it is larger.

The connector list at the start, from `claude-me mcp list`. Connected: Claude Docs, Firecrawl, Gmail, Google Calendar, Google Docs, Google Drive, Google Sheets, Google Slides, Higgsfield, Netlify, Supabase, Vercel, Wispr Flow. Listed and needing authentication, so not connected: a private team connector, Cloudflare Developer Platform, Microsoft 365. Tool-name counts in the connectors-on session's deferred list: Vercel 290, Higgsfield 204, Supabase 35, Gmail 31, Wispr Flow 20, Firecrawl 19, Google Drive 15, Netlify 14, Google Calendar 9, Google Sheets 9, Claude Docs 8, Google Slides 4, Google Docs 2.

| | Connectors on | No connectors | Difference |
|---|---|---|---|
| First call, `context=` | 68,629 | 34,565 | 34,064 |
| After the four reads, `context=` | 115,607 | 81,543 | 34,064 |
| The reads themselves | 46,978 | 46,978 | 0 |

Room under the old fixed 250,000 after the four reads: 134,393 with the connectors, 168,457 with none. The 11/17 client-project window in #71 was `context=178467`, which left 71,533.

The smallest set that still runs a run is no connector, from a terminal. The coordinator's work there is `gh`, `git`, `python $C/...` and built-in tools. None of the 13 connected connectors is one of those. A fresh session with the empty config (0 MCP tool names, session `e63f9eaa-4efa-4a94-b6ef-5184b5fa55a7`) ran `run.py progress`, `run.py check --session Measure87` and `run.py size` on a made-up run. All three exited 0. The state file gained `progress.base_done` and `run.checked`, and `coordinator.txt` read `Measure87`. There is no Artifact tool in that session, so the Tower stays `page.html`.

In the app the Tower's publish step uses `claude-artifacts`. That connector was not in `claude-me mcp list`. An app window with only that connector on was not measured on 2026-11-29. The 2026-11-28 estimate of that window is in the earlier table, and it is an estimate.

The connectors-on first call reported `total_cost_usd` 0.3928926. That equals 48,600 one-hour cache-write tokens at $8.00 per million, plus 20,023 cache-read tokens at $0.20 per million, plus 4 output tokens and 2 input tokens at the list rates. The same rates as the 2026-11-28 table. A turn at 250,000 is $0.050 on a cache hit and $2.00 when the one-hour cache is written again. At 500,000 those are $0.100 and $4.00. At 600,000 they are $0.120 and $4.80. No quality difference was measured. The limit stayed a fixed 250,000 until Dom's ruling on 2026-12-01 (HQ #71). Half of the 1M window is 500,000. The cost of that window is in the table below.

## Earlier measurement (2026-11-28)

Measured on Dom's PC on 2026-11-28 with Claude Code 2.1.332, Opus (`claude-opus-5-5`, 1M window) and HQ at `f044e8b`. It takes #71 forward: what fills the start of a coordinator window, what the smallest set of connectors is, and the numbers Dom used to rule on the old fixed limit.

The first-call numbers in this earlier section are the first model call's input: `input_tokens` + `cache_creation_input_tokens` + `cache_read_input_tokens`. They were read from `claude -p` JSON, not from `run.py size`. The "after the four reads" rows were `run.py size`.

## 1. Measured: connectors and skills (exact)

A headless run, `claude -p "Reply with the single word ok." --output-format json`, from an HQ checkout. Each row is one call; the default row ran twice with the same number.

| Setup | First call | Change |
|---|---|---|
| Default: 22 claude.ai connectors listed (4 connected, 90 tool names), 98 skills | 42,651 | none |
| No connectors: `--strict-mcp-config` with `coordinator-mcp.json` (no servers) | 36,596 | -6,055 (-14.2%) |
| No skills: `--disable-slash-commands` | 38,115 | -4,536 (-10.6%) |

`ENABLE_CLAUDEAI_MCP_SERVERS=false` gives the same 36,596 as the empty config. The no-skills flag did not combine with the strict flag in one command, so the two savings are not added.

The same start steps, measured with `run.py size` after reading `SKILL.md`, `STATE.md`, `MODELS.md` and `BUILD-RULES-template.md` (102,190 bytes):

| Setup | After the four reads | Reads cost |
|---|---|---|
| Default | 81,498 | 38,847 |
| No connectors | 75,443 | 38,847 |

`SKILL.md` alone is 51,348 bytes, about 19,000 tokens. A stand-in coordinator ran `run.py progress`, `run.py check --session` and `run.py size` with no connectors (`mcp tools 0`) and every command passed. So the scripts need no connector.

## 2. From Dom's own windows (first call exact, split estimated)

The first reply of each session in the PC's transcripts, for sessions opened in HQ and its workspaces (no health folder).

| Kind of session | First call |
|---|---|
| Builders from `start-builder.ps1`, 11/24 (headless, 6 sessions) | 42,916 to 43,062 |
| Windows opened in HQ in the app, 11/4 to 11/11 | 41,601 to 86,317 |
| Windows opened in HQ in the app, 11/18 to 11/25 | 94,184 to 122,148 |
| client-project coordinator windows, 11/18 to 11/19 (5 sessions) | 117,961 to 130,326 |

The app adds its own tool servers to every window, and Dom's account connectors on top. The 178,467 in #71 is this first call (about 118,000 to 130,000) plus the four start reads (about 38,800) plus the run's own files.

Where the 118,018 of one client-project coordinator window went. The window's own request record gives the sizes in characters. At 0.385 tokens per character the parts add up to 116,300, within 1.5% of the real 118,018, so the split is good to about that.

| Part | Tokens | Share |
|---|---|---|
| System prompt | 12,200 | 10% |
| Built-in tools | 22,300 | 19% |
| Skill list | 11,700 | 10% |
| CLAUDE.md files, hook text, agent list | 7,700 | 7% |
| Connectors and app tool servers | 62,400 | 53% |

The connectors, largest first: Firecrawl 13,300; `claude-artifacts` 10,000; Claude browser 8,600; Vercel 7,100; a server the app names only by id (`18c7c101`) 7,000; the app's own `ccd_*` servers, `visualize` and `terminal` together about 7,700; computer-use 2,300; Claude Docs 1,600; Supabase 1,300; and about 3,700 across Gmail, Meetings, Netlify, Drive, Sheets, Calendar, Slides, Docs and Chrome.

## 3. The smallest set that still runs a run

The coordinator uses `gh`, `git`, `python $C/...` and built-in tools (`Monitor`, `ListAgents`, `SendMessage`, `Skill`). The one connector it uses is `claude-artifacts`, for the Artifact tool that publishes the Tower. The app's own `ccd_*`, `visualize` and `terminal` servers cannot be turned off.

- **From a terminal:** no connector at all. Start with `claude --strict-mcp-config --mcp-config skills/coordinate/coordinator-mcp.json`. There is no Artifact tool, so the Tower stays `page.html` and Dom gets its path. This is the measured 36,596.
- **In the app:** keep `claude-artifacts` and turn the rest off with `/mcp` before the first message. The client-project window above falls from about 118,000 to about 73,400 (62,400 less the 44,600 of removable connectors). This is an estimate from the transcript split, not a measured run: I could not drive the app's connector list from here.

## 4. What the limit leaves for the run

| Start | Size after the start reads | Room under the old fixed 250k |
|---|---|---|
| client-project 11/17 as it was | 178,467 (Dom's number) | 71,533 |
| Terminal, no connectors (measured) | 75,443 | 174,557 |
| App, only `claude-artifacts` (estimate) | about 112,200 | about 137,800 (1.9 times the old room) |

Under the half-window limit on Opus 5.5 (500,000), each row has 250,000 more room: 321,533, 424,557 and about 387,800.

## 5. The numbers for the limit (#71, option 2)

The CLI prices each call at list rates, so these come from the `costUSD` of the runs above. The difference between the default and the no-connector call is 6,055 cached tokens for $0.001211, which is $0.20 per million cached tokens read. A fresh write of the window (one-hour cache) cost $8.00 per million tokens in the same runs.

| Window | One turn, cache hit | Window rewritten after the cache lapses (idle over 1 hour) |
|---|---|---|
| 120,000 | $0.024 | $0.96 |
| 250,000 (the fixed limit on 2026-11-28) | $0.050 | $2.00 |
| 500,000 (half of the 1M window, the limit on Opus 5.5 from 2026-12-01) | $0.100 | $4.00 |
| 600,000 | $0.120 | $4.80 |

Every turn pays the read, so a window that grows from the start to the limit averages about half-way. The rewrite is paid once each time the coordinator sits idle for over an hour (an overnight wait on builders) and then wakes. I measured no quality difference between window sizes: the only evidence is the 11/11 run that reached 351,360 and the 11/17 note that the old fixed limit left 70k. That part of the ruling is Dom's judgment, not a measurement. Dom ruled on 2026-12-01: the limit is half the running model's window.

## 6. What changed because of this

- On 2026-11-28, `SKILL.md` section 1 gained a "Start lean" step from the set in this section. The start steps now use the 2026-11-29 table at the top.
- `SKILL.md` section 2 says the coordinator keeps summaries in the main window, not full report files, and section 10's take-over reads reports through `run.py digest`.
- On the 11/17 and 11/27 client-project runs, `run.py digest` showed 6,573 bytes of 86,219 (11/27, 17 reports) and 8,609 of 77,967 (11/17, 15 reports), with every Severe and Needs Dom item in view. The other 79,646 and 69,358 bytes stayed out of the window, about 20,000 tokens each run.


