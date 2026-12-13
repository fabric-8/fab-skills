"""Offline regression cases. Run with python3 -m unittest discover -s tests."""
import os
import unittest
from unittest.mock import patch
from scripts import reader

KEY = "01test1234567890"


class ReaderTests(unittest.TestCase):
    def test_strict_link(self):
        for prefix in ("", "new/", "archive/"):
            self.assertEqual(reader.document_id(f"https://read.readwise.io/{prefix}read/{KEY}?a=b"), KEY)
        for link in ("http://read.readwise.io/read/" + KEY, "https://example.org/read/" + KEY, "../help"):
            with self.assertRaises(ValueError):
                reader.document_id(link)

    def test_missing_access(self):
        with patch.dict(os.environ, {}, clear=True), self.assertRaisesRegex(ValueError, "unavailable"):
            reader.fetch(id=KEY)

    @patch.object(reader, "fetch")
    def test_exact_identity(self, fetch):
        fetch.return_value = {"results": [{"id": "unrelated"}]}
        with self.assertRaisesRegex(ValueError, "Exact"):
            reader.item(KEY, 0)

    @patch.object(reader, "fetch")
    def test_chunk_and_links(self, fetch):
        html = ('<style>ignore</style><p>A &amp; B</p><script>hidden</script>'
                '<a href="javascript:ignore()">x</a><a href="https://example.org/x">y</a>'
                '<a href="https://example.org/x">z</a>' + 'q' * reader.CHUNK)
        fetch.return_value = {"results": [{"id": KEY, "html_content": html}]}
        first = reader.item(KEY, 0)
        second = reader.item(KEY, first["next_offset"])
        self.assertEqual(first["links"], ["https://example.org/x"])
        self.assertEqual(first["text"] + second["text"], "A & B\nxyz" + "q" * reader.CHUNK)
        self.assertIsNone(second["next_offset"])

    @patch.object(reader, "fetch")
    def test_missing_body_is_not_a_summary(self, fetch):
        fetch.return_value = {"results": [{"id": KEY, "summary": "no body"}]}
        self.assertEqual(reader.item(KEY, 0)["text"], "")

    @patch.object(reader.time, "sleep")
    @patch.object(reader, "fetch")
    def test_dst_window_and_pagination(self, fetch, sleep):
        # Berlin's 25-hour day runs from 22:00Z to 23:00Z the next day.
        def row(n, stamp="2026-10-24T22:00:00Z", location="new", category="article"):
            return dict(id=str(n), saved_at=stamp, location=location, category=category)
        fetch.side_effect = [
            dict(results=[row(1), row(2, location="feed"), row(3, category="highlight"),
                          row(4, "2026-10-24T21:59:59Z")], nextPageCursor="two"),
            dict(results=[row(1), row(5, "2026-10-25T22:59:59Z", "archive"),
                          row(6, "2026-10-25T23:00:00Z"), row(7, None),
                          row(8, location="unknown"), row(9, category="note")])]
        data = reader.window("2026-10-25", "2026-10-26", "Europe/Berlin")
        self.assertEqual([x["id"] for x in data["items"]], ["1", "5"])
        self.assertEqual(data["excluded"], dict(feed=1, annotation=2, outside=2, unknown=2))
        self.assertEqual(fetch.call_args.kwargs["pageCursor"], "two")

    @patch.object(reader.time, "sleep")
    @patch.object(reader, "fetch")
    def test_repeated_cursor_stops(self, fetch, sleep):
        fetch.return_value = dict(results=[], nextPageCursor="repeat")
        with self.assertRaisesRegex(ValueError, "incomplete"):
            reader.window("2026-01-01", "2026-02-01", "UTC")

    def test_bad_interval(self):
        with self.assertRaisesRegex(ValueError, "after"):
            reader.window("2026-02-01", "2026-01-01", "UTC")


if __name__ == "__main__":
    unittest.main()
