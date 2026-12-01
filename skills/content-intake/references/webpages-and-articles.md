# Webpages and articles

Read this when the drop is a webpage, a blog post, a news article or any other page of text. It replaces steps 1 and 2 of SKILL.md. Steps 3 and 4 (answer, file) stay the same.

## Step 1: get the text

```
python -I <skill folder>/fetch_text.py "<link>"
```

It makes a temp evidence folder (or use `--out <folder>`) and prints its path. The last line it prints is the evidence line, for example `Evidence: full page text (2725 words). Failed: none.`

In the evidence folder:

- `text.md`: the page's text. The page's own headings are kept as markdown headings.
- `metadata.json`: the canonical URL, title, author, site, published and modified dates, the outbound links in the body, where the text came from, the evidence level and what failed.

The raw HTML is not saved, because it can hold session state. Do not use a web-fetch tool to read the drop itself: it gives a model's summary, not the page's text. A web-fetch tool is fine for checking a claim at its source.

| Evidence level | Means |
| --- | --- |
| full page text | The live page came back with its full text. |
| archived page text | The live page was blocked, behind a paywall, gone or redirected away. The text is from the Internet Archive's newest capture. The evidence line gives the capture date. |
| partial page text (paywall or block, no archived copy) | Only part of the page came back, and the archive has no better copy. Say what is missing. |
| nothing retrieved | Nothing came back. Read [blocked-downloads.md](blocked-downloads.md). If nothing there fits, say so and stop. |

## When the live page fails

The script tries the archive by itself when the page gives an HTTP error, is unreachable, has fewer than 150 words, is marked "not free to read", or sends a deep link to a home or section page without the article's name in its address (a closed site that sends old links to its front page).

- Never fill the gap with another site's summary of the article. An archived copy of the article itself is the fallback.
- An archived read says so in its first line, with the capture date: "Evidence: archived page text (Wayback capture 2026-04-02)". The script's line gives the same facts as "(3307 words; from the Wayback capture 2026-04-02)". The article may have changed since that date.
- **A Google News link** (`news.google.com/...`): open it in a browser to reach the publisher's page, then run the script on the publisher's link. If you have only a headline, search Google News RSS for the publisher, title and date: `https://news.google.com/rss/search?q=<headline>&hl=en-US&gl=US&ceid=US:en`. Check that the domain and the title match before you use the link.
- **The archive has no copy** of the exact link: try the link with and without `www.`, and with and without its last `/`. Search the archive yourself: `https://web.archive.org/cdx/search/cdx?url=<link>&output=json&filter=statuscode:200`.
- **A company's investor page** that is blocked, or whose archived copy is thin or old: the filed document is on SEC EDGAR. Read [official-sources.md](official-sources.md), "SEC EDGAR".
- **A PDF linked from the page** (a report, a study) is a document. Run the script on its link, and read `documents-and-pdfs.md`.

## Step 2: read it

- Read the whole of `text.md`. The claim comes from the article, not from its headline or its social post.
- Keep the author, the publication and the people quoted apart. A quote from someone at X is not X's view.
- Follow the outbound links in `metadata.json` that back the main claims. They are the primary sources to check first.
- Use the published date to judge the claim as it stood then, and the modified date to see if it was updated.

## Citations

Cite a page by its section: the heading the text sits under, for example `(§ "What are agents?")`. When a section is long, add a link with a text fragment, so the browser scrolls to the words: `<canonical URL>#:~:text=<first four or five words>`. For an archived read, link the capture (`archive_url` in `metadata.json`), not the dead page.


