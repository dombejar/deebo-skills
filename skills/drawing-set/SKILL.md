---
name: drawing-set
description: >-
  Turn a spec, plan or system design into a systems-engineering drawing set page (block diagram, N² matrix,
  FFBD, sequences, state machines, roadmap) for Dom to review. Use when Dom asks for a visual of a spec, plan,
  architecture or flow, or says "better diagrams", "flowcharts" or "engineering diagrams".
---
# Drawing set

Make a review page that reads like an aerospace systems-engineering document: numbered drawing sheets with title blocks, fine lines on a drafting grid, one accent colour for what waits on Dom. First made for the Notion build spec (2026-12-10). Dom: "this is beautiful."

## Who builds it

Delegate to a subagent on the Fable model when one is available (Dom's pick for this work), with a brief that names the source file, the artifact to create or republish, and this skill. Otherwise build it yourself.

## Steps

1. **Read the source in full** (spec, issue, plan). Every piece of its content stays on the page: the drawings add pictures on top of it.
2. **Read the artifact guide**: `guide` with intent `other`, then topics `pages`, `design` and `diagrams`. Follow them.
3. **Pick the sheets** that fit. A set uses the ones its source needs, from three to all of them:
   1. System block diagram: numbered blocks (1.0 Sources, 2.0 Planners, 3.0 Writer, 4.0 Stores, 5.0 Outputs ...), dashed boundary boxes for where each part runs (PC, server, SaaS), interface tags I-01, I-02 on the arrows. An interface table goes under it (ID, from, to, data, cadence).
   2. N² (N-squared) interface matrix: parts on the diagonal; read across for what a part sends, down for what it receives.
   3. FFBD (functional flow block diagram) of the main loop, with AND/OR junctions. The accent colour marks the only places the loop waits on Dom.
   4. Sequence diagrams (swimlanes), one per key scenario: columns are parts, arrows are numbered hand-offs.
   5. State machines for each lifecycle (task, run, ticket), with who fires each transition (agent, Dom, an outside system).
   6. Roadmap as a program schedule: phases, bars, milestones, gates (the gate says who opens it).
   7. Timeline or Gantt chart for any time rule.
   Plus any mock-ups the source has (wireframes of screens or views), labelled as made-up examples.
4. **Open questions on top.** The questions still waiting on Dom come first, numbered so he can answer in shorthand. `page(questions=...)` puts them there.
5. **Write the set's script.** Copy `$SKILL_DIR/example/example.py` next to the job (the job's own folder, never this skill folder) and replace its figures with the source's. It imports `$SKILL_DIR/drawing.py`:
   - `Svg` draws one figure: `box(x,y,w,h,num,title,sub)`, `state(...)` with rounded corners and a double ring for a final state, `line(points, head, both)` that trims the line under the arrowhead, `tag(x,y,'I-07')` for interface and actor tags, `rect(...,'bd')` for dashed boundaries, `text`, `raw`.
   - `seq(...)` draws a sequence diagram from lanes and numbered messages, with ALT frames.
   - `Sheet`, `Pair` (two sheets side by side), `Table` and `interface_table(...)` are the parts of a `Section`.
   - `page(heading, lede, doc=Doc(prefix, title, rev, date), sections, questions)` fills `$SKILL_DIR/template.html`, numbers the sheets FIG 1..N, and writes each title block. `write(path, html)` saves it.
   Run it with the skill folder in `DRAWING_SET_DIR` to build the page: `DRAWING_SET_DIR="$SKILL_DIR" python build.py out/index.html`.
6. **Check it rendered.** Where `anthropic-skills:artifact-emulator` exists (a claude.ai cloud session), use it after publishing. Everywhere, run `python $SKILL_DIR/look.py PAGE.html --out SHOTS_DIR` (add `--chrome PATH` when Playwright's own Chromium is not installed). It screenshots every sheet at desktop (1320 wide), phone (390) and dark mode, and fails on a script error or a page that scrolls sideways. Open the screenshots: fix overlapping labels, clipped text and cells that overflow, then build and check again until every label stands clear.
7. **Publish** as a private artifact (or republish the same slug with its base_version). `publish_files` is fine for a large page.
8. **Report the gaps the drawings expose.** Drawing forces choices the source never made (who fires a transition, where a job runs, a state with no exit). List each one as a numbered question with your pick. On the page, draw an unknown dashed and label it "not set in the spec".

## The look

`template.html` holds the look; a set changes its content, and the look stays as it is.

- Type: IBM Plex Sans Condensed for headings, IBM Plex Sans for body, IBM Plex Mono for IDs, tags and title blocks.
- Colour: cool paper (#e4e8ea page, #fbfcfb panels), navy ink (#11202f), muted lines (#a9b5bf). International orange (#cf3a0a, class `acc`) is only for "needs you" and other bad numbers. A dark variant follows the device setting.
- Drawing: strokes about 1.1px, heavy 2.2px (class `heavy`) for the main path, dashed boundaries, a 24px drafting grid behind each drawing.
- Title block under every sheet: Dwg no (PREFIX-001), Title, Rev, Date, Sheet n of N, in mono caps.
- Text in SVG is at least 11px at desktop width. Every SVG uses a viewBox at width 100%, with a min-width. A wide sheet scrolls sideways inside its own frame (with a "Swipe sideways" hint on phones), and the page itself stays put.
- Captions are plain words, in Dom's style: short sentences, no em-dashes. Spell out each acronym (FFBD, N²) the first time it appears.

## Limits

- Personal details stay at what the source has.
- Touch only the artifact you were given: republish that one, and leave every other artifact as it is.
- Say which labels you made up (drawing numbers, ticket IDs, example rows). They never pass as the source's.
