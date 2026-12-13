"""Small read-only Reader client. Standard library only, no persistent cache."""
import argparse
import datetime as dt
from html.parser import HTMLParser
import json
import os
import re
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

ENDPOINT = "https://readwise.io/api/v3/list/"
CHUNK = 12000


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def fetch(**params):
    token = os.environ.get("READWISE_TOKEN")
    if not token:
        raise ValueError("READWISE_TOKEN unavailable. Use an authorized Reader export.")
    req = Request(ENDPOINT + "?" + urlencode(params),
                  headers={"Authorization": "Token " + token})
    try:
        with build_opener(NoRedirect).open(req, timeout=30) as response:
            data = json.load(response)
    except HTTPError as exc:
        raise ValueError(f"Reader returned HTTP {exc.code}. No results used.") from None
    except (URLError, TimeoutError, OSError, json.JSONDecodeError):
        raise ValueError("Reader request failed. Check connectivity and retry.") from None
    if not isinstance(data, dict) or not isinstance(data.get("results"), list):
        raise ValueError("Unexpected Reader response.")
    return data


class Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = 0
        self.links = {}

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript"}:
            self.hidden += 1
        if not self.hidden and tag == "a":
            href = dict(attrs).get("href") or ""
            try:
                url = urlsplit(href)
                if (url.scheme in {"http", "https"} and url.hostname
                        and url.username is None and len(href) <= 2048):
                    self.links[href] = None
            except ValueError:
                pass
        if tag in {"br", "p", "div", "li", "tr", "h1", "h2", "h3", "pre"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript"}:
            self.hidden = max(0, self.hidden - 1)
        if tag in {"p", "div", "li", "tr", "pre"}:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)

    def cleaned(self):
        return "\n".join(line.strip() for line in "".join(self.parts).splitlines() if line.strip())


def document_id(value):
    if re.fullmatch(r"[a-zA-Z0-9_-]{8,80}", value):
        return value
    url = urlsplit(value)
    match = re.fullmatch(r"/(?:[a-z]+/)?read/([a-zA-Z0-9_-]{8,80})/?", url.path)
    if url.scheme == "https" and url.netloc == "read.readwise.io" and match:
        return match.group(1)
    raise ValueError("Expected a Reader document ID or HTTPS Reader link.")


def meta(row):
    return {k: row.get(k) for k in ("id", "url", "title", "category", "saved_at", "summary")}


def item(value, offset):
    if offset < 0:
        raise ValueError("Offset must be nonnegative.")
    key = document_id(value)
    rows = fetch(id=key, withHtmlContent="true")["results"]
    if len(rows) != 1 or rows[0].get("id") != key:
        raise ValueError("Exact Reader item was not returned.")
    row = rows[0]
    parser = Text()
    parser.feed(row.get("html_content") or "")
    parser.close()
    body = parser.cleaned() or row.get("content") or ""
    if offset > len(body):
        raise ValueError("Offset past end of text.")
    end = offset + CHUNK
    return dict(meta(row), author=row.get("author"), notes=row.get("notes"),
                source_url=row.get("source_url"), text=body[offset:end],
                links=list(parser.links)[:40] if offset == 0 else [],
                link_count=len(parser.links),
                next_offset=end if end < len(body) else None)


def window(start, end, zone):
    tz = ZoneInfo(zone)
    def midnight(date):
        return dt.datetime.combine(dt.date.fromisoformat(date), dt.time(), tz)
    first, last = midnight(start), midnight(end)
    if first >= last:
        raise ValueError("End date must be after start date.")
    since = first.astimezone(dt.timezone.utc) - dt.timedelta(seconds=1)
    params = {"updatedAfter": since.isoformat(), "limit": 100}
    seen, cursors, results = set(), set(), []
    excluded = dict(feed=0, annotation=0, unknown=0, outside=0)
    for page in range(100):
        if page:
            time.sleep(3.1)
        data = fetch(**params)
        for row in data["results"]:
            if row["id"] in seen:
                continue
            seen.add(row["id"])
            try:
                saved = dt.datetime.fromisoformat((row.get("saved_at") or "").replace("Z", "+00:00"))
                if saved.tzinfo is None:
                    raise ValueError
            except ValueError:
                excluded["unknown"] += 1
                continue
            if not first <= saved < last:
                excluded["outside"] += 1
            elif row.get("category") in {"highlight", "note"} or row.get("parent_id"):
                excluded["annotation"] += 1
            elif row.get("location") == "feed":
                excluded["feed"] += 1
            elif row.get("location") in {"new", "later", "shortlist", "archive"}:
                results.append(meta(row))
            else:
                excluded["unknown"] += 1
        cursor = data.get("nextPageCursor")
        if not cursor:
            return dict(start=start, end_exclusive=end, timezone=zone, saves=len(results),
                        excluded=excluded, items=results)
        if cursor in cursors:
            raise ValueError("Reader repeated a cursor. Window incomplete.")
        cursors.add(cursor)
        params["pageCursor"] = cursor
    raise ValueError("Window too large. Split into smaller intervals.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    one = commands.add_parser("item")
    one.add_argument("id_or_link")
    one.add_argument("--offset", type=int, default=0)
    many = commands.add_parser("window")
    many.add_argument("start")
    many.add_argument("end")
    many.add_argument("--timezone", required=True)
    args = parser.parse_args()
    try:
        data = (item(args.id_or_link, args.offset) if args.action == "item"
                else window(args.start, args.end, args.timezone))
    except ZoneInfoNotFoundError:
        sys.exit("Reader: unknown timezone or missing system timezone data.")
    except (KeyError, TypeError, AttributeError):
        sys.exit("Reader: malformed response. No results used.")
    except ValueError as exc:
        sys.exit(f"Reader: {exc}")
    print(json.dumps(data, ensure_ascii=False))


if __name__ == "__main__":
    main()
