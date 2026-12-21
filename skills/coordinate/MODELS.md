# Model card

Checked: 2026-12-21

In HQ the routing table in `BUILD-RULES.md` sets each pick. The `Effort:` lines below are Anthropic's guidance: read them when the table is changed.

The coordinator reads this card at the start of every run (SKILL.md section 1). There is one block for each model the coordinator may use. Each block gives the model's id, its alias for `--model`, its price, what it is strong at, what to keep off it, the effort to start at, and how to brief it. Every fact comes from Anthropic's own material, never from memory. Each block names its sources. A fact that no source gave is left out, and the block's `Not found:` line names it.

How to refresh: an HQ ticket. Load the `claude-api` skill with the Skill tool, and read its Current Models table, its Thinking & Effort table and `shared/model-migration.md`. Check prices and ids on the live pages that `shared/live-sources.md` lists. Then bump every `Checked:` date you checked. `run.py models` adds a line to the Tower when this card is over 30 days old, or when it has no block for an id in the Current Models table (STATE.md).

Sources, short names used below:

- SKILL: the `claude-api` skill's `SKILL.md`, as bundled with Claude Code 2.1.354 (its Current Models table says "cached: 2026-12-10").
- MIGRATION: that skill's `shared/model-migration.md`.
- MODELS-PAGE: https://platform.claude.com/docs/en/about-claude/models/overview.md (fetched 2026-12-21).
- PRICING-PAGE: https://platform.claude.com/docs/en/about-claude/pricing.md (fetched 2026-12-21).
- CODE-PAGE: https://code.claude.com/docs/en/model-config (fetched 2026-12-21). It gives the `--model` aliases.
- 2026-12-21 check: Opus 5.6 and Sonnet 5.6 came out, and their blocks replace the 5.5 blocks. For Haiku 5.5 and Fable 5.2, only the id, alias, price and default effort were checked again. The rest of those two blocks was read on 2026-11-11.

Claude Code must be 2.1.354 or later for Opus 5.6 and Sonnet 5.6 (CODE-PAGE).

Prices side by side, in US dollars per million tokens (input / output):

| Model | Input | Output | Cache read | Against the step below (worked out from the prices) |
|---|---|---|---|---|
| Haiku 5.5 | $0.10 (prompts up to 100K tokens); $0.50 (over 100K) | $0.50; $2.50 | $0.01; $0.05 | lowest step |
| Sonnet 5.6 | $2 | $10 | $0.10 | 20 times Haiku (short prompts) |
| Opus 5.6 | $4 | $20 | $0.20 | 2 times Sonnet |
| Fable 5.2 | $8 | $40 | $0.20 | 2 times Opus |

These are API list prices: Anthropic's first-party API rates, from PRICING-PAGE. HQ's builders run on a Claude subscription. How a subscription weighs each model against its usage limit was not checked. Do not read these prices as a subscription's cost. Cost is judged per finished ticket, not per token (SKILL, Thinking & Effort, "Choosing an effort level").

## Claude Haiku 5.5

