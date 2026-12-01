"""Review pack for a walkthrough video: a contact sheet (one labeled frame per captioned step) plus the
caption list, and the brief for ONE blind privacy review. Nothing here is specific to any project."""
import json
import math
import os
import subprocess
import tempfile
import textwrap
from pathlib import Path

COLS, TILE_W, PAD = 3, 640, 8
LABEL_H = 108  # room for the 3-line label above the frame, so it covers nothing the privacy review must see
SHEET = "contact-sheet.png"
BRIEF = "review-brief.md"
REVIEW = "review.md"
FILES = (SHEET, BRIEF, REVIEW, "review-codex.md")  # outputs to clear before a new run
# shortcut: Windows font path hardcoded for the Windows PC; elsewhere ffmpeg falls back to fontconfig
FONT = "fontfile='C\\:/Windows/Fonts/arialbd.ttf':" if os.name == "nt" else ""


def _ff(cmd, cwd):
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=120, cwd=cwd)
    if r.returncode != 0:
        raise OSError(f"ffmpeg failed: {r.stderr.strip()[-400:]}")


def build(ffmpeg, mp4, caps, out):
    """One frame per caption at its midpoint, labeled 'step N: caption', tiled into contact-sheet.png.
    Returns the report.json entry."""
    if not caps:  # shortcut: only captioned steps get a tile; with none there is nothing to review, so no pack
        return None
    mp4, out = Path(mp4).resolve(), Path(out).resolve()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:  # cwd here keeps drawtext paths relative
        for n, c in enumerate(caps, 1):
            label = f"{c['index']}. " + c["caption"]
            Path(tmp, f"l{n:03d}.txt").write_text("\n".join(textwrap.wrap(label, 48)[:3]), encoding="utf-8")
            vf = (f"scale={TILE_W}:-2,pad=iw:ih+{LABEL_H}:0:{LABEL_H},"
                  f"drawtext={FONT}expansion=none:textfile=l{n:03d}.txt:x=w-tw-10:y=10:fontsize=22:"
                  "fontcolor=white:box=1:boxcolor=black@0.8:boxborderw=8")
            mid = c.get("still", (c["start"] + c["end"]) / 2)  # panel mode can pick the moment
            _ff([ffmpeg, "-y", "-loglevel", "error", "-ss", f"{mid:.3f}", "-i", str(mp4), "-frames:v", "1",
                 "-vf", vf, f"t{n:03d}.png"], tmp)
        rows = math.ceil(len(caps) / COLS)
        _ff([ffmpeg, "-y", "-loglevel", "error", "-framerate", "1", "-i", "t%03d.png", "-frames:v", "1",
             "-vf", f"tile={COLS}x{rows}:padding={PAD}:margin={PAD}:color=gray", str(out / SHEET)], tmp)
    return {"contact_sheet": SHEET, "captions_txt": "captions.txt", "tiles": len(caps)}


BRIEF_TEXT = """# Review brief: privacy only

You are a fresh, blind reviewer. You have NOT seen the app, the steps file or the video. You get only:
- `{sheet}`: one frame per step ({n} tiles, left to right, top to bottom). Each tile is labeled with the step number and its caption.
- the caption list below (also in `captions.txt`, with times).

Read the contact sheet image, then answer one question for each step. Write plain words, no jargon.

## The one question
Is anything private visible in the frame or its caption?
- Flag anything that looks real: names, emails, phone numbers, IDs, addresses. Test data is plainly fake, such as `Test Client 01`. A realistic name counts as real, even if someone made it up.
- Flag every computer user path (such as `C:\\Users\\somename\\...` or `/Users/somename/...`), even if the name looks fake.
Judge nothing else about the frames.

## What to write
Write `{review}` in this folder:
- first line: `PASS` (nothing private) or `FIX` (something private)
- then one line per problem: `Step N: what is private, in plain words`
- finish with one sentence naming any part of a frame too small to read, or say none.
Report problems only. Do not praise, and do not edit any file other than `{review}`.

## Caption list
{caps}
"""


def write_brief(out):
    out = Path(out)
    report = json.loads((out / "report.json").read_text(encoding="utf-8"))
    pack = report.get("review_pack")
    if not pack:  # a failed or test-mode run has no pack
        raise ValueError("no review pack in report.json: only a passed video run makes one")
    caps = (out / pack["captions_txt"]).read_text(encoding="utf-8")
    (out / BRIEF).write_text(BRIEF_TEXT.format(sheet=pack["contact_sheet"], n=pack["tiles"], review=REVIEW,
                                               caps=caps), encoding="utf-8")
    pack.update(review_brief=BRIEF, review=REVIEW)  # review.md is written by the reviewer; absent until then
    (out / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return out / BRIEF


def codex_second_opinion(out):
    """Optional, text-only: the brief + caption list (no image) to codex, read-only. Returns the output path."""
    out = Path(out)
    text = (out / BRIEF).read_text(encoding="utf-8") + "\n(Text-only second opinion: you cannot see the image. " \
        "Judge only whether the captions show anything private. Reply in plain words, problems only.)\n"
    r = subprocess.run(["codex", "exec", "-m", "gpt-6-astra", "--sandbox", "read-only", "-"], input=text,
                       capture_output=True, text=True, timeout=600, encoding="utf-8")
    dest = out / "review-codex.md"
    dest.write_text(r.stdout if r.returncode == 0 else f"codex failed ({r.returncode}): {r.stderr[-400:]}\n",
                    encoding="utf-8")
    return dest


def review_cmd(args):
    out = Path(args.out)
    try:
        brief = write_brief(out)
    except (OSError, ValueError) as e:
        print(f"cannot prepare review: {e}")
        return 2
    print(f"review brief: {brief}")
    if args.codex:
        try:
            print(f"codex second opinion: {codex_second_opinion(out)}")
        except (OSError, subprocess.TimeoutExpired) as e:
            print(f"codex second opinion failed: {e}")
    return 0
