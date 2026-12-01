# Official sources for blocked drops

Read this from [blocked-downloads.md](blocked-downloads.md), rungs 5 and 6. Each source here is the publisher's own. Say in "How we know" what the source can prove and what it cannot.

## Podcast

Use it for a podcast clip or episode that will not download: a Spotify link (copy-protected), a blocked YouTube simulcast, or a social clip cut from an episode.

1. **Name the show and the episode.** Take them from the page, the clip's caption, or the YouTube oEmbed check. Write down the title, the date and the runtime the page shows.
2. **Find the feed.** Apple's public lookup needs no sign-in:
   - by name: `https://itunes.apple.com/search?term=<show name>&entity=podcast&limit=5`
   - by Apple ID (the `id…` number in a `podcasts.apple.com` link): `https://itunes.apple.com/lookup?id=<id>&entity=podcast`

   Take `feedUrl` from the result whose `artistName` and `collectionName` match the show. The show's own site often links the same feed; that confirms it. The feed can sit on a host that is not the show's (a hosting service, a relay). Then the episode facts in step 5 must match, and "How we know" says the feed was not confirmed from the show's site.
3. **Match the episode in the feed.** Fetch the RSS and find the `<item>` whose title and date match. Write down its `guid`, `pubDate`, `itunes:duration`, its episode page (`<link>`) and any chapters in its description. Keep its audio link (`<enclosure url=…>`) out of the reply and the `daily/` line. Cite the episode page.
4. **Get the audio window.** Download the enclosure to a new temp folder, never the evidence folder. Cut the part you need, then run the usual script on the cut:
   ```
   curl -L -s -o "<temp folder>/episode.mp3" "<enclosure link>"
   ffmpeg -ss <start> -i "<temp folder>/episode.mp3" -t <length> -vn "<temp folder>/window.mp3"
   python -I <skill folder>/fetch.py "<temp folder>/window.mp3" --out "<evidence folder>"
   ```
   A quick read takes one window of about 10 minutes: where the clip sits (find it from the clip's own words, or a chapter), or the opening if the drop is a whole episode. A deep intake transcribes what the claim needs, or the whole episode. For audio, `Failed: frames: no video stream` is expected.
5. **Check that it is the same thing.** The feed's show, title and date match the page. The runtime is close to the page's. For a clip, its words appear in the window's transcript.

**What it proves:** the publisher, the show, the episode's title, date and runtime, and the exact words in the window you transcribed.
**What it cannot prove:** anything outside the window. Never write "the full episode says" from a window. The feed's description and chapters are the publisher's summary, not a transcript. It cannot prove what a social uploader added: their caption, their cut, their music.

Evidence line: `full media and transcript of the official audio, <start> to <end> of <episode runtime>`, plus the rung, as in [blocked-downloads.md](blocked-downloads.md).

## SEC EDGAR

Use it when a claim rests on a public company's results, guidance or filed presentation, and the company's investor page or PDF is blocked. First let `fetch_text.py` try the page and its archived copy (see [webpages-and-articles.md](webpages-and-articles.md)). Use EDGAR when that comes back thin, old, or not the document the claim needs.

Steps 1 to 3 need no contact address. Fetch each link with a plain tool name as User-Agent (checked 2026-11-17), in Git Bash:
```
curl -s -A "content-intake research tool" "<link>"
```

1. **Find the company's CIK** (its SEC number). `https://efts.sec.gov/LATEST/search-index?keysTyped=<company name>` lists names with tickers; the CIK is the `_id`.
2. **List its filings.** `https://data.sec.gov/submissions/CIK<CIK, zero-padded to 10 digits>.json`. In `filings.recent`, pick the filing by form, `reportDate` and description, not just the newest one. A US company files results on `8-K`, a foreign one on `6-K`. Annual reports are `10-K` or `20-F`.
3. **Reported numbers** from a 10-K, 10-Q or 20-F: `https://data.sec.gov/api/xbrl/companyfacts/CIK<10 digits>.json` gives each figure with its period, unit, form and filing date.
4. **The filed document itself** (a results release, usually exhibit `EX-99.1`; a deck, `EX-99.2`) sits in the archive: `https://www.sec.gov/Archives/edgar/data/<CIK, no leading zeros>/<accession number, no dashes>/`. Its `index.json` lists the files. The archive refuses a request whose User-Agent does not name a person and a contact address. Use `INTAKE_SEC_UA` from the environment. If it is not set, stop and ask Dom which contact to use. Never put his address in on your own. Then, in Git Bash (in PowerShell, use `curl.exe` and `$env:INTAKE_SEC_UA`):
   ```
   curl -s -A "$INTAKE_SEC_UA" -o "<temp folder>/filing.htm" "<archive link to the exhibit>"
   python -I <skill folder>/fetch_text.py "<temp folder>/filing.htm" --out "<evidence folder>"
   ```
   Cite the archive link, the accession number and the filing date.

Keep requests few: the SEC blocks a fast run of them for ten minutes.

**What it proves:** the figures and the prepared guidance as the company filed them, on that date, with their units, periods and qualifiers ("expects", ranges, currency).
**What it cannot prove:** what an executive said on the call, the Q&A, or a motive. A release is not a call transcript. Look for the company's own webcast or transcript separately, or mark that part not checked. A filing list alone proves a filing exists, not what it says.

Evidence line: the level `fetch_text.py` gives on the exhibit, plus `from SEC EDGAR (<form>, filed <date>; the investor page was blocked)`.


