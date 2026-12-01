# Attribution, re-uploads and stitched clips

Read this when an upload may be a repost, a shortened re-upload of a longer talk, or several clips stitched into one. Also when a caption credits a company only because a speaker works there.

## Keep five identities apart

- the uploader (who posted this copy);
- the original account the media came from;
- the publisher or provider (the show, the course, the channel);
- the speaker, host or guest;
- the speaker's employer.

"Taught by someone at X" is never "published by X". A clip can be real and useful while its caption's credit is false.

A burned-in handle that differs from the uploader may be the same person after a rename. Compare the display name, the profile, the caption ("reupload"), old-handle search results and the visual style. If they agree but the first post cannot be found, say "likely a self-re-upload after a handle change" and name what is missing.

## Is it stitched?

1. Look at the contact sheet for jumps in set, aspect ratio, captions style, logos or speakers.
2. Search the transcript for a second welcome, a second introduction, a sponsor read that starts again, or a topic that restarts.
3. Take frames just before and after each suspected join (`ffmpeg -ss <s> -i <media> -frames:v 1 <file>.png`).
4. Trace each part on its own: title cards, an exact quote, speaker handles, the official channel's post, runtime matches.
5. Write the segment map before you judge the content:

| Start-end | Original title | Publisher | Channel | Speakers | Date | Link | How sure |
|---|---|---|---|---|---|---|---|

## A shortened re-upload of one long source

A re-upload often cuts the intro and the ads but keeps the original chapter times. Then a real chapter label looks fake.

1. Find the original: publisher, title, date, speakers, link and official runtime.
2. Check that the re-upload is one continuous cut (same people, same set, the transcript runs on).
3. Offset = official runtime minus re-upload runtime. That is a guess, not proof.
4. Check at least three chapters at both places: the literal time in the re-upload, and the time minus the offset. If the topics land in order at the corrected times, the offset holds. If the offsets differ, find the cuts and map each piece.

## Speaker or uploader?

Before you quote a caption line as the speaker's, search the whole transcript for its key words, and for the obvious transcription slips of them. Say "the uploader's words, not the speaker's" when they are not in the transcript. For money words, check the direction and the actor: spending is not earning, revenue is not profit.

## What to report, in order

1. The real source and its date.
2. Continuous or stitched.
3. Any runtime cut, and whether the chapter times were left unshifted.
4. Which headline claims are the speaker's and which are the uploader's framing.
5. What is still useful after the correction.

Add the segment map to the intake's page under "Who said it".


