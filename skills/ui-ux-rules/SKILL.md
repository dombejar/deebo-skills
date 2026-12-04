---
name: ui-ux-rules
description: >-
  House UI and UX rules to read before you build or change a screen: a page,
  view, form, dialog, menu, list or table, on the web, a phone or a desktop
  app. Use whenever work makes, restyles or rearranges anything a person sees
  or taps, with or without a coordinator.
---
# UI and UX rules

Read these before you write or change a screen. Read the part for all apps. Then read the part for your kind of app: a phone app, or a dense desktop tool (a staff tool that packs a lot on one screen). Follow each rule as written. Each rule keeps its number from the UI and UX list, so a review or a ticket can name it.

Do not edit the rules here by hand. They come from the Rule lines of `ui-ux/lines.jsonl` at the plugin's root. To change a rule, change that file, then run `python skills/ui-ux-rules/rules.py --write`. The lint, `python skills/ui-ux-rules/rules.py`, fails when this file and the list disagree. It also runs in `python -m pytest` and `python scripts/selfcheck.py`.

The `method/` folder beside this file is for the reason and the method behind a rule, taken from outside sources, each with its license. It holds no outside text yet.

<!-- rules:start: written by rules.py --write from ui-ux/lines.jsonl; do not edit by hand -->

## All apps

### Controls and forms

- C3: 2 to 5 options, one pick: all in view, as buttons in a row or radios. About 5 in a row at most on a phone.
- C4: 6 to about 15 options, one pick: a dropdown on a desktop, a sheet with a list on a phone.
- C5: More than about 15 options: a search field that filters a list. Never a long dropdown that scrolls.
- C6: What the person knows by heart is typed, not picked: a date of birth, a count.
- C8: Many picks use checkboxes, and say how many. No native multi-select. A dropdown is one pick only.
- C9: An option that cannot be picked is greyed, not removed. Two dropdowns never change each other's options.
- C11: A long list has a filter and groups. Over 50 items, it draws only the rows in view, or it pages. The ticket says which.

### Speed and waiting

- F7: A busy button keeps its label and its width.
- F8: Change the screen at once when success is likely. On failure, show the error and roll back, or offer an undo.
- F9: On a filter or a sort, the old rows stay with a quiet cue.

### Nothing jumps

- G3: Late content has its space kept: banners, counts, errors.
- G7: A toast or a banner floats over the page. It is not in the page flow.

### Touch

- H4: Every tappable part has a pressed look: about 0.97 size, in 100 to 160 ms.

### Motion

- I6: A popover grows from what opened it. A dialog stays centered. The same part expands: it is not swapped.
- I7: The more a part is used, the less it moves. No motion on tabs, list rows, or anything opened from the keyboard.
- I9: Rows come in 30 to 80 ms apart. The group ends within 300 ms.
- I11: Anything that can fire twice fast can be cut short.
- I12: No bounce on everyday parts.
- I13: One moment of delight, picked in the spec. It never delays the main task.
- I14: Craft moves, where they fit: crossfade icons with a blur, reveal with a wipe, dim the rest to stage the focus.
- I15: CSS first. A motion library only for springs, layout changes, exits and drags. Never for a fade.

### Feedback and risky steps

- P1: The person knows it worked. A pulse on success, not only the word "saved".

### Dark mode

- R7: On a dark screen, depth shows by the lighter surface. A shadow is the project's choice.

### How the checks run

- T1: The builder takes pictures of its own screens at the app's size, and fixes what it sees.

## Phone app

### Touch

- H8: A swipe tracks the finger 1 to 1, resists past the edge, and has a tap alternative.

## Dense desktop tool

### What a screen is for

- A25: A staff tool may pack more on a screen than a public app.

<!-- rules:end -->
