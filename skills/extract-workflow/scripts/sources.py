"""Normalize explicit local evidence files or stdin as JSON. No network access."""

import argparse
import csv
from html.parser import HTMLParser
import io
import json
from pathlib import Path
import re
import stat
import sys
from urllib.parse import urljoin, urlsplit

FORMATS = {
    ".txt": "text", ".text": "text", ".md": "markdown", ".markdown": "markdown",
    ".html": "html", ".htm": "html", ".srt": "srt", ".vtt": "vtt",
    ".json": "json", ".jsonl": "jsonl", ".ndjson": "jsonl", ".csv": "csv",
}
MAX_INPUT_BYTES = 8 * 1024 * 1024
MAX_OUTPUT_BYTES = 1024 * 1024
MAX_INPUTS = 20
MAX_SOURCES = 200
MAX_BODY = 12000
MAX_FIELD = 2000
MAX_LINKS = 40


def http_url(value, base=None):
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not value or len(value) > 2048 or re.search(r"[\x00-\x20\x7f\\]", value):
        return None
    try:
        url = urljoin(base, value) if base else value
        parsed = urlsplit(url)
        if (len(url) <= 2048 and parsed.scheme in {"http", "https"} and parsed.hostname
                and parsed.username is None):
            return url
    except ValueError:
        pass
    return None


class SavedHTML(HTMLParser):
    hidden_tags = {"script", "style", "template", "noscript", "iframe", "svg"}
    blocks = {"article", "blockquote", "br", "dd", "div", "dl", "dt", "h1", "h2", "h3",
              "h4", "h5", "h6", "hr", "li", "main", "p", "pre", "section", "tr"}

    def __init__(self):
        super().__init__()
        self.parts = []
        self.title = []
        self.raw_links = []
        self.anchor = None
        self.hidden = []
        self.in_head = False
        self.in_title = False
        self.in_pre = False
        self.base = None
        self.canonical = None
        self.bookmarks = False

    def handle_decl(self, decl):
        self.bookmarks = decl.lower() == "doctype netscape-bookmark-file-1"

    def handle_starttag(self, tag, attrs):
        if tag in self.hidden_tags:
            self.hidden.append(tag)
        if self.hidden:
            return
        attrs = dict(attrs)
        if tag == "head":
            self.in_head = True
        if tag == "title":
            self.in_title = True
        if tag == "base" and self.base is None:
            self.base = attrs.get("href")
        if tag == "link" and "canonical" in (attrs.get("rel") or "").lower().split():
            self.canonical = attrs.get("href")
        if tag == "a":
            self.finish_anchor()
            self.anchor = (attrs.get("href"), [])
        if tag in self.blocks:
            self.parts.append("\n")
        if tag == "pre":
            self.in_pre = True

    def handle_endtag(self, tag):
        if self.hidden:
            if self.hidden[-1] == tag:
                self.hidden.pop()
            return
        if tag == "head":
            self.in_head = False
        if tag == "title":
            self.in_title = False
        if tag == "a":
            self.finish_anchor()
        if tag == "pre":
            self.in_pre = False
        if tag in self.blocks:
            self.parts.append("\n")

    def handle_data(self, data):
        if self.hidden:
            return
        if self.in_title:
            self.title.append(data)
        elif not self.in_head:
            self.parts.append(data if self.in_pre else re.sub(r"\s+", " ", data))
            if self.anchor is not None:
                self.anchor[1].append(data)

    def finish_anchor(self):
        if self.anchor is not None:
            href, parts = self.anchor
            self.raw_links.append((href, " ".join("".join(parts).split())))
            self.anchor = None

    def close(self):
        super().close()
        self.finish_anchor()


def add_text(source, key, value, limit=MAX_FIELD):
    if isinstance(value, str) and value.strip():
        source[key] = value[:limit]
        if len(value) > limit:
            source.setdefault("truncated", []).append(key)


def add_links(source, links, base=None, count=None):
    unique = {}
    for value, label in links:
        url = http_url(value, base)
        if url and (url not in unique or not unique[url]):
            unique[url] = label[:MAX_FIELD] if isinstance(label, str) else ""
    total = max(len(unique), count if type(count) is int else 0)
    if total:
        source["links"] = [{"url": url, **({"label": label} if label else {})}
                           for url, label in list(unique.items())[:MAX_LINKS]]
        source["link_count"] = total


