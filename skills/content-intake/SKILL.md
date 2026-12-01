---
name: content-intake
description: "Quick read or deep intake of content Dom drops: what it says, how we know (evidence level first), what holds up, and so what for Dom. Use when Dom drops a bare link to a video, Reel, YouTube clip, post, article, webpage or PDF, or a PDF file (the bare drop is the request), asks what it says or whether it holds up, says 'dig in' on a drop, or says 'keep' after a quick read. This is HQ's intake skill: use it, not an older Hermes intake skill. Built so far: video with sound, silent clips, image posts and carousels, articles and webpages, PDFs (OCR for scans), downloads that fail (official cross-posts, sampled frames from the browser, podcast RSS, SEC EDGAR), quick read and deep intake."
---

# Content intake

Dom drops a link. He wants four things in plain words: what it says, how sure we can be, what holds up, and what it means for him. Never explain from the caption alone. Say what was actually checked.

## When it runs

- A bare link with no other words is the request. Run a quick read.
- A link with "what's this?", "is this true?" or "worth it?" is the same request.
- "Dig in" (on a link, or after a quick read) asks for a deep intake. Go deep on your own when money, health or a real decision rides on the drop, and say so in the first line. Read `references/deep-intake.md`.
- "Keep" (or "save it", "make it a page") after a quick read makes that read a page, from the evidence already filed. Do not fetch again. `references/deep-intake.md` says how.
- An empty message, an emoji or a "?" during an intake does not reset it. Go on with the intake, or give the answer again if it is done.
- "Just the audio to Downloads" (or "just the video", "save this") is a file drop, not an intake. Save the file and say where it is. Give no read and write no `daily/` line:
  `yt-dlp --ignore-config --no-cookies -x --audio-format mp3 -P ~/Downloads "<link>"` (leave out `-x --audio-format mp3` for the video).

## What is built

| Drop | State |
| --- | --- |
| Video with sound: a Reel, a YouTube clip, a TikTok, a local clip | Built. Follow the steps below. |
| Silent clip, or a clip that reads a list aloud | Built. Follow the steps below; in step 2, read `references/reading-frames.md`. |
| Article, webpage, blog post (also one behind a paywall or gone) | Built. Read `references/webpages-and-articles.md`: it replaces steps 1 and 2. |
| PDF, a link to one or a file (also a scan) | Built. Read `references/documents-and-pdfs.md`: it replaces steps 1 and 2. |
| Image post, carousel, image file | Built. Follow the steps below; in step 2, read `references/images-and-carousels.md`. |
| A download that fails (private, age-gated, blocked, removed, copy-protected), a blocked podcast or investor page | Built. Read `references/blocked-downloads.md`: diagnose, then climb its ladder. Never pass a caption guess off as analysis. |
| Deep intake ("dig in", or money, health or a real decision rides on it), and "keep" | Built. Read `references/deep-intake.md`. |

## Step 1: get the media

```
python -I <this folder>/fetch.py "<link or file>"
```

It makes a new temp evidence folder (or use `--out <folder>`) and prints its path. The last line it prints is the evidence line, for example `Evidence: full media and transcript (runtime 0:42). Failed: none.`

In the evidence folder:

- `transcript.txt`: one `[m:ss] text` line per spoken segment. Only when the media has an audio stream.
- `audio.wav`: the sound track (git ignores it). Only when there is an audio stream.
- `frames/` and `contact-sheet.jpg`: evenly spaced frames, and all of them on one sheet. A silent clip's frames are full size, since the read comes from them.
- `slides/`, for an image post or a carousel, in place of `frames/`: every slide, full size, in post order. The evidence line says `(slides N of M)`: N saved in full, M in the post.
- `metadata.json`: allowlisted page facts (title, uploader, date, caption, counts), the probed runtime, the streams, the evidence level and what failed. No cookies, signed links or tokens.

The downloaded media file goes to its own temp folder, never the evidence folder. The script prints its path. The runtime comes from the file itself, not from the site.

It needs ffmpeg, ffprobe, yt-dlp, and a Python with faster-whisper. The machine's profile in HQ's `machines/` says where they are. Options: `--model` (the faster-whisper model, default `small`) and `--whisper-python`.

| Evidence level | Means |
| --- | --- |
| full media and transcript | The video was downloaded and its speech transcribed. |
| full media, silent (no audio stream) | The video has no sound track. Read it from the frames. |
| full media, no transcript | There is sound, but no speech came out. "Failed" says why (for example, music only). |
| all images | Every slide of an image post or carousel was saved full size. |
| some images (slides missing) | Some slides were saved. "Failed" names each one that was not. |
| caption and page text only | The media did not download. Only the title and caption are known. Do not answer from this: go to `references/blocked-downloads.md`. |
| nothing retrieved | Nothing came back. Go to `references/blocked-downloads.md`. If every rung fails, say so and stop. |
| sampled frames + page text, not full audio | Reached by hand in a browser, not by the script (`references/blocked-downloads.md`, rung 4). The words spoken were not heard. |

## Step 2: read it

