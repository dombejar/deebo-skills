# Blocked downloads

Read this when `fetch.py` ends at `caption and page text only` or `nothing retrieved`, or when `fetch_text.py` cannot get a page's real text. A blocked drop still gets an honest read. A caption guess is never passed off as analysis.

## The rules

- **Diagnose first.** Name why it failed before you pick a way round it. The table below says how.
- **Climb in order.** Take the first rung that fits the diagnosis. Skip a rung only when the table says it does not fit.
- **A quick read caps the effort.** Try at most two rungs, or about five minutes, to get the full media. Then go to sampled frames (rung 4) and label them. Do not spend the turn forcing a download that keeps failing. A deep intake may climb further.
- **Never show a signed media link.** A link the page played (a CDN address with `oh=`, `oe=`, `sig=`, `expires=`, `token=` and the like, or a `blob:` address) stays out of the reply, the evidence folder and the `daily/` line. Quote only its host.
- **Never export cookie values.** No `--cookies <file>`, no cookie jar, no copied cookie value in a command, a file or a reply.
- **Scan before you file.** A rung done by hand writes files the script did not clean. Before you file the evidence folder, and before you send a reply you saved to a file, run `python -I <skill folder>/scan.py <folder or file>`. It must end `0 hits`.

## Step 1: diagnose

Read the `Failed:` part of the evidence line. Then run the cheap check for the site.

| The error says | Diagnosis | First rung to try |
| --- | --- | --- |
| `Private video`, `This account is private`, `login required`, `rate-limit reached or login required` | private or login wall | 3, browser profile, with Dom's say-so. In a quick read, go to 4. |
| `Sign in to confirm your age`, `age-restricted`, Instagram oEmbed `MIN_AGE_ACCOUNT` | age-gated | 3, browser profile, with Dom's say-so. In a quick read, go to 4. |
| `Sign in to confirm you're not a bot`, HTTP 403, 412 or 429, `empty media response` | anti-bot | 2, official cross-post. Not cookies first. |
| `Video unavailable`, `has been removed`, `does not exist`, HTTP 404 | removed | 2, then 7. Say plainly that the original is gone. |
| `Unsupported URL` | the downloader does not know the site | 2, then 4 |
| `[DRM]` (Spotify, most paid streaming) | copy-protected | A podcast: rung 5. Otherwise 2. Never break DRM. |
| A company's investor page or PDF is blocked, or comes back thin | anti-bot on an investor site | 6 |

Cheap checks, with no sign-in:

- YouTube: `https://www.youtube.com/oembed?url=<watch link>&format=json`. 200 means the video exists. 401 means embedding is off. 404 means removed or private.
- Instagram: `https://www.instagram.com/api/v1/oembed/?url=<url-encoded post link>`. `geoblock_required` with `gating_type: MIN_AGE_ACCOUNT` is an age gate, not a removed post. A broken embed (`/p/<id>/embed/`) alone does not prove removal.
- Any page: open it in a browser with no sign-in. A login screen over a playing video is a login wall, not a removal.

## Step 2: the ladder

1. **The plain download.** `fetch.py`, already run. It uses no cookies.
2. **An official cross-post by the same creator.** Search the creator's own other accounts (YouTube, Instagram, TikTok, X, their site) for the same title, the same caption words, or the same date. Check it is theirs (the verified account or a link from their site), and that the runtime is close. Then run `fetch.py` on that link. A multipart thread counts only if the parts add up to the original's runtime.
3. **A browser profile Dom already uses.** Ask Dom first, unless he said so for this drop. Let yt-dlp read the profile in place, and keep its JSON off disk:
   `yt-dlp --ignore-config --cookies-from-browser <chrome|edge|firefox> --no-playlist -o "<new temp folder>/media.%(ext)s" "<link>"`
   Then run `fetch.py` on the downloaded file. Never add `--write-info-json`, `-j` to a file, `--cookies` or `--dump-pages`. Its error output can name the cookie store or a signed link: run `scan.py` on it before you quote it. On Windows, a browser that is open can lock its cookie store, and Chrome's newer encryption can refuse yt-dlp. Then use the browser itself (rung 4) in that profile. Never copy the profile's cookie values anywhere.
4. **Playback in the browser, with sampled frames.** Open the post in a browser: Dom's browser if he said so, or else a fresh one with no sign-in. Close any login pop-up. Find the video's facts without its link (paste in the page's console, or run through the browser tool):
   ```js
   (() => { const v = document.querySelector('video'); return v && {duration: v.duration, width: v.videoWidth,
     height: v.videoHeight, ready: v.readyState, src: !v.currentSrc ? 'none yet' : v.currentSrc.startsWith('blob:') ? 'blob' : new URL(v.currentSrc).host}; })()
   ```
   Then take 8 to 12 frames, evenly spaced (16 for a deep intake). For each time `t`, seek and wait, then take a screenshot of the video:
   ```js
   (async t => { const v = document.querySelector('video'); v.pause(); v.currentTime = t;
     await new Promise(r => v.addEventListener('seeked', r, {once: true})); return v.currentTime; })(<t>)
   ```
   Take each frame at the video's own size (`width` above), not the size it shows on the page: raise the page's zoom or device scale until the screenshot is that wide. A frame at display size is too small to read text on. Save the frames as `frames/frame-01.jpg` and so on in a new evidence folder. Save the post's visible text (caption, creator, date) as `page-text.txt`. Read the frames as [reading-frames.md](reading-frames.md) says.
   The evidence level is **sampled frames + page text, not full audio**. Say how many frames, and the runtime from `duration`. If you did capture the sound (rung 3 worked after all, or the page gave a plain media file you ran `fetch.py` on), use that level instead.
5. **A podcast clip or episode: the official RSS feed.** [official-sources.md](official-sources.md), "Podcast". Try it before rung 3: the publisher's own audio beats a sign-in.
6. **A company's investor page: SEC EDGAR.** [official-sources.md](official-sources.md), "SEC EDGAR".
7. **An unaffiliated repost, last.** Only when every rung that fits has failed. Run `fetch.py` on it. Label every claim from it **secondary**: someone else's copy, which may be cut, sped up or re-captioned. Read [attribution-and-reuploads.md](attribution-and-reuploads.md) first.

If every rung fails, say so: the level reached, each rung tried, and why it failed. Ask Dom for the file or screenshots if the drop matters.

## The answer

The first line names the level and the rung. Examples:

- `Quick read · Evidence: sampled frames + page text, not full audio (12 frames of 0:58; the download failed: unsupported site)`
- `Quick read · Evidence: full media and transcript (runtime 1:02), from NASA's own Instagram cross-post (the Threads download failed)`
- `Quick read · Evidence: full media and transcript of the official audio, 1:02:10 to 1:12:10 of 3:07:41 (Spotify is copy-protected; the publisher's RSS feed)`
- `Quick read · Evidence: full media and transcript (runtime 0:47), secondary: an unaffiliated repost (the original is removed)`

"How we know" says each rung tried and why it failed, in one line. With sampled frames, say what they cannot show: the words spoken, and anything between the frames. Mark a claim that rests on speech as not checked.