def html_sources(source, text, base_url):
    parser = SavedHTML()
    try:
        parser.feed(text)
        parser.close()
    except AssertionError:
        raise ValueError("Invalid HTML declaration.") from None
    embedded_base = http_url(parser.base, base_url)
    canonical = http_url(parser.canonical, embedded_base or base_url)
    base = embedded_base or http_url(parser.base, canonical) or canonical or base_url
    if parser.bookmarks:
        for number, (href, label) in enumerate(parser.raw_links, start=1):
            url = http_url(href, base)
            if url:
                record = dict(source, record=number, url=url)
                add_text(record, "title", label)
                yield record
        return
    if canonical or base_url:
        source["url"] = canonical or base_url
    add_text(source, "title", " ".join("".join(parser.title).split()))
    add_text(source, "body", "".join(parser.parts).strip("\n"), MAX_BODY)
    add_links(source, parser.raw_links, base)
    yield source


TIMESTAMP = r"(?:\d{2,}:)?[0-5]\d:[0-5]\d[,.]\d{3}"
TIMING = re.compile(rf"^\s*({TIMESTAMP})\s+-->\s+({TIMESTAMP})(?:\s+.*)?$")


def transcript(source, text):
    cues = []
    remaining = MAX_BODY
    cue_count = 0
    for block in re.split(r"\n[ \t]*\n", text.strip()):
        lines = block.splitlines()
        if not lines or re.match(r"^(?:WEBVTT|NOTE|STYLE|REGION)(?:\s|$)", lines[0]):
            continue
        for index, line in enumerate(lines[:2]):
            timing = TIMING.fullmatch(line)
            if timing:
                break
        else:
            raise ValueError("Invalid transcript cue timing.")
        cue_count += 1
        if remaining and len(cues) < MAX_SOURCES:
            start, end = (stamp.replace(",", ".") for stamp in timing.groups())
            caption = "\n".join(lines[index + 1:])
            cues.append(dict(start=start, end=end, text=caption[:remaining]))
            if len(caption) > remaining:
                source["truncated"] = ["cues"]
            remaining -= min(len(caption), remaining)
    if not cue_count:
        raise ValueError("No transcript cues found.")
    if len(cues) < cue_count:
        source["truncated"] = ["cues"]
    return dict(source, cues=cues, cue_count=cue_count)


def field(row, *names):
    return next((row[name] for name in names
                 if isinstance(row.get(name), str) and row[name].strip()), None)


def normalized_keys(row):
    return {re.sub(r"[^a-z0-9]", "", key.lower()): value
            for key, value in row.items() if isinstance(key, str)}


def exported_links(values):
    if isinstance(values, list):
        for value in values:
            if isinstance(value, dict):
                row = normalized_keys(value)
                yield field(row, "url", "href", "link"), field(row, "label", "text", "title")
            else:
                yield value, None


def record_source(source, record):
    if isinstance(record, str):
        record = {"url": record}
    if not isinstance(record, dict):
        return None
    row = normalized_keys(record)
    if isinstance(row.get("data"), dict):
        row.update(normalized_keys(row["data"]))
    for key, aliases in (
        ("title", ("title", "name", "bookmarktitle", "pagetitle")),
        ("id", ("id", "key")),
        ("category", ("category", "itemtype", "type")),
        ("author", ("author", "creator", "byline")),
        ("saved_at", ("savedat", "addedat", "dateadded", "timeadded")),
        ("summary", ("summary", "description", "excerpt", "abstractnote", "abstract")),
        ("notes", ("notes", "note", "annotation", "usernotes", "usernote", "comments", "comment")),
    ):
        add_text(source, key, field(row, *aliases))
    for key, aliases in (
        ("url", ("url", "link", "href", "readerurl", "resolvedurl", "givenurl", "uri")),
        ("source_url", ("sourceurl", "originalurl", "canonicalurl")),
    ):
        for alias in aliases:
            url = http_url(row.get(alias))
            if url:
                source[key] = url
                break
    links = list(exported_links(row.get("links")))
    link_count = row.get("linkcount")
    body = field(row, "body", "fulltext", "articletext", "content", "text", "textcontent", "plaintext")
    html = field(row, "htmlcontent", "contenthtml", "bodyhtml")
    category = source.get("category", "").strip().lower()
    if category in {"annotation", "highlight", "note"} or row.get("parentid") or row.get("parentitem"):
        source.setdefault("category", "annotation")
        if "notes" not in source:
            add_text(source, "notes", field(row, "highlight", "annotationtext") or body)
    else:
        if html:
            parsed = next(html_sources({}, html, source.get("source_url") or source.get("url")), {})
            body = parsed.get("body") or body
            links.extend(exported_links(parsed.get("links")))
            link_count = max(parsed.get("link_count", 0), link_count if type(link_count) is int else 0)
            if parsed.get("url") and "source_url" not in source and parsed["url"] != source.get("url"):
                source["source_url"] = parsed["url"]
            if "body" in parsed.get("truncated", []):
                source.setdefault("truncated", []).append("body")
        add_text(source, "body", body, MAX_BODY)
    add_links(source, links, count=link_count)
    if type(row.get("nextoffset")) is int and row["nextoffset"] >= 0:
        source["next_offset"] = row["nextoffset"]
    return source if any(key in source for key in ("body", "title", "url", "source_url", "summary", "notes")) else None


