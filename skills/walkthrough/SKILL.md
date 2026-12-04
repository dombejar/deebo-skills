---
name: walkthrough
description: "Click through an app like a person and report pass or fail for each step, with a screenshot where it got stuck. Test, video (captions, pointer, click rings, sped-up waits), voice, review-pack and explainer (animated narrated diagram from a script) modes are built, plus two ways to record a site the user signs into: sign in once and run hidden (`login`, `--auth`), or browser-panel (recorded in the Claude browser pane). Test mode can run at phone size, tap, time each step, hold a request, wait for a part to be gone, save frames after each click, and run with reduced motion. Map mode runs the entries a ticket names by calling the driver the builder also runs. Test mode can run a chart path through a bindings file by calling that same driver. Explainer mode can draw a house chart."
---

# Walkthrough

Give it a project's click steps and a start URL (or a command that launches the app). It opens the app in headless Chromium at 1440x900 (test mode can set another size), runs each step, and writes a per-step report. It knows nothing about any one project: the project owns its steps file.

## Run it

```
py -3.12 <this folder>/walkthrough.py run --mode test --steps steps.json --out <out dir> --start http://localhost:3000/
py -3.12 <this folder>/walkthrough.py run --mode test --steps steps.json --out <out dir> --launch "npm run dev" --start http://localhost:3000/
```

- `--start` is the page opened before step 1. With `--launch` it is also the ready signal: the skill polls it until it answers (`--ready-timeout`, default 60 s).
- `--launch` runs the command through the shell (so `npm` works), and always stops it at the end (also on failure), by PID, with its child processes. Known limit: a launcher that starts a server and then exits on its own leaves that server running.
- `--step-timeout` (default 5 s) is how long each step waits for its target.
- Exit code: 0 all passed, 1 a step failed, 2 the app never became ready or the input was bad.

### Test mode settings

These settings work in test mode with `--steps`. Video, explainer and map modes, and a chart path, refuse them (exit 2). Video mode stays as it was.

The steps `tap`, `gone`, `hold` and `release` work in test mode and in map mode entries, which run through the same driver. A chart path's bindings are only clicks and fills, and it adds an `expect` after each. Video mode refuses these steps (exit 2).

- `--size` sets the screen. `desktop` is 1440x900, the default. `phone` is 375x812, with touch, like a phone. `WIDTHxHEIGHT` (for example `768x1024`) sets any size from 200 to 4000 pixels a side. Run the same steps at each size the app is made for. A part that shows only on a wide screen fails the phone run at that step.
- `--frames` saves a strip of 6 frames after each `click` or `tap` step, about 120 ms apart. Each frame is labelled with its time after the click. A reviewer reads the strip to see what the person saw: a loading line, a jump, a slow answer. The strip is `frames-step-N.png`. Use made-up data only: the frames show the whole screen.
- `--reduced-motion` tells the page the person asked for less motion (`prefers-reduced-motion: reduce`). Run the steps once with it and once without.

## Steps file (JSON)

A list of steps, or `{"steps": [...]}`. Each step has `do`, a plain-English `caption`, and what that action needs:

| do | needs | meaning |
|---|---|---|
| `goto` | `url` (relative to `--start`, or full) | open a page |
| `click` | a target | click it |
| `fill` | a target, `value` | type into a field |
| `press` | `key` (e.g. `Enter`) | press a key |
| `expect` | `text` | the text must be visible (waits up to the timeout) |
| `wait` | `text` | wait until the text is visible |
| `tap` | a target | tap it with a finger (touch), as on a phone; not in video mode |
| `gone` | `text`, or a target | wait until no visible part matches (a spinner, a loading line); `text` works as in `expect`; not in video mode |
| `hold` | `url` (a pattern, e.g. `**/api/save`), optional `name` | from now until its `release`, each request to that URL waits; not in video mode |
| `release` | `name` (or the hold's `url`), optional `status` | wait for a held request, save a picture of the page while it waits, then let it through; with `status` (e.g. `503`), answer it with that error instead; not in video mode |

A target is one of: `role` (+ optional `name`, e.g. `{"role":"button","name":"Save"}`), `text` (exact visible text), or `selector` (CSS).

```json
{"steps": [
  {"do": "goto", "url": "/", "caption": "Open the home page"},
  {"do": "click", "role": "button", "name": "Save", "caption": "Press Save"},
  {"do": "expect", "text": "Saved", "caption": "See the saved message"}
]}
```

A click that works but does nothing shows up at the next `expect`, so end each action with an `expect` of what a person would see.

A held request pictures a loading or a failed state. Hold the request, click, `expect` the loading words, then `release`. Use `gone` to check the loading words leave:

```json
{"steps": [
  {"do": "goto", "url": "/", "caption": "Open the page"},
  {"do": "hold", "name": "client", "url": "**/api/client", "caption": "Hold the client request"},
  {"do": "tap", "role": "button", "name": "Load", "caption": "Tap Load"},
  {"do": "expect", "text": "Loading", "caption": "See it loading"},
  {"do": "release", "name": "client", "status": 503, "caption": "Fail the request"},
  {"do": "expect", "text": "Could not load", "caption": "See the failed state"},
  {"do": "gone", "text": "Loading", "caption": "The loading line is gone"}
]}
```

A `release` fails its step if no request came within the step timeout. A `release` needs a `hold` before it with the same name.

## Output (in `--out`)

- `report.json`: `passed`, `launch_pid`, `summary`, and `steps` (index, do, caption, status `pass`/`fail`, and on failure `error` and `screenshot`). In test mode it also has `size` (`name`, `width`, `height`) and `reduced_motion`.
- Step times, in test mode: each step has `ms`, the whole number of milliseconds the step took, also when it failed. A click's time ends when the click is done. The answer's time is on the `expect` after it. A `release` step's time includes its picture.
- Frames and step times: with `--frames`, the frames are taken after a click's `ms` stops and before the next step starts. The page keeps going while they are taken, so the next step's `ms` misses that time. The click's step records it as `frames_ms`. A tap-to-answer time is the click's `ms`, plus that click's `frames_ms`, plus the next step's `ms`. Or measure with `--frames` off.
- `summary.txt`: the same in plain text. Each step line ends with its time, for example `  3. [pass] See the answer (612 ms)`.
- `fail-step-N.png`: the page at the moment step N failed. The run stops at the first failure.
- `held-step-N.png`: the page while the request was held, saved by the `release` at step N. The step has `held` (how many requests it let go) and `screenshot`.
- `frames-step-N.png`: with `--frames`, the strip after the click or tap at step N. The step has `frames` (`file`, and `at_ms`, each frame's time after the click) and `frames_ms`.

## Video mode

```
py -3.12 <this folder>/walkthrough.py run --mode video --steps steps.json --out <out dir> --start http://localhost:3000/ [--ffmpeg PATH]
```

Same steps, same runner, recorded headless at 1440x900 (Playwright video). `overlay.js` (the one overlay) is injected into the live page: caption box (moves to the top when the target is in the lower half), classic arrow pointer gliding to each click/fill target, ripple ring plus orange click ring. Optional per-step `"zoom": true` (or a number, default 1.6) zooms the page on the target with a CSS transform. Each step is held for a reading time from its caption length (1.2 s + 0.06 s per character, 2 to 8 s; a voiced step holds longer, see Voice).

Assembly is one ffmpeg step (libx264, CRF 20): waits/expects that stay quiet more than 1.5 s are played 8x faster after the first 0.6 s (sped up, not cut). ffmpeg comes from `--ffmpeg`, else `$WALKTHROUGH_FFMPEG`, else PATH; missing = exit 2. Without `--voice` there is no audio track and no loudness step (see Voice).

**PDFs.** Headless Chromium cannot draw a PDF. A step that opens or embeds one shows a blank panel in the video. So turn each PDF page into a picture first, and walk a plain local HTML page that shows those pictures. `pypdfium2` does it, and Python 3.12 on Dom's PC has it: `doc = pypdfium2.PdfDocument(path)`, then `doc[i].render(scale=2).to_pil().save(f"page-{i + 1}.png")` for each page.

Extra output: `walkthrough.mp4`, `captions.json` (`index`, `caption`, `start`, `end` seconds on the FINAL timeline), `captions.txt`; `report.json` gains `video`, `captions_json`, `captions_txt`, `raw_seconds`, `final_seconds`. If any step fails there is no video: you get test mode's failure report and screenshot, exit 1.

## The batch walk (one per batch, before merge)

Per-ticket videos are off by default. Make a video for Dom only when he asks. Instead, run one walk per batch. The walk records a video for its own review only. A batch is all the tickets on one integration branch. Walk that branch after its last ticket and any whole-branch review fixes, before it merges to the main branch.

1. Start the real app, with its real model on if it calls one. Use made-up data only, and make it plainly fake (for example `Test Client 01`). The blind review cannot tell a realistic made-up name from a real one, so it answers `FIX`, and that holds the merge.
2. Run `walkthrough.py run --mode video` with the project's steps. Give every step a caption, because a step with no caption gets no frame. Set `--step-timeout` longer than the slowest model call. Do not use `--voice`. Video mode is what makes the frames for the review. The video stays in `--out` and does not go to Dom.
3. Run the privacy review below on that output. A failed step writes no review pack, so the review cannot run.
4. Write the result as one line: `Walk on made-up data: <passed> of <total> steps passed. Model called: <name, or none shown>. Privacy review: PASS, FIX or not run.`
5. Name the model from the app's log or its answer, not from its settings. If no call shows, or the app calls no model, write `none shown`, never another word such as `unknown`.

The merge waits until all steps pass, the privacy review says `PASS`, and you can show a model call. An app that calls no model needs no model call, when the `App model` line in the run's build rules says so (`skills/coordinate/SKILL.md`, section 2). For any other app, a walk with no model call does not count: ask Dom. The coordinator gives the line from step 4 to `run.py walk`, which applies this rule.

## Review pack and the privacy review (before a walk or a video counts)

Every passed video run also writes `contact-sheet.png` (one frame per captioned step, taken at the middle of its caption, 3 per row, each tile labeled `step. caption` above its frame) next to `captions.txt`; `report.json` gains `review_pack` (`contact_sheet`, `captions_txt`, `tiles`). A failed run writes no pack. If the pack itself cannot be built (an OS error such as ffmpeg failing on the frames), the video still passes and `report.json` gets `review_pack_error` (first line of the message).

The blind review asks only one question: is anything private visible, such as a real name or a computer user path? It does not judge motion, pointer, timing or wording, because those answers never changed code. Limit: it sees one frame per step, and each frame is scaled down to 640 wide. A large contact sheet may be scaled down further before the reviewer reads it. So it can miss private text that shows only between frames or is very small. Browser-panel mode closes that gap with a check of every frame at page changes (its step 8).

The coordinator runs ONE blind pass, in this order:
1. `py -3.12 <this folder>/walkthrough.py review --out <out dir>` writes `review-brief.md` (the question, the caption list, where to write findings) and adds `review_brief` and `review` (`review.md`, the reviewer's file) to `review_pack` in `report.json`.
2. Start a FRESH subagent that knows nothing else: tell it to read `<out dir>/review-brief.md`, look at `<out dir>/contact-sheet.png` with the Read tool, and write `<out dir>/review.md`. Do not give it the steps file, the app, or your opinion.
3. Read `review.md`. `PASS` means nothing private showed in what the reviewer could read. If it names a part too small to read, take that frame at full size from the video and check it yourself. `FIX` means stop: the video or walk does not go out. Fix the data, the captions or the app (in browser-panel mode, the masks), re-run, and review again (at most 2 rounds). Then tell Dom what is left.
Optional second opinion, off by default: add `--codex` to step 1; it sends the brief and caption list (text only, no image) to `codex exec -m gpt-6-astra --sandbox read-only` (10 minute limit) and writes `review-codex.md`.

## Voice (`--voice`, video mode)

Each step's caption is spoken (an optional `"say"` on the step overrides it). Pick the voice with `--voice-provider`:

| Provider | What it is | Cost |
|---|---|---|
| `hf` (the default) | The signed-in Higgsfield CLI (`elevenlabs_v4`, voice Faye). No key is stored or read. It finds `hf` via `--hf PATH`, else `$WALKTHROUGH_HF`, else PATH (`hf` or the npm `higgsfield` shim). | Higgsfield credits |
| `elevenlabs` | The ElevenLabs API, direct. `--eleven-voice` (a voice id; default Matilda, `XrExE9yKIg1WjnnlVkGX`) and `--eleven-model` (default `eleven_v4`; `eleven_flash_v2_5` is half price). Model ids from ElevenLabs' docs on 2026-11-17. | Characters from the ElevenLabs plan: about 1 per character of text (`eleven_v4`), 0.5 for flash |
| `fake` | Test tones. | none |

The ElevenLabs key is read only from the `ELEVENLABS_API_KEY` environment variable at run time. The skill never reads a secrets manager, writes the key to a file, or prints it. Export the variable in the environment, then run:

```
py -3.12 <this folder>/walkthrough.py run --mode video --voice --voice-provider elevenlabs ...
```

The default stays `hf` until Dom hears the ElevenLabs sample and names the default voice (HQ #69).

Clips are cached in `--voice-cache` (default `voice-cache/` next to the out dir) by a hash of text + voice + model: an unchanged line is never voiced again.

A step holds for max(reading time, clip length + 0.4 s) on the final timeline; sped-up waits still speed up, the voice does not. Clips are mixed at their step start times and loudness-normalized (-16 LUFS) into the mp4.

If the provider is missing (no Higgsfield CLI, no `ELEVENLABS_API_KEY`) or a call fails, the video is captions-only and `report.json` says `"voice": "fallback: captions only (<why>)"`. `--voice-fallback sapi` uses Windows speech instead (never silently). Voicing happens before recording, so a run that later fails still spent its credits (clips stay cached).

## Explainer mode (`--mode explainer`)

An animated, narrated explainer of an idea (not clicks), drawn as a page in house style A (engineering sheet: thin rules, lettered panel, mono labels, blue good / red blocked; tokens copied from `skills/coordinate/style.css`), served on a free local port and recorded by the same recorder, voice, assembly and review pack as video mode.

```
py -3.12 <this folder>/walkthrough.py run --mode explainer --script script.json --out <out dir> [--voice] [--ffmpeg PATH]
```

Sample: `examples/ticket-spec-to-merged.json` ("How a ticket moves from spec to merged"). A bad script exits 2 with a plain message in `report.json` `summary` (`beat 3, draw 2: unknown draw kind 'circle'; ...`). `--voice` and all voice flags work as in video mode. Also written: `explainer.html` (the page).

`--chart` draws the explainer from a chart file instead of a script. The stations are the chart's states, in the chart's order, labelled with the chart's words. The arrows are the chart's moves. A final state is blue. A gate is red. A loop back to the same state bends out beside the station. `station_problems` names a station or a move that diverges from the chart. House chart `ticket` is the picture of how a ticket moves. The run also writes `script.json`.

```
py -3.12 <this folder>/walkthrough.py run --mode explainer --chart $CHARTS_HOME/ticket.chart.json --out out
```

Script: `{"title": "...", "beats": [{"say": "narration line", "clear": false, "draw": [ ... ]}]}`. Each beat holds for its voice clip (or reading time without `--voice`); `say` is the caption and what is voiced. Drawings stay on the sheet from beat to beat; `"clear": true` wipes the sheet first. Canvas is 1200 x 400 units. Every draw has `kind`, optional `tone` (`blue` good, `red` blocked, default plain).

| kind | fields | what you see |
|---|---|---|
| `box` | `id x y w h text` (+ `sub` small line; `\n` breaks lines) | box fades in |
| `arrow` | `from to` (box id or `[x,y]`), `curve` (px bend, for loops), `text` | line draws itself, clipped to the box edges |
| `label` | `x y text` | text fades in (centred on x) |
| `highlight` | `target` (box id, `[x,y]` or `null` to hide) | one dashed frame that glides to the target |
| `counter` | `id x y value` (+ `label of from`) | number counts up/down to `value` |
| `check` / `cross` | `at` (box id: top-right corner, or `[x,y]`) | blue tick / red cross in a circle |

Arrows, highlights and marks may only name boxes already drawn (since the last `clear`).

## Requirements

Python 3.12 with Playwright and its Chromium (`py -3.12 -c "import playwright"`; Chromium installed with `playwright install chromium`). On Dom's PC both are already there. This skill never downloads a browser.

## Tests

`py -3.12 <this folder>/tests/test_walkthrough.py` and `tests/test_phone_steps.py` (sizes, tap, gone, step times, held requests, frames and reduced motion, on the stand-in pages `fixture_site/feel.html` and `fixture_site/held.html`) and `tests/test_review_pack.py` and `tests/test_explainer.py` and `tests/test_auth.py` and `tests/test_panel.py` (fake screen, needs only ffmpeg; the rest use the fake site in `tests/fixture_site/`, served locally on a free port). Voice: `tests/test_voice.py` (fake provider and a local fake ElevenLabs server only, never real Higgsfield or ElevenLabs; it plants a fake key and checks no output file holds it). `test_auth.py` signs in to the fake site with a scripted stand-in for the user, in a hidden browser, and saves the sign-in to a scratch folder, never to `~/.walkthrough-auth`.

## Sign in once, then run hidden (`login`, `--auth`)

For a site behind the user's own sign-in, when the user should not have to keep the Claude browser pane on screen. The user signs in once in a window; every run after that is hidden.

```
py -3.12 <this folder>/walkthrough.py login --site github --start https://github.com/login
py -3.12 <this folder>/walkthrough.py run --mode test|video --auth github --steps steps.json --out <out dir> --start https://github.com/
py -3.12 <this folder>/walkthrough.py logout --site github
```

1. **`login` is the user's step, never the agent's.** It opens a visible Chromium window at `--start`. The user signs in there, then closes the window. The skill saves the sign-in (Playwright storage state: cookies and local storage) every half second while the window is open, and keeps the last copy. So wait until the signed-in page shows before closing. The agent never types a password or code (same rule as the gate in browser-panel mode).
2. **Where it goes.** `~/.walkthrough-auth/<site>.json`, or the folder in `$WALKTHROUGH_AUTH_DIR`. The site name is letters, digits, dot, dash or underscore. The skill refuses any folder inside a git repo (a parent with `.git`) for `login`, `run --auth` and `logout`. The file is a live sign-in: treat it like a password. Never copy it into a repo, an out dir or a report.
3. **`run --auth <site>`** starts the hidden browser with that sign-in. Test and video modes work as before: same overlay, captions, video and review pack. Explainer mode refuses `--auth`. The privacy review still runs on every video, and a signed-in page shows more private data, so plan the masks (practice data, a test account) as in browser-panel step 1.
4. **Expired sign-in.** The run stops with one sentence, `sign in again: walkthrough.py login --site <site> --start <sign-in URL>`, in `summary` and `summary.txt`, and no stack trace. Before the browser opens it exits 2 if nothing live is saved: every cookie is past its date and there is no local storage, or the file is empty or unreadable. (`login` already refuses to save an empty sign-in: `nothing saved for <site>: sign in before you close the window`.) During a run it exits 1 with that sentence if a step fails while a password box is on screen. Limit: a site that signs you out to a page with no password box (for example an email-first sign-in page) gives the normal step failure instead. Check `fail-step-N.png`.
5. **`logout --site <site>`** deletes the file. Do it when the work on that site is done.

**Sites that refuse automated browsers.** Google sign-in (and sites that sign in through Google) says the browser "may not be secure" and stops. Cloudflare bot checks (the "verify you are human" page, Turnstile) and similar bot walls block or loop a Playwright browser. A saved sign-in from such a site can also be refused when the hidden run uses it. For these sites, browser-panel mode below stays the fallback.


## Browser-panel mode (sites the user signs into)

For a real site behind the user's own sign-in that refuses automated browsers (Google sign-in, bot checks), so `login` and `--auth` above cannot do it. The agent drives the Claude browser pane with its browser tools, injects the same `overlay.js` into the page, and records the pane with ffmpeg screen capture. Assembly reuses `video.py` and `review_pack.py`: same `walkthrough.mp4`, `captions.*`, `contact-sheet.png`, `report.json`, and the same blind review. Windows, ffmpeg on PATH. Work in a scratch folder (`work`); every command is `py -3.12 <this folder>/walkthrough.py panel ...`.

**The user's clicks stay the user's.** Before every click run `panel gate "<button text, or the URL>"`. Exit 3 (`STOP`) means: sign-in, password or code, permission grant (OAuth, install, allow), card, paid plan. Stop, say which click and why, and wait for the user to do it and say so. The gate is a word list: also stop on anything else that looks like those. Never type a password or code. Do not record a screen that shows a password, code or card: sign in BEFORE `start`, and plan the flow so such steps fall before it. A stretch that is only the user's own harmless click can be marked `--cut`.

1. **Plan, in chat.** Agree the flow, the practice data (never production), the account, what on screen is private, and which clicks are the user's. Done when the user says yes.
2. **Sign in.** Open the site in the pane (`preview_start` with a `url`). The user signs in there. Done when the pane shows the signed-in start page.
3. **Map pass.** Click through once without recording or creating anything, noting each target. Check each step does what the docs say. Done when every step has a target and you have seen the end state.
4. **Find the pane.** `panel frame --out work/f.png` prints the desktop origin. Read the frame, take the page area (below the address bar), double the frame coordinates and add the origin: that is `X Y W H`; keep a margin inside the pane. Then delete `f.png` at once: it is the one unmasked image, it shows everything on screen, and it never leaves the scratch folder. Ask the user not to move or resize the pane or open windows over it, and take a frame again right before `start` if anything could have moved (other panes share the screen). Done when you have `X Y W H` and no frame is left.
5. **Masks.** Every pixel that could hold private data (account menu, email, org name, IDs, URL bar text) gets a `--mask X Y W H` box (recorded pixels, relative to the rectangle). Masks are solid black, drawn before encoding: the covered pixels are never in `raw.mkv`. They are fixed boxes for the whole recording; if private text moves, use a bigger box or a different page layout. Done when every private item from step 1 sits under a box.
6. **Record.** Inject the overlay BEFORE `start`: run `panel overlay`, paste its text into the pane's JavaScript tool, check `typeof __wt` is `object`, and set the first caption. A wide pane makes desktop-size text that is hard to read in the video: set `document.body.style.zoom = '1.25'` in the same call (and again after each navigation; `getBoundingClientRect` then already returns zoomed pixels, so overlay and clicks line up), and skip `__wt.zoom` if it adds a sideways scrollbar. Pasting it takes the agent about 15 s, so never do it while recording a step. Then `panel start --dir work --rect X Y W H --mask ...` returns once recording. A full page load drops the overlay (single-page sites such as GitHub's issue pages often keep it): right after the click that reloads, run `panel mark --cut --dir work "reload"`, paste the overlay again with the next step's caption, check `__wt.ok()`, and only then mark the next step. For each step, in this order, as separate calls:
   - `panel mark --dir work "caption"` (add `--wait` for a build or save: it is sped up when it lasts over 1.5 s; `--cut` drops a stretch).
   - JavaScript: find the target element, `__wt.caption(text, rect)` with its `getBoundingClientRect()` (`__wt.ok()` must be `true`, else the page blocks styles: stop), then `__wt.move(cx, cy, 700)` so the pointer rests on it. `__wt.zoom(rect, 1.6)` and `__wt.zoom(null)` zoom if needed.
   - once the pointer sits on the target, `panel still --dir work`: the contact-sheet tile shows this moment (default: the step's midpoint, which can land before the pointer arrives or after the page changed).
   - the click, after the gate: `await __wt.press(el)` in ONE JavaScript call. It shows the ring and clicks the element in the same moment. Never ring in one call and click with the computer tool in the next: each tool call takes seconds, and the video shows the ring long before the page reacts. Use the computer tool only for typing, or for a site that ignores script clicks (then skip the ring).
   - right after a click that loads a new page, `panel mark --cut` (see above), so the load and the re-paste are not in the video.
   - wait for the screen to show the result and be readable: a caption needs about 1.2 s + 0.06 s per character (`assemble` prints `short caption:` for any shorter).
   Then `panel stop --dir work` (it asks the recorder to close its own ffmpeg; nothing is ever killed by name, and the recorder stops itself after 10 minutes). Done when `marks.jsonl` has a line per step and the end state showed for about 5 s.
7. **Assemble.** `panel assemble --dir work --out out` (deletes `raw.mkv` unless `--keep-raw`). Fix every `short caption:` line by recording the WHOLE flow again in a fresh folder, waiting longer there (recordings cannot be joined, and `start` clears its folder); keep the old output until the new one passes review. Done when `out/walkthrough.mp4` exists.
8. **Review.** Run the privacy review from "Review pack" above (`walkthrough.py review --out out`, a fresh subagent, `review.md`). Also look at the contact sheet yourself for anything private. Then check every frame around each page change and each mask edge yourself. The review sees only one frame per step. A render once showed an account email for 0.4 s at a page change, and those frames looked clean. This check comes from the old `screen-walkthrough` skill:
   - `panel tile --video out/walkthrough.mp4 --out work/tiles` writes one picture per moment: every frame (25 a second) from 0.5 s before to 0.5 s after. With no `--at`, the moments are every step start and every big screen change (a page load, a scroll). Add `--at <seconds>` for any other moment, for example when private text moves near a mask edge.
   - Read every tile. For small text near a mask, run it again with `--crop X Y W H` (video pixels) around that area: it shows only that part, unscaled.
   - Any frame that shows something private is a `FIX`, as in the review: fix the masks and record again.
   Done when `review.md` says PASS and no frame in any tile shows anything private. Then delete `work/tiles`.
9. **Deliver, and say plainly:** what now exists in the user's account (anything the walk-through created), any click that was the user's, and what is untested. Delete `work/` when the user is done with re-takes.

Limits: one recording per folder (no joining); marks are timed to the file's first bytes, so captions can be a fraction of a second off; the gate is a word list, not a guarantee; masks cannot follow content that moves.


## Map mode (named entries)

The builder and the walk both run `<this folder>/driver.py`. Map mode calls that command. It does not keep a second runner. A pasted report calls this same driver from the coordinate skill's `paste.py`, which writes the repro and the ticket. That command does not open a browser.

```
py -3.12 <this folder>/driver.py --map FEATURE-MAP.md --entries sign-in,page-numbers --out <out dir> --start http://127.0.0.1:9/ [--mask X Y W H]
py -3.12 <this folder>/walkthrough.py run --mode map --map FEATURE-MAP.md --entries sign-in,page-numbers --out <out dir> --start http://127.0.0.1:9/
```

`--entries` names the ids the ticket ran. Each id has `entries/<id>.json` beside the map, in the steps format above. The driver adds an expect for the words after `and see` on the `See it` line. A fill must use the entry's made-up data.

A `--mask X Y W H` box, and any element marked `data-wt-mask`, is covered with a solid black block before the screenshot. The words are checked first, then the block is painted.

The last line is the report line, one pass or fail per entry:

```
Entries ran: sign-in (pass), page-numbers (fail)
```

A failed entry stays on the line, and the run goes on to the next named entry. Exit 0 when every named entry passed, 1 when one failed, 2 when the input was bad. A map with no entries prints `Entries ran: no map` and exits 2.

An entry with a `Path` names that path's moves after a semicolon, the same way the report check reads them. The batch walk and the privacy review stay as they are. Test: `py -3.12 <this folder>/tests/test_driver.py`.

## Chart path

Test mode builds steps from a chart path and a bindings file, then runs them with `<this folder>/driver.py`. It does not keep a second runner.

The path is the same line a feature map writes: the chart id, then a state, a move, and the state that move reaches.

```
py -3.12 <this folder>/driver.py --chart board.chart.json --bindings bindings.json --path "board closed sign_in welcome read reading" --out out --start http://127.0.0.1:9/ --mask 8 8 40 24
py -3.12 <this folder>/walkthrough.py run --mode test --chart board.chart.json --bindings bindings.json --path "board closed sign_in welcome read reading" --out out --start http://127.0.0.1:9/
```

A bindings file sits beside the app. `data` lists the made-up strings a fill may use. Each event is one click or one fill.

Each move becomes that click or fill, then an expect of the next state's words. The report is pass or fail per step, and the run stops at the first failure. Exit 0 when every step passed, 1 when one failed, 2 when the input was bad.

A fill whose value is not in `data` is refused. Test mode still takes `--auth`. A missing or expired sign-in is refused before the browser opens. A mask is a solid black block, painted after the words are checked. The stand-in board, its chart and its bindings live in the coordinate skill's `tests/fixtures/stand-in-app/`. The pure check is `python -I` on that skill's `tests/test_chart_walk.py`. The browser walk is `py -3.12 <this folder>/tests/test_driver.py`.

## Not built yet

A project-specific steps adapter, if any, lives in that project's own repo, not in this skill.