- Id: `claude-haiku-5-5`. Alias for `--model`: `haiku`. On the Anthropic API, `haiku` resolves to Haiku 5.5. On other providers it resolves to Haiku 4.5 (CODE-PAGE).
- Price: $0.10 / $0.50 for prompts up to 100K tokens; $0.50 / $2.50 above that. A prompt over 100K tokens pays the higher price for the whole request, cache reads included (PRICING-PAGE, "Long context pricing").
- Strong at: high-volume, latency-sensitive work: classification, routing, extraction, and sub-agent tasks. Much better than Haiku 4.5 at following instructions and at running as a sub-agent (MIGRATION, "Migrating to Claude Haiku 5.5").
- Keep off it: `xhigh` and `max`, unless a measured gain justifies the cost; compare with Sonnet 5.6 first. At `low` in a long agent prompt, it may skip a search, stop early, or skip a check. At `low` and `medium`, it may report a code change as done without running a check. Refusals have no server-side fallback (MIGRATION, Haiku 5.5: "Choosing an effort level", "Behavioral shifts", "Safeguards").
- Effort: the API default is `medium`. `low`: chat, short tool tasks, simple high-volume requests. `medium`: start here for most work, agentic coding included. `high`: knowledge work, longer agent tasks, strict instruction following. `xhigh` and `max` need Dom's word in HQ (MIGRATION, Haiku 5.5, "Choosing an effort level"; SKILL, Thinking & Effort table).
- How to brief it: give today's date when it has a search tool, and name which facts to search for. For a long agent task, say to keep working until everything asked for is done and checked, then stop and report. For code, say to run a real check (tests, type-check or build) before it reports done. Put mid-task input in a user turn, never inside a tool result (MIGRATION, Haiku 5.5, "Behavioral shifts").
- Not found: the alias on a subscription login is not named in CODE-PAGE's provider table (it names "Anthropic API").
- Source: SKILL (Current Models table; Thinking & Effort table; "Claude Haiku 5.5"); MIGRATION ("Migrating to Claude Haiku 5.5"); MODELS-PAGE; PRICING-PAGE; CODE-PAGE.
- Checked: 2026-11-11

## Claude Sonnet 5.6