def records(text, format_name):
    if format_name == "jsonl":
        for line_no, line in enumerate(text.split("\n"), start=1):
            if line.strip():
                try:
                    record = json.loads(line)
                except json.JSONDecodeError as exc:
                    raise ValueError(f"Invalid JSONL at line {line_no}: {exc.msg}") from None
                yield line_no, record
        return
    if format_name == "csv":
        yield from enumerate(csv.DictReader(io.StringIO(text, newline=""), strict=True), start=1)
        return
    payload = json.loads(text)
    if isinstance(payload, dict):
        collection = next((payload[key] for key in ("items", "results", "documents", "bookmarks", "entries", "data")
                           if isinstance(payload.get(key), list)), None)
        if collection is None:
            yield None, payload
            return
        payload = collection
    if not isinstance(payload, list):
        raise ValueError("Expected a JSON record or array of records.")
    yield from enumerate(payload, start=1)


def normalize(name, format_name, text, base_url):
    source = dict(input=name, format=format_name)
    if format_name == "html":
        yield from html_sources(source, text, base_url)
    elif format_name in {"srt", "vtt"}:
        yield transcript(source, text)
    elif format_name in {"text", "markdown"}:
        add_text(source, "body", text, MAX_BODY)
        yield source
    else:
        for number, record in records(text, format_name):
            entry = dict(source, record=number) if number is not None else source.copy()
            yield record_source(entry, record)


def read_input(name, remaining):
    if name == "-":
        return sys.stdin.buffer.read(remaining + 1)
    path = Path(name)
    if not stat.S_ISREG(path.stat().st_mode):
        raise ValueError("Expected a regular file. Use - for stdin.")
    with path.open("rb") as stream:
        return stream.read(remaining + 1)


def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Inputs use UTF-8. Output includes source records and omitted/skipped counts. "
               f"Limit: {MAX_INPUT_BYTES // (1024 * 1024)} MiB of input, "
               f"{MAX_SOURCES} records, and {MAX_OUTPUT_BYTES // (1024 * 1024)} MiB of JSON output.",
    )
    parser.add_argument("inputs", nargs="+", metavar="FILE", help="local files or - for stdin (once)")
    parser.add_argument("--format", choices=sorted(set(FORMATS.values())),
                        help="override extension detection for all inputs; required for stdin")
    parser.add_argument("--base-url", metavar="HTTP_URL",
                        help="resolve relative references in a saved HTML input")
    args = parser.parse_args()
    if len(args.inputs) > MAX_INPUTS or args.inputs.count("-") > 1:
        parser.error(f"Use at most {MAX_INPUTS} inputs and specify stdin at most once.")
    base_url = http_url(args.base_url)
    if args.base_url is not None and not base_url:
        parser.error("--base-url requires an absolute HTTP or HTTPS URL.")
    remaining = MAX_INPUT_BYTES
    output = []
    output_bytes = 0
    omitted = skipped = 0
    for name in args.inputs:
        format_name = args.format or FORMATS.get(Path(name).suffix.lower())
        if not format_name:
            parser.error(f"Use --format for {name}.")
        try:
            data = read_input(name, remaining)
            if len(data) > remaining:
                raise ValueError(f"Inputs exceed {MAX_INPUT_BYTES} bytes in total.")
            remaining -= len(data)
            for source in normalize(name, format_name, data.decode("utf-8-sig"), base_url):
                if source is None:
                    skipped += 1
                    continue
                if omitted or len(output) >= MAX_SOURCES:
                    omitted += 1
                    continue
                encoded = json.dumps(source, ensure_ascii=True)
                output_bytes += len(encoded) + 1
                if output_bytes > MAX_OUTPUT_BYTES - 256:
                    omitted += 1
                    continue
                output.append(encoded)
        except (OSError, ValueError, RecursionError, csv.Error) as exc:
            parser.exit(2, f"sources: {name}: {exc}\n")
    print('{"sources": [' + ",".join(output) + f'], "omitted": {omitted}, "skipped": {skipped}}}')


if __name__ == "__main__":
    main()
