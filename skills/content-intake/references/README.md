# References

Each file here loads only when SKILL.md or another reference sends you to it. `check_refs.py` fails if a cited file is missing and flags a file nobody cites.

## The references

| File | Read it when |
| --- | --- |
| [deep-intake.md](deep-intake.md) | "Dig in", money, health or a real decision rides on the drop, or Dom says "keep" |
| [attribution-and-reuploads.md](attribution-and-reuploads.md) | A repost, a shortened re-upload, a stitched clip, or credit given by a speaker's employer |
| [interpretive-intake.md](interpretive-intake.md) | An idea or culture post: the idea lens |
| [plain-answer.md](plain-answer.md) | Before sending a deep intake's answer |
| [webpages-and-articles.md](webpages-and-articles.md) | The drop is a webpage or an article, also one behind a paywall or gone |
| [documents-and-pdfs.md](documents-and-pdfs.md) | The drop is a PDF, also a scan |
| [images-and-carousels.md](images-and-carousels.md) | The drop is an image post, a carousel or an image file |
| [reading-frames.md](reading-frames.md) | A silent clip, or a clip that reads a list aloud |
| [blocked-downloads.md](blocked-downloads.md) | A download fails (`caption and page text only` or `nothing retrieved`), or a page will not give its text: diagnose, then the fallback ladder |
| [official-sources.md](official-sources.md) | A blocked podcast clip or episode (the RSS feed), or a blocked investor page (SEC EDGAR) |

## What happened to the old Hermes files

From `content-source-intake` 2.5.16 (Hermes main copy, `references/`). Each later ticket adds the rows it ports. A file not listed here has not been sorted yet.

| Old file | Verdict | Now | Why |
| --- | --- | --- | --- |
| `stitched-social-video-attribution-and-evidence.md` | merge | `attribution-and-reuploads.md` | Same job as the re-upload file: who made which part. The hash-bound review and the Grok receiver steps are dropped (no longer a default, spec #51). |
| `retimed-social-reuploads-and-editorial-framing.md` | merge | `attribution-and-reuploads.md` | The runtime-offset test and the speaker-or-uploader check are kept, short. Hashes and byte counts dropped. |
| `interpretive-intake-and-user-hypothesis-research.md` | keep | `interpretive-intake.md` | It is the idea lens. Rewritten short; the platform-pilot and audience-study detail cut to one line. |
| `user-facing-intake-closeout.md` | keep | `plain-answer.md` | The answer-first rule and its checks. Command Center publishing and the push-before-reply gate are dropped (spec #51). |
| `instagram-carousel-and-source-recovery.md` (its "Recover a claimed primary source" and "Evidence-strength check" parts) | keep, split | `webpages-and-articles.md`, `documents-and-pdfs.md`, `fetch_text.py` | The Google News and Wayback chain: the script now does the Wayback part; Google News is a short manual step. The report-strength check is one line in the documents file. The carousel half: see the next row. |
| `instagram-carousel-and-source-recovery.md` (its carousel half: recovery, transcription, claim-ledger) | keep, split | `fetch.py`, `images-and-carousels.md` | The "No video formats found" retry and the slide-count check are now in the script. Slide-by-slide reading, literal citations, the three claim surfaces, the teaser check and the date rule are kept, short. The second OCR pass and the exact-snapshot reviewer are dropped (no longer a default, spec #51). |
| `carousel-contact-sheet-and-structured-review-receipts.md` | merge | `fetch.py`, `images-and-carousels.md` | The sheet's rows come from the slide count, so the last row is never cut off: now how the script works. "The sheet is for finding your way, not for quoting" is one line. The reviewer-receipt half is dropped with the hash-bound review (spec #51). |
| `silent-visual-showcase-reels.md` | keep | `reading-frames.md`, `fetch.py` | "No audio stream: no audio file and no ASR" is now the script; its frames are full size. The visual transcript, exact-frame seeking, word-by-word captions and OCR as a guide are kept, short. The dependency spike and the hash package are dropped: the tool lens covers the first, spec #51 the second. |
| (old SKILL.md listicle rule, "Reels that read a numbered list aloud") | keep | `reading-frames.md` | The list comes from the frame where it is fully on screen, one crop per column, not from the transcript. |
| `social-and-dynamic-page-evidence-sanitization.md` | merge | `fetch_text.py`, `webpages-and-articles.md` | "Never keep raw dynamic HTML" and "allowlist, do not redact" are now how the script works. The hash and review-gate steps are dropped (spec #51). |
| (old SKILL.md "Webpage or article" and "Document or PDF" router lines, step 2) | merge | `webpages-and-articles.md`, `documents-and-pdfs.md` | Canonical URL, date, text and outbound links for a page; the original file, text, OCR and page citations for a document. |
| (old SKILL.md step 2, "For video, use this fallback order", items 1 to 10) | keep | `blocked-downloads.md` | The ladder: diagnose, official cross-post, browser profile, browser playback with sampled frames, podcast RSS, unaffiliated reposts last. The quick-read cap and "never show a signed link" are kept. The residential relay (item 7) and the CDN-link editing (item 10) are dropped: see the relay row, and signed links are never handled by hand now. |
| `official-cross-post-video-recovery.md` | merge | `blocked-downloads.md`, rung 2 | Same creator, same recording, runtime close: kept in three lines. The X API field list and the stronger-model re-transcription are dropped as too narrow for every drop. |
| `browser-profile-media-recovery.md` | merge | `blocked-downloads.md`, rungs 3 and 4 | Let yt-dlp read the profile in place, never export cookie values; read the video's facts in the page. The visual-curation guard is dropped: it belongs to the parked frame-curation method. |
| `youtube-anti-bot-transcript-recovery.md` | merge | `blocked-downloads.md`, step 1 | The oEmbed check and "name the failure before the workaround" are the diagnose step. The `ytInitialData` scraping is dropped: page facts come from the script's metadata. |
| `official-podcast-rss-source-resolution.md` | keep | `official-sources.md`, "Podcast" | The Apple lookup, feed, episode match and window steps, short. What a feed and a window can and cannot prove is kept. Clip hashes dropped (spec #51). |
| `issuer-ir-cloudflare-to-sec-edgar.md` | keep | `official-sources.md`, "SEC EDGAR" | CIK, filing list, archive path, release versus call transcript. Rewritten short; the Python probe is replaced by three links. New: the archive needs a named contact in the User-Agent (`INTAKE_SEC_UA`, asked of Dom), checked 2026-11-17. |
| `youtube-residential-relay-and-exact-snapshot-acceptance.md` | drop | (none) | A relay is not in the #63 ladder, and the hash-bound acceptance is no longer a default (spec #51). It stays in the archived Hermes copy. |
| `authenticated-instagram-cdp-recovery-and-evidence-review.md` | park | (none) | The Mac-only copied-cookie-database trick. Rung 3 reads a profile in place instead. It stays in the archived Hermes copy, to port only if Dom needs it. |
| (old SKILL.md steps 6, 7 and 8) | merge | `deep-intake.md` | Rebuild the claim, check it at primary sources with dates, judge old posts at both dates. Step 8's system audit is now the tool lens only. |