- Id: `claude-sonnet-5-6`. Alias for `--model`: `sonnet`. It resolves to Sonnet 5.6 on every provider CODE-PAGE lists. In the Claude apps gateway, the gateway sets it.
- Price: $2 / $10; cache reads $0.10 (PRICING-PAGE). The same as Sonnet 5.5.
- Strong at: speed and intelligence together, for well-scoped work: bug fixes, targeted code changes, data analysis, content, tool use (https://platform.claude.com/docs/en/models/sonnet-5-6/whats-new-sonnet-5-6, fetched 2026-12-21). It works more thoroughly than Sonnet 5.5.
- Keep off it: long web research at `max`; it can search until its context is full. Work that nobody has scoped: it can ask too many questions, make changes nobody asked for, or send messages nobody asked for (MIGRATION, "Migrating to Claude Sonnet 5.6", "Behavioral shifts").
- Effort: the API default is now `medium`; on Sonnet 5.5 it was `high`. Start at `medium` and set it every time. Lower levels use fewer tokens and check their work less. Try `high` and `xhigh` before `max`. In HQ, `xhigh` and `max` need Dom's word (MIGRATION, Sonnet 5.6, "Choosing an effort level").
- How to brief it: say to finish the whole task before it replies. If a detail is unclear, it picks the sensible option and says what it chose. Say to make the smallest change that fully does the task. For the report, ask for every change made, and anything that failed, was assumed or was not tested. Read formatting rules again before you keep them; it follows them very closely (MIGRATION, Sonnet 5.6, "Behavioral shifts").
- Not found: the alias on a subscription login is not named in CODE-PAGE's provider table (it names "Anthropic API").
- Source: SKILL (Current Models table); MIGRATION ("Migrating to Claude Sonnet 5.6"); MODELS-PAGE; PRICING-PAGE; CODE-PAGE.
- Checked: 2026-12-21

## Claude Opus 5.6

- Id: `claude-opus-5-6`. Alias for `--model`: `opus` (also `best`). It resolves to Opus 5.6 on every provider CODE-PAGE lists. In the Claude apps gateway, the gateway sets it.
- Price: $4 / $20; cache reads $0.20 (PRICING-PAGE). The same as Opus 5.5.
- Strong at: long-running agentic coding and knowledge work: coding agents that run for hours, large refactors, complex systems work, reading images, computer use (https://platform.claude.com/docs/en/models/opus-5-6/whats-new-opus-5-6, fetched 2026-12-21). It is the model to start with for most workloads (MODELS-PAGE).
- Keep off it: work where evals on Opus at higher effort still fall short; that is when to move to Fable 5.2 (MODELS-PAGE). Requests its classifiers decline: cyber, biology, breaking widely used cryptography, and some LLM development. The last one should not affect agentic coding (MIGRATION, "Migrating to Claude Opus 5.6", "Safeguards and fallback"). API use under zero data retention: it needs 30-day retention, which Opus 5.5 and Sonnet 5.6 do not (MIGRATION, Opus 5.6, intro).
- Effort: the API default is `medium`; start there. A level is not the same amount of thinking as on Opus 5.5, so an old Opus 5.5 result does not carry over. In HQ, `xhigh` and `max` need Dom's word (MIGRATION, Opus 5.6, "Choosing an effort level"). Claude Code saves effort for each model id, so a level saved for Opus 5.5 does not carry over either (CODE-PAGE).
- How to brief it: keep a brief that works on Opus 5.5, and change it only where you see a problem. It can treat another agent's warning as a rule and leave work unfinished, so mark what is a rule and what is only a note. It can spend longer on tests and builds; name the checks to run. It can start work before it states a plan; ask for the plan first when you need it. At `low` or `medium`, ask it to work a number out, not only to give it. It follows a blunt style rule such as "sacrifice grammar for concision" to the letter, and its writing gets much harder to read (MIGRATION, Opus 5.6, "Behavioral shifts").
- Not found: no source says how a brief should differ for an unattended builder beyond these lines. MIGRATION says its prompt texts are for apps that call the API directly, and that Claude Code does not need them.
- Source: SKILL (Current Models table); MIGRATION ("Migrating to Claude Opus 5.6"); MODELS-PAGE; PRICING-PAGE; CODE-PAGE.
- Checked: 2026-12-21

## Claude Fable 5.2

- Id: `claude-fable-5-2`. Alias for `--model`: `fable`. It resolves to Fable 5.2, except in Claude apps gateway sessions, where it resolves to Fable 5, unless `ANTHROPIC_DEFAULT_FABLE_MODEL` is set (CODE-PAGE).
- Price: $8 / $40; cache reads $0.20 (PRICING-PAGE). Twice Opus 5.6.
- Strong at: the most demanding reasoning and long-horizon agentic work; Anthropic's most capable widely released model. Early testers had good results with it as the planner and orchestrator for other models (SKILL, "Claude Fable 5.2"; MIGRATION, "Migrating to Claude Fable 5.2", "Behavioral shifts").
- Keep off it: most workloads; Opus 5.6 is the default. Use Fable when evals on Opus at higher effort still fall short (MODELS-PAGE). Easy turns at `high` and above: it thinks before almost every reply, a greeting included (MIGRATION, Fable 5.2, "Choosing an effort level"). Subagents it starts can be a large part of a session's cost (MIGRATION, Fable 5.2, "Behavioral shifts").
- Effort: the API default is `high`; start there. `low`: well-specified tasks and fast subagents. `medium`: interactive coding and chat. `high`: hard coding, research, agentic work, long unattended runs; most of the gain arrives by `high`. `xhigh`: only the hardest long coding work, with a measured gain. `max`: to measure the ceiling. In HQ, `xhigh` and `max` need Dom's word. Effort barely changes reply length; set length in the prompt (MIGRATION, Fable 5.2, "Choosing an effort level"; SKILL, Thinking & Effort, "Effort").
- How to brief it: prompts written for earlier models are often too prescriptive and lower its output quality (SKILL, "Claude Fable 5.2"). Remove lines that tell it to think less; lower the effort instead. For long work at `low` or `medium`, add the "Finishing work" text. Say what is approved, by exact action. Say who owns the code if it should restructure; leave that out where the code must change as little as possible. Remove notes and cautions that no longer hold, and write the exception into a "never" rule. Hard style rules ("one instruction per sentence, in 20 words or fewer") make its prose choppy; remove those no longer needed. For the final report, add the "Communicating clearly" text (MIGRATION, Fable 5.2, "Behavioral shifts").
- Not found: the alias on a subscription login is not named in CODE-PAGE (it names only the Claude apps gateway as an exception). The Prompting Claude Fable 5.2 page in `shared/live-sources.md` was not read for this card.
- Source: SKILL (Current Models table; Thinking & Effort table; "Claude Fable 5.2"); MIGRATION ("Migrating to Claude Fable 5.2"); MODELS-PAGE; PRICING-PAGE; CODE-PAGE.
- Checked: 2026-11-11
