# Model card

Checked: 2026-12-10

In HQ the routing table in `BUILD-RULES.md` sets each pick. The `Effort:` lines below are Anthropic's guidance: read them when the table is changed.

The coordinator reads this card at the start of every run (SKILL.md section 1). There is one block for each model the coordinator may use. Each block gives the model's id, its alias for `--model`, its price, what it is strong at, what to keep off it, the effort to start at, and how to brief it. Every fact comes from Anthropic's own material, never from memory. Each block names its sources. A fact that no source gave is left out, and the block's `Not found:` line names it.

How to refresh: an HQ ticket. Load the `claude-api` skill with the Skill tool, and read its Current Models table, its Thinking & Effort table and `shared/model-migration.md`. Check prices and ids on the live pages that `shared/live-sources.md` lists. Then bump every `Checked:` date you checked. `run.py models` adds a line to the Tower when this card is over 30 days old, or when it has no block for an id in the Current Models table (STATE.md).

Sources, short names used below:

- SKILL: the `claude-api` skill's `SKILL.md`, as bundled with Claude Code 2.1.322 (its Current Models table says "cached: 2026-11-03").
- 2026-12-10 check (HQ #232): the four block ids and the prices table below were compared with SKILL's Current Models table, as bundled with Claude Code 2.1.341 (still "cached: 2026-11-03"). They match. The live pages were not fetched, and the block text was not re-read, so each block keeps its own `Checked:` date.
- MIGRATION: that skill's `shared/model-migration.md`.
- MODELS-PAGE: https://platform.claude.com/docs/en/about-claude/models/overview.md (fetched 2026-11-11).
- PRICING-PAGE: https://platform.claude.com/docs/en/about-claude/pricing.md (fetched 2026-11-11).
- CODE-PAGE: https://code.claude.com/docs/en/model-config (fetched 2026-11-11). It gives the `--model` aliases.

Prices side by side, in US dollars per million tokens (input / output):

| Model | Input | Output | Cache read | Against the step below (worked out from the prices) |
|---|---|---|---|---|
| Haiku 5.5 | $0.10 (prompts up to 100K tokens); $0.50 (over 100K) | $0.50; $2.50 | $0.01; $0.05 | lowest step |
| Sonnet 5.5 | $2 | $10 | $0.10 | 20 times Haiku (short prompts) |
| Opus 5.5 | $4 | $20 | $0.20 | 2 times Sonnet |
| Fable 5.2 | $8 | $40 | $0.20 | 2 times Opus |

These are API list prices: Anthropic's first-party API rates, from SKILL's Current Models table and PRICING-PAGE (the two agree). HQ's builders run on a Claude subscription. How a subscription weighs each model against its usage limit was not checked. Do not read these prices as a subscription's cost. Cost is judged per finished ticket, not per token (SKILL, Thinking & Effort, "Choosing an effort level").

## Claude Haiku 5.5

- Id: `claude-haiku-5-5`. Alias for `--model`: `haiku`. On the Anthropic API, `haiku` resolves to Haiku 5.5. On other providers it resolves to Haiku 4.5 (CODE-PAGE).
- Price: $0.10 / $0.50 for prompts up to 100K tokens; $0.50 / $2.50 above that. A prompt over 100K tokens pays the higher price for the whole request, cache reads included (PRICING-PAGE, "Long context pricing").
- Strong at: high-volume, latency-sensitive work: classification, routing, extraction, and sub-agent tasks. Much better than Haiku 4.5 at following instructions and at running as a sub-agent (MIGRATION, "Migrating to Claude Haiku 5.5").
- Keep off it: `xhigh` and `max`, unless a measured gain justifies the cost; compare with Sonnet 5.5 first. At `low` in a long agent prompt, it may skip a search, stop early, or skip a check. At `low` and `medium`, it may report a code change as done without running a check. Refusals have no server-side fallback (MIGRATION, Haiku 5.5: "Choosing an effort level", "Behavioral shifts", "Safeguards").
- Effort: the API default is `medium`. `low`: chat, short tool tasks, simple high-volume requests. `medium`: start here for most work, agentic coding included. `high`: knowledge work, longer agent tasks, strict instruction following. `xhigh` and `max` need Dom's word in HQ (MIGRATION, Haiku 5.5, "Choosing an effort level"; SKILL, Thinking & Effort table).
- How to brief it: give today's date when it has a search tool, and name which facts to search for. For a long agent task, say to keep working until everything asked for is done and checked, then stop and report. For code, say to run a real check (tests, type-check or build) before it reports done. Put mid-task input in a user turn, never inside a tool result (MIGRATION, Haiku 5.5, "Behavioral shifts").
- Not found: the alias on a subscription login is not named in CODE-PAGE's provider table (it names "Anthropic API").
- Source: SKILL (Current Models table; Thinking & Effort table; "Claude Haiku 5.5"); MIGRATION ("Migrating to Claude Haiku 5.5"); MODELS-PAGE; PRICING-PAGE; CODE-PAGE.
- Checked: 2026-11-11

## Claude Sonnet 5.5

- Id: `claude-sonnet-5-5`. Alias for `--model`: `sonnet`. On the Anthropic API, `sonnet` resolves to Sonnet 5.5. On Claude Platform on AWS it resolves to Sonnet 4.6, and on Bedrock, Google Cloud and Foundry to Sonnet 4.5 (CODE-PAGE).
- Price: $2 / $10; cache reads $0.10 (SKILL, Current Models table; PRICING-PAGE).
- Strong at: speed and capability for everyday coding and agent work. Strongest on multistep agentic coding in a real repository; uses connected tools more reliably. Finishes agentic coding work in far fewer requests than Sonnet 5 (MIGRATION, "Migrating to Claude Sonnet 5.5": intro, "Choosing an effort level", "Behavioral shifts").
- Keep off it: the hardest long-horizon work: "an Opus model is the better choice" (MIGRATION, Sonnet 5.5, intro). At `low` on long agentic tasks, it is more likely to stop and check in before it finishes, or to skip verifying a change (MIGRATION, Sonnet 5.5, "Choosing an effort level").
- Effort: the API default is `high`, but the levels are recalibrated from Sonnet 5, so set effort every time. Start at `medium` for agentic coding and multistep tool use. Use `low` for chat, content, classification, extraction and search. `xhigh` and `max` only with a measured gain, and in HQ only with Dom's word (MIGRATION, Sonnet 5.5, "Choosing an effort level").
- How to brief it: remove old workarounds such as "do not be lazy". Remove lines that discourage tools ("minimize tool calls"); it follows them literally. If it runs at `low`, add the line that tells it to run a real check (tests, type-check or build) before it reports done. Put mid-task input in a user turn, never inside a tool result; it can read that as a prompt injection (MIGRATION, Sonnet 5.5, "Behavioral shifts").
- Not found: the alias on a subscription login is not named in CODE-PAGE's provider table (it names "Anthropic API").
- Source: SKILL (Current Models table; Thinking & Effort table; "Claude Sonnet 5.5"); MIGRATION ("Migrating to Claude Sonnet 5.5"); MODELS-PAGE; PRICING-PAGE; CODE-PAGE.
- Checked: 2026-11-11

## Claude Opus 5.5

- Id: `claude-opus-5-5`. Alias for `--model`: `opus` (also `best`). `opus` resolves to Opus 5.5 on the Anthropic API, Claude Platform on AWS, Bedrock and Google Cloud, and to Opus 4.6 on Foundry (CODE-PAGE).
- Price: $4 / $20; cache reads $0.20 (SKILL, Current Models table; PRICING-PAGE).
- Strong at: long-running agentic coding and knowledge work. Carrying a change through a large repository until its tests pass. Code review: it catches more bugs with fewer false alarms. Explains its changes in plain language. Less likely to state a figure the inputs do not support. Reads charts, diagrams and screenshots accurately (MIGRATION, "Migrating to Claude Opus 5.5", "Capability improvements"). It is the default model for most workloads (MODELS-PAGE).
- Keep off it: work where evals on Opus at higher effort still fall short; that is when to move to Fable 5.2 (MODELS-PAGE; MIGRATION, Fable 5.2 intro). Requests its classifier treats as dual-use biology are declined (MIGRATION, Opus 5.5, "Safeguards").
- Effort: the API default is `medium`, one level below Opus 5. Start at `medium` and test the levels next to it. At `medium` it matched or beat Opus 5 at `high` on multistep coding, in about half the tokens. Keep `xhigh` and `max` for a measured gain; turns run longer there. In HQ they need Dom's word (MIGRATION, Opus 5.5, "Choosing an effort level", "Capability improvements").
- How to brief it: to get less thinking, lower the effort before you add "think less" lines. Re-test the verbosity, over-verification and scope instructions written for Opus 5 before you keep them. For screen work, name the exact styles to avoid; a general "avoid a generic look" only swaps one default for another (MIGRATION, Opus 5.5, "Choosing an effort level", "Behavioral shifts").
- Not found: no source says how a brief should differ for an unattended builder beyond these lines.
- Source: SKILL (Current Models table; Thinking & Effort table; "Claude Opus 5.5"); MIGRATION ("Migrating to Claude Opus 5.5"); MODELS-PAGE; PRICING-PAGE; CODE-PAGE.
- Checked: 2026-11-11

## Claude Fable 5.2

- Id: `claude-fable-5-2`. Alias for `--model`: `fable`. It resolves to Fable 5.2, except in Claude apps gateway sessions, where it resolves to Fable 5, unless `ANTHROPIC_DEFAULT_FABLE_MODEL` is set (CODE-PAGE).
- Price: $8 / $40; cache reads $0.20 (SKILL, Current Models table; PRICING-PAGE). Twice Opus 5.5.
- Strong at: the most demanding reasoning and long-horizon agentic work; Anthropic's most capable widely released model. Early testers had good results with it as the planner and orchestrator for other models (SKILL, "Claude Fable 5.2"; MIGRATION, "Migrating to Claude Fable 5.2", "Behavioral shifts").
- Keep off it: most workloads; Opus 5.5 stays the default. Use Fable when evals on Opus at higher effort still fall short (MIGRATION, Fable 5.2 intro). Easy turns at `high` and above: it thinks before almost every reply, a greeting included (MIGRATION, Fable 5.2, "Choosing an effort level"). Subagents it starts can be a large part of a session's cost (MIGRATION, Fable 5.2, "Behavioral shifts").
- Effort: the API default is `high`; start there. `low`: well-specified tasks and fast subagents. `medium`: interactive coding and chat. `high`: hard coding, research, agentic work, long unattended runs; most of the gain arrives by `high`. `xhigh`: only the hardest long coding work, with a measured gain. `max`: to measure the ceiling. In HQ, `xhigh` and `max` need Dom's word. Effort barely changes reply length; set length in the prompt (MIGRATION, Fable 5.2, "Choosing an effort level"; SKILL, Thinking & Effort, "Effort").
- How to brief it: prompts written for earlier models are often too prescriptive and lower its output quality (SKILL, "Claude Fable 5.2"). Remove lines that tell it to think less; lower the effort instead. For long work at `low` or `medium`, add the "Finishing work" text. Say what is approved, by exact action. Say who owns the code if it should restructure; leave that out where the code must change as little as possible. Remove notes and cautions that no longer hold, and write the exception into a "never" rule. Hard style rules ("one instruction per sentence, in 20 words or fewer") make its prose choppy; remove those no longer needed. For the final report, add the "Communicating clearly" text (MIGRATION, Fable 5.2, "Behavioral shifts").
- Not found: the alias on a subscription login is not named in CODE-PAGE (it names only the Claude apps gateway as an exception). The Prompting Claude Fable 5.2 page in `shared/live-sources.md` was not read for this card.
- Source: SKILL (Current Models table; Thinking & Effort table; "Claude Fable 5.2"); MIGRATION ("Migrating to Claude Fable 5.2"); MODELS-PAGE; PRICING-PAGE; CODE-PAGE.
- Checked: 2026-11-11
