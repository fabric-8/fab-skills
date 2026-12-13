# Optional source adapters

Use a native reader for PDFs, images, recordings and connected services. If the person already provided usable text, read it directly. The methods below are independent. Run examples from the skill folder with Python 3.9 or newer.

## Local material

The local parser reads explicit inputs only. It never follows links or uses the network.

```sh
python3 scripts/sources.py notes.md article.html captions.vtt
python3 scripts/sources.py reading-list.csv records.json bookmarks.jsonl
printf '%s\n' 'When an invoice arrives, match its reference before approval.' | python3 scripts/sources.py --format text -
```

Use UTF-8 input. Saved browser bookmarks in Netscape HTML, ordinary HTML, SRT and WebVTT subtitles, and common title, URL, text, summary and note fields in CSV or JSON are supported. The parser accepts up to 20 files and 8 MiB total. It reports omitted or unrecognized records and marks truncated text. The output window is at most 200 records, 1 MiB of JSON, 12,000 body or cue characters per source and 40 links per record. Split larger inputs into smaller batches or read relevant sections directly.

Use the original filename and record number or cue time for traceability. Keep original links when safe. A title, bookmark or automatically generated summary is a lead. If there is no body, use the linked source only when authorized. Preserve truncation markers. Inspect the original for any missing details.

## Readwise Reader

Only use this client for Reader material. It needs an existing READWISE_TOKEN in the environment. Never print it, store it in a skill or request it in chat. Without access, use an export or excerpt. The helper uses the read-only [Reader document list](https://readwise.io/reader_api) and writes JSON to standard output.

```sh
python3 scripts/reader.py item READER_ID_OR_LINK
python3 scripts/reader.py window 2026-01-01 2026-02-01 --timezone UTC
```

The start date is inclusive and the end date is exclusive in the selected timezone. Windows return metadata and summaries. Inspect relevant items separately. The first chunk lists up to 40 links and a total. Use `item --offset N` with the returned next offset for later chunks. Exclude feed entries, notes and highlights from deliberate save counts.

## Other providers

Use an authorized connector or an export. Map whatever is available to the original reference, title, source body, annotation, summary and page or time anchors. Label unavailable fields as unknown or omit them. No conversion to a provider-specific format is needed. If an adapter requires credentials, keep them in the provider's own local configuration. Never include a live export in a distributable skill.
