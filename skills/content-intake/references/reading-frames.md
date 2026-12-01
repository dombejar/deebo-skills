# Reading from frames

Read this for a silent clip (the evidence line says `silent`), or a clip that reads a list aloud. It adds to SKILL.md's step 2.

## A silent clip

The script made no audio file and no transcript. The read comes from the frames, so they are saved full size in `frames/`.

1. Look at `contact-sheet.jpg` to map the segments: where the scene or the on-screen text changes.
2. Open each segment's frame at full size. The frames are evenly spaced, one every 4 seconds and at most 16, so text that is on screen for a short time can be missing. Take more frames where you need them (below).
3. Write a visual transcript, one line per segment: `[m:ss-m:ss] the literal on-screen text | what is shown`. Call it a visual transcript, never a transcript.
4. For each segment, also say what the frames cannot show. A polished screen shows that something was drawn. It does not show that it works.
5. Keep the caption's terms, the labels on screen and your own words apart. Do not merge them into one model.

## Take a frame at an exact time

```
ffmpeg -i <media> -ss <seconds> -frames:v 1 -q:v 2 <file>.jpg
```

Put `-ss` after `-i`: that decodes to the exact frame. Before `-i` it is faster but can land on an earlier frame. For a short window, this gives four frames a second:

```
ffmpeg -i <media> -ss <start> -t <seconds> -vf fps=4 -q:v 2 <name>-%02d.jpg
```

Use that for captions that show one word at a time. Then the sequence of frames, not one frame, supports the phrase.

If a frame does not show the text you expected, its time is wrong. Take another frame. Never quote from a guess.

On Windows, `<this skill folder>/ocr.ps1 <image>` reads the text in an image into `<image>.txt`. Use it to find text quickly, then check every quoted line on the frame itself.

## Not really silent?

The script takes a video with its sound when the site offers both. If it says silent and Dom says the post plays with sound, the site gave the script a version with no sound track. Say "the download had no sound track", not "the post is silent". `yt-dlp --ignore-config --no-cookies --list-formats "<link>"` shows which versions carry audio.

## A clip that reads a list aloud

Take the list from the frame where the whole list is on screen, often the last one. Do not take it from the transcript: fast speech garbles terms ("item potency" for idempotency). Crop each column on its own at full size. One crop of a tall frame can cut off a second column, and you will not see what is outside the crop.


