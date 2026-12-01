# Deep intake

Read this when Dom says "dig in", when money, health or a real decision rides on the drop, or when he says "keep" after a quick read. A deep intake is the quick read plus the steps below. It costs more, so the reply always says it was run and why.

## 1. Say it is deep, and why

The answer's first line names it: `Deep intake (you said "dig in")`, `Deep intake (money rides on it)`, `Deep intake (health rides on it)` or `Deep intake (a decision rides on it)`. Go deep on your own only for those three stakes, not because a drop is long or interesting.

## 2. Get the media

The same as a quick read: `fetch.py`, then read the whole transcript and the contact sheet. After a quick read of the same drop, use its evidence folder; do not fetch again. If the upload may be a repost, a re-upload or a stitch of several clips, read [attribution-and-reuploads.md](attribution-and-reuploads.md) before you judge anything.

## 3. Rebuild the claim as plain steps

Before you judge it, write down, apart:

1. what the creator literally says or shows (quote the transcript with its `[m:ss]`);
2. the claim as a short list of plain steps or a plain chain of cause and effect ("buy X, hold Y years, get Z");
3. the framing: the hook, the urgency, the thresholds nobody tested;
4. your own reading.

The steps often show that a branded idea is a familiar one. Judge the steps, not the branding.

## 4. Check each main claim at a primary source, with dates

- **Primary means the thing itself:** the paper, the filing, the fund's own documents, the official data series, the law or the regulator's page, the vendor's own docs. Not a news story, a blog or another video about it. If only a summary can be reached, say so and class the claim on that basis.
- **Dates on everything:** the post's date, the source's date, and the date you checked it. Write the claim's line like this: `supported: <source>, <source date>, checked <today>`.
- **Old posts get two verdicts.** Judge the claim against what was true when it was posted, and against what is true now. "Right when posted (2024-03-10), out of date now (the 2026 rule change)" is a fair verdict. Do not call a post wrong only because the world moved. If you cannot find when a change happened, say "out of date now; when it changed is not known".
- **Numbers:** redo the sums with a tool, not in your head. Name the direction and the actor: spending or earning, revenue or profit, before or after fees and tax, nominal or after inflation, one person or a population average.
- **Who gains:** note the creator's own stake when it shows (a fund they run, a course, an affiliate link, a sponsor). It does not make the claim false. It does change how much it needs checking.

Use the four claim classes from SKILL.md. Each main claim gets one.

## 5. Choose the lens

Use the lens table in SKILL.md. On a deep intake, the lens gets a short paragraph, not one line. An idea or culture post: read [interpretive-intake.md](interpretive-intake.md). "Nothing to do; just interesting" is still allowed.

When the stakes are high and a wrong verdict would cost Dom money or health, one fresh reviewer may read the claim table against its sources before you answer. That is a choice, not a default. Never for a health drop: health content gets no outside review.

## 6. Answer

Read [plain-answer.md](plain-answer.md). The shape is the quick read's, with a claim table:

```
Deep intake (<why>) · Evidence: <level> · Lens: <lens>

1. What it says: the claim, then the plain steps it comes down to.
2. How we know: the evidence level, what was checked, what was not.
3. What holds up:
   | Claim | Class | Primary source (its date) | Checked |
4. So what for Dom: the lens paragraph.

Receipts: the link, the page, the daily line's file.
```

## 7. File it as a page

Decide whose it is (habit 0), as for a quick read, and find HQ the same way (SKILL.md, step 4). An unclear owner still means: write nothing, ask Dom.

- **It fits no workspace:** the evidence folder goes to HQ's `intakes/YYYY-MM-DD-short-name/`, and the page is `intake.md` in that folder.
- **It fits a workspace:** read its `AGENTS.md` first. The evidence goes where it keeps raw sources, and the page follows its own page format and its walls. Its format wins over the one below.
- **Health:** only ever in `health\`, under its walls: no dose, no start date, no mix. The evidence and the page go under `health\`, never HQ's `intakes/`: in the health section the drop fits, else in health's `intakes\` section, without asking Dom (SKILL.md, step 4). The line goes in health's own `daily/` and names files, not symptoms. HQ's log gets nothing.
- **An HQ session writing into a workspace** says so in that workspace's `daily/` line ("HQ session").

The page in HQ:

```
# <Title> (<creator>)

Updated YYYY-MM-DD · Sources: <link without tracking>, the evidence folder, <each primary source>

Deep intake (<why>) · Evidence: <level> · Lens: <lens>

## In one paragraph
## What it says          (the claim and its plain steps)
## What holds up         (the claim table)
## So what for Dom
## Who said it           (uploader, publisher, speaker, employer; the segment map if it was stitched)
## Receipts              (evidence files, the dates checked)

Related: <other pages, if any>
```

Then the ingest habit, in order:

1. Write the page.
2. Update any other page the intake changes (an open item, a related page). Bump each one's `Updated` date.
3. In a workspace with `CONTEXT.md`: update "Where we are" if the headline changed, and the `Last ingest` line.
4. Add one `daily/` line that names the page:

```
- 14:05 Deep intake (money): <creator>, "<title>" (<link>). Evidence: <level>. <The verdict in one sentence> · intakes/2026-11-17-short-name/intake.md
```

Keep the transcript, the key frames, the contact sheet and the clean metadata. Media and audio files stay out of git; delete the temp media folder once the page is written.

## "Keep" after a quick read

Dom says "keep" (or "save it", "make it a page") after a quick read. Write the page from the quick read you already gave and its filed evidence folder. Do not run `fetch.py` again and do not download anything. Find the folder from the quick read's receipts or its `daily/` line. The page goes where that folder was filed, in that place's format (step 7): beside it in HQ's `intakes/`, or in the workspace by its own `AGENTS.md`, and a health drop stays in `health\`.

- The page says `Quick read, kept` where a deep page says `Deep intake`. Its claim table holds only the checks the quick read made; do not add dates or sources you did not check.
- Then the ingest habit as in step 7. The quick read's `daily/` line stays; the new one is `- HH:MM Kept: <creator>, "<title>" · <page path>`.
- Offer to dig in if a claim is still unchecked.


