# Documents and PDFs

Read this when the drop is a PDF, or a link to one. Other document types (Word, EPUB) are not built yet: say so, and ask Dom if you should read the file by hand. This file replaces steps 1 and 2 of SKILL.md. Steps 3 and 4 (answer, file) stay the same.

## Step 1: get the text

```
python -I <skill folder>/fetch_text.py "<link or file>"
```

It makes a temp evidence folder (or use `--out <folder>`) and prints its path. The last line it prints is the evidence line, for example `Evidence: full document text (15 pages). Failed: none.`

In the evidence folder:

- `original.pdf`: the original file, unchanged.
- `text.md`: the text, with a `[p. N]` line before each page. A page read by OCR is marked `[p. N, OCR]`.
- `metadata.json`: the title, author, created and modified dates, page count, the document's outline (its bookmarks), the pages read by OCR, the evidence level and what failed.

A link that fails falls back to the Internet Archive's newest capture, as for a webpage. The evidence line then says "from the Wayback capture" and its date.

It needs PyMuPDF in the Python that runs it. The machine's profile in HQ's `machines/` says where it is.

| Evidence level | Means |
| --- | --- |
| full document text | Every page has a text layer. |
| document text, partly or wholly by OCR | Some or all pages had no text layer (a scan), so they were read by OCR. The evidence line says how many. |
| partial document text (some scanned pages unread) | Some pages are scans that OCR could not read. `unread_pages` in `metadata.json` lists them. Read their images yourself, or say they were not read. |
| document with no text layer, OCR failed | A scan, and OCR did not run. "Failed" says why. |
| nothing retrieved | Nothing came back, the file would not open, or it is not a PDF. Say so and stop. |

## OCR

A page with less than 25 characters of text is treated as a scan. The script renders it to an image and reads it with Windows' built-in OCR. The page images go to a temp folder that the script prints, never to the evidence folder.

- Say it in the answer: "Pages 1 to 4 were read by OCR." OCR makes errors, mostly in numbers, names and small print.
- Before you quote a number, a name or a table from an OCR page, look at that page's image and check it.
- Fix clear OCR errors in your analysis ("inforrnation" for "information"), and say you did. Leave `text.md` as it is.
- OCR runs only on Windows. On another machine the level is "document with no text layer, OCR failed". Then read the page images yourself and say so: "read from page images, no OCR".
- Delete the temp page-image folder once the read is filed.

## Step 2: read it

- Read the whole text, or for a long document, the outline, the summary and every section the claim depends on. Say which pages you read.
- Keep the author, the publisher and the people who paid for it apart. A report by a vendor about its own product is the vendor's claim.
- A report can be real and still weak evidence. Check what it says about its method: how many cases, how they were picked, what was measured.

## Citations

Cite a document by page: `(p. 4)`. For a document with a link, the link `<link>#page=4` opens that page in most browsers. Quote the exact sentence for a number or a method claim.