- Read the whole transcript and look at the contact sheet. The claim comes from the media, not the caption, the title or the comments.
- A silent clip has no transcript: write a visual transcript from the full-size frames. A clip that reads a list aloud: take the list from the frame where it is all on screen, not from the transcript. `references/reading-frames.md` says how.
- An image post or a carousel: read every slide file at full size, in order, and check the slide count. `references/images-and-carousels.md` says how.
- Before you quote text that is on screen, check it on a full-size frame or slide: `ffmpeg -i <media> -ss <seconds> -frames:v 1 <file>.png`.
- Fix clear transcription errors in names in your analysis ("Cloud" for "Claude"), and say you did. Leave `transcript.txt` as it is.
- Keep the uploader, the speaker and the speaker's employer apart. "Taught by someone at X" is not "published by X".
- A repost, a shortened re-upload or a stitched clip: read `references/attribution-and-reuploads.md` before you judge it.

## Step 3: answer

Plain words, the answer first, receipts last. The test: take out every path and receipt; the answer must still be useful. This is a quick read's shape; a deep intake's is in `references/deep-intake.md`.

```
Quick read · Evidence: <level from the evidence line>

1. What it says: the creator's actual claim, in two to four sentences.
2. How we know: the evidence level first, then what was checked and what was not. For a carousel, the slide count.
3. What holds up: each main claim, its class, one line of why, and where it sits in the source: [m:ss] for media, [slide N] for a carousel, (§ "heading") for a page, (p. N) for a document.
4. So what for Dom: one or two lines, through the lens below. "Nothing to do; just interesting" is a valid answer.

Receipts: the link, the evidence folder, the daily line's file.
```

Claim classes. Use exactly one for each main claim:

| Class | Use it when |
| --- | --- |
| supported | A primary source or a clear demonstration in the media backs it. |
| useful but not proven | Plausible or worth trying, but no good evidence either way. |
| out of date | It was true when posted, and it is not true now. Give both dates. |
| overstated | Something real is there, but the claim goes further than the evidence. |

A quick read checks claims against what you know, plus a few quick lookups at primary sources. If you did not check a claim, say so.

The "so what" lens follows the topic, not the format. Pick one:

| Topic | Lens |
| --- | --- |
| Tool or build | Compare with what Dom runs today: read the live setup it touches (the machine profile, the skill, the config), not file names. Adopt, adapt, watch or skip. "He already has this" is a valid answer. |
| Money | What it would mean for Dom's money: the numbers as cost, return, risk and time, and who gains if he acts. Name the decision and what to check before it. No buy or sell advice, and open none of his account files for it. |
| Sensitive personal or medical material | What it would mean, and what to ask a clinician. Never a dose, a start date or a mix. File only in the workspace whose walls cover it. |
| Work or career | What it changes for his work: a skill, a move, a pitch, a habit. |
| Idea or culture | The argument, its best point, its weak point, and what to carry forward. Not a system audit. Read `references/interpretive-intake.md`. |
| Nothing fits | "Nothing to do; just interesting." |

## Step 4: file it

"HQ checkout" here means `$HQ_ROOT` (or a walk up from the current working directory to a tree with a `charts/` folder). `$HQ_ROOT` must be an HQ checkout, not this skill folder. The workspaces sit inside that checkout. If it has no workspace folders, a drop that fits a workspace is a question for the operator, not a write.

Decide whose it is first: match the drop against each workspace's `WORKSPACE.yaml` entity.

- **It is sensitive personal or medical material.** It goes only to the workspace whose walls cover it, even as a quick read. If it fits none of that workspace's sections, it goes in that workspace's intakes section. Shared inboxes get nothing.
- **It fits another workspace.** Move the evidence folder to where that workspace keeps raw sources (its `AGENTS.md` says where). Add one line to that workspace's `daily/`. If you are a session in the target tree, the line says so.
- **It fits no workspace.** Move the evidence folder to the target tree's `intakes/YYYY-MM-DD-short-name/`. Add one line to that tree's `daily/`.
- **The owner is unclear.** Write nothing. Give the read, then ask Dom one question with your recommendation.

The daily line, in the log's usual form (`- HH:MM text · paths`):

```
- 14:05 Quick read: <creator>, "<title>" (<link without tracking>). Evidence: <level>. <The gist and the verdict in one sentence> · intakes/2026-11-17-short-name/
```

Media files never go into git. Once the read is filed, delete the temp media folder the script printed. Commit nothing; the workspace's normal habits apply.

A deep intake, or a quick read Dom says "keep" to, becomes a page plus HQ's ingest habit: `references/deep-intake.md`, step 7.

## Never

- Never save or show cookies, signed media links or tokens. The script runs yt-dlp with no cookies and keeps only allowlisted metadata. Never export cookie values, even from Dom's own browser. An evidence folder a fallback touched by hand passes `python -I <this folder>/scan.py <folder>` before it is filed.
- Never pass a caption guess off as a watched video.

## References

`references/README.md` lists each reference, when to read it, and what happened to each old Hermes file it came from.

## Checks

- `python -I <this folder>/check_refs.py`: fails if the skill cites a file that does not exist, and flags references nobody cites.
- `python -m pytest` in `<this folder>/tests`: the video script on two clips made at test time (one with speech, one silent) and on made-up carousels, the text script on a page, a PDF, a scan and a faked archive fallback, the credential scan, and the reference check.
- `python -I <this folder>/scan.py <folder or file>`: fails on a signed media link, a cookie, a key or a token in any text file, and never prints the secret.


