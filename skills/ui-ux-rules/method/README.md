# Method behind the rules

This folder is for the reason and the method behind a rule in `../SKILL.md`, taken from outside sources.

Each file here names the rule numbers it explains, its source, and its license. Text whose license does not allow a copy stays out; link to it instead.

Each copy starts with a note headed "Changed by us". The note names the file and the commit we read, the license, the rules it explains, and each change we made. Where a copy gave a number that differs from `ui-ux/lines.jsonl`, we changed the copy to the list's number, and the note says so.

What we left out of every copy: any script or program, any step that runs an installer or a command-line tool, signs in, turns on a hook, writes a settings file, or changes a device's settings. We also left out the makers' launchers, hooks, account set-up, live modes, add-ons, update checks and pings. We cut the steps that join a phone to a computer, open a dev server to the network, build onto a device or change a package version. We also cut the rules on how an agent treats its user: refusing a request, stopping until a set command, or fixed lines to say.

## Emil Kowalski's skills (MIT)

From <https://github.com/emilkowalski/skills>, read at commit `f2a50de0df80919bea4a498af1c7d2b38bce5ebf`. License: [emil-kowalski/LICENSE](emil-kowalski/LICENSE).

| Copy | What it teaches |
| --- | --- |
| [emil-kowalski/mobile-native.md](emil-kowalski/mobile-native.md) | Make a web app feel native on a phone |
| [emil-kowalski/fix-layout-shift.md](emil-kowalski/fix-layout-shift.md) | Find and fix layout shift (text only, no script) |
| [emil-kowalski/fix-layout-shift-catalog.md](emil-kowalski/fix-layout-shift-catalog.md) | Its catalog of shift causes and fixes |
| [emil-kowalski/animate.md](emil-kowalski/animate.md) | When and how to animate |
| [emil-kowalski/animate-recipes.md](emil-kowalski/animate-recipes.md) | Its recipes |
| [emil-kowalski/break-ui.md](emil-kowalski/break-ui.md) | Break a screen with hostile data |
| [emil-kowalski/break-ui-catalog.md](emil-kowalski/break-ui-catalog.md) | Its catalog of test data |
| [emil-kowalski/review-animations.md](emil-kowalski/review-animations.md) | Review the motion on a screen |
| [emil-kowalski/review-animations-standards.md](emil-kowalski/review-animations-standards.md) | Its standards |

We did not take his measuring script, `learn-taste`, or the React, Expo and Swift skills.

## impeccable (Apache-2.0)

From <https://github.com/pbakaus/impeccable> by Paul Bakaus, read at commit `e81c01c2b8d73c3dec77091137bcc8200647a692`. License: [impeccable/LICENSE](impeccable/LICENSE), the full Apache-2.0 text. Its notice file: [impeccable/NOTICE.md](impeccable/NOTICE.md). We keep that file whole, as the license asks. It also names the maker's fonts and consent rules, which we did not take. Its phone references come from ehmo's `platform-design-skills` under MIT: [impeccable/LICENSE-platform-design-skills](impeccable/LICENSE-platform-design-skills). That file is ehmo's license as it stands at commit `38dad6e1e3c7f0c430a87903b3237f52922e0f4c`. It names no holder, only the year; `NOTICE.md` names the author, ehmo.

| Copy | What it teaches |
| --- | --- |
| [impeccable/shape.md](impeccable/shape.md) | Plan before code: a few questions, then a short brief that waits for a yes |
| [impeccable/distill.md](impeccable/distill.md) | Cut a screen down in stages |
| [impeccable/critique.md](impeccable/critique.md) | Judge a screen: ten rules, score bands, P0 to P3 (in part) |
| [impeccable/critique-rubric.md](impeccable/critique-rubric.md) | The scoring rubric for a critique |
| [impeccable/harden.md](impeccable/harden.md) | Make a screen hold up: extreme input, zoom, languages, errors |
| [impeccable/clarify.md](impeccable/clarify.md) | Make the words clear |
| [impeccable/onboard.md](impeccable/onboard.md) | First use and empty states |
| [impeccable/optimize.md](impeccable/optimize.md) | Make it fast |
| [impeccable/delight.md](impeccable/delight.md) | One moment of delight |
| [impeccable/adapt.md](impeccable/adapt.md) | Fit other screen sizes |
| [impeccable/audit.md](impeccable/audit.md) | Audit a screen (in part) |
| [impeccable/polish.md](impeccable/polish.md) | The final pass (in part) |
| [impeccable/layout.md](impeccable/layout.md) | Layout and spacing (in part) |
| [impeccable/typeset.md](impeccable/typeset.md) | Type (in part) |
| [impeccable/colorize.md](impeccable/colorize.md) | Color (in part) |
| [impeccable/animate.md](impeccable/animate.md) | Motion (in part) |
| [impeccable/craft-floor.md](impeccable/craft-floor.md) | The floor a built screen must clear (in part) |
| [impeccable/ios.md](impeccable/ios.md) | iPhone sizes and rules (in part) |
| [impeccable/android.md](impeccable/android.md) | Android sizes and rules (in part) |

We did not take its launcher, its scripts, its hooks, `init`, live mode, the add-ons, the main skill file, `AGENTS.md`, `CLAUDE.md` or `plugin.json`.

The test `tests/test_ui_ux_method.py` checks each copy: its license is beside it, its note is there, it holds no script and no install, sign-in, hook, settings, device or package step, and every hidden character is explained.
