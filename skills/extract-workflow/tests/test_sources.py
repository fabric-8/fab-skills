"""Offline tests for the portable source adapter."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from scripts import sources


SCRIPT = Path(sources.__file__).resolve()


class SourceTests(unittest.TestCase):
    def normalize(self, format_name, text, base=None):
        return list(sources.normalize("fixture", format_name, text, base))

    def run_cli(self, *args, data=b""):
        return subprocess.run([sys.executable, str(SCRIPT), *args], input=data, capture_output=True)

    def test_explicit_files_and_stdin(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "guide.md")
            path.write_text("# Guide\n\n1. Try it\n", encoding="utf-8-sig")
            unrelated = Path(folder, "unrelated.md")
            unrelated.write_text("unrelated", encoding="utf-8")
            result = self.run_cli(str(path))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["sources"], [
            {"input": str(path), "format": "markdown", "body": "# Guide\n\n1. Try it\n"}
        ])
        result = self.run_cli("--format", "text", "-", data=b"A supplied excerpt")
        self.assertEqual(json.loads(result.stdout)["sources"][0]["body"], "A supplied excerpt")
        self.assertNotEqual(self.run_cli("-", data=b"not guessed").returncode, 0)
        invalid_base = self.run_cli("--format", "html", "--base-url", "local", "-", data=b"text")
        self.assertIn(b"absolute HTTP or HTTPS", invalid_base.stderr)

    def test_html_retains_link_provenance(self):
        html = """<!doctype html><head><title>Saved &amp; reviewed</title>
        <link rel="canonical" href="https://example.org/articles/guide"></head>
        <main><p>First paragraph.</p><script>hidden</script><style>also hidden</style>
        <a href="intro"><b>Start</b> here</a><a href="https://example.org/articles/intro">Duplicate</a>
        <a href="javascript:ignore()">Ignore</a><a href="https://reader@example.org">Account</a>
        <pre>  code\n    indented</pre></main>"""
        source, = self.normalize("html", html)
        self.assertEqual(source["title"], "Saved & reviewed")
        self.assertEqual(source["url"], "https://example.org/articles/guide")
        self.assertEqual(source["links"], [{"url": "https://example.org/articles/intro", "label": "Start here"}])
        self.assertIn("First paragraph.", source["body"])
        self.assertIn("  code\n    indented", source["body"])
        self.assertNotIn("hidden", source["body"])
        self.assertNotIn("Saved & reviewed", source["body"])

    def test_html_base_and_bookmarks(self):
        html = '<base href="/assets/"><a href="intro">Start</a>'
        source, = self.normalize("html", html, "https://example.org/guide")
        self.assertEqual(source["links"][0]["url"], "https://example.org/assets/intro")
        bookmarks = ('<!DOCTYPE NETSCAPE-Bookmark-file-1><TITLE>Bookmarks</TITLE><DL>'
                     '<DT><H3>Folder</H3><DT><A HREF="https://example.org/start">Start</A></DL>')
        saved, = self.normalize("html", bookmarks)
        self.assertEqual(saved, dict(input="fixture", format="html", record=1,
                                     title="Start", url="https://example.org/start"))

    def test_transcript_cue_references(self):
        srt = "1\r\n00:00:02,300 --> 00:00:04,000\r\nFirst step\r\nNext line\r\n"
        vtt = ("WEBVTT\n\nNOTE internal comments\nignore\n\n"
               "cue-1\n00:02.300 --> 00:04.000 align:start\n<v Author>First step\n")
        for format_name, data, start, end, caption in (
            ("srt", srt.replace("\r\n", "\n"), "00:00:02.300", "00:00:04.000", "First step\nNext line"),
            ("vtt", vtt, "00:02.300", "00:04.000", "<v Author>First step"),
        ):
            source, = self.normalize(format_name, data)
            self.assertEqual(source["cues"], [dict(start=start, end=end, text=caption)])
            self.assertNotIn("body", source)
        result = self.run_cli("--format", "srt", "-", data=srt.encode())
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_reader_metadata_and_annotation_are_not_body(self):
        records = {"items": [
            {"title": "Metadata", "summary": "Summary", "notes": "Owner note", "text": ""},
            {"title": "Reader item", "url": "https://read.readwise.io/read/example",
             "source_url": "https://example.org/guide", "text": "Actual body", "next_offset": 12000,
             "links": ["https://example.org/extra"], "link_count": 47},
            {"category": "highlight", "parent_id": "example", "text": "An annotation"},
        ]}
        metadata, item, annotation = self.normalize("json", json.dumps(records))
        self.assertEqual(metadata["summary"], "Summary")
        self.assertEqual(metadata["notes"], "Owner note")
        self.assertNotIn("body", metadata)
        self.assertEqual(item["record"], 2)
        self.assertEqual(item["body"], "Actual body")
        self.assertEqual(item["source_url"], "https://example.org/guide")
        self.assertEqual(item["next_offset"], 12000)
        self.assertEqual(item["links"], [{"url": "https://example.org/extra"}])
        self.assertEqual(item["link_count"], 47)
        self.assertEqual(annotation["notes"], "An annotation")
        self.assertNotIn("body", annotation)

    def test_export_aliases_and_provenance(self):
        saved, = self.normalize("csv", 'Name,Original URL,Full Text,User Notes\n'
                                'Guide,https://example.org/guide,"One, two\nthree",Owner note\n')
        self.assertEqual(saved["record"], 1)
        self.assertEqual(saved["source_url"], "https://example.org/guide")
        self.assertEqual(saved["body"], "One, two\nthree")
        self.assertEqual(saved["notes"], "Owner note")
        zotero = {"data": {"title": "Study", "itemType": "journalArticle",
                           "url": "https://example.org/study", "abstractNote": "Abstract"}}
        saved, = self.normalize("jsonl", "\n" + json.dumps(zotero) + "\n")
        self.assertEqual(saved["record"], 2)
        self.assertEqual(saved["category"], "journalArticle")
        self.assertEqual(saved["summary"], "Abstract")
        self.assertNotIn("body", saved)

    def test_exported_html_keeps_link_coverage(self):
        html = '<link rel="canonical" href="https://example.org/article"><p>Body</p>'
        html += "".join(f'<a href="item-{index}">Link {index}</a>'
                        for index in range(sources.MAX_LINKS + 2))
        record = {"url": "https://example.com/saved-item", "HTML Content": html}
        saved, = self.normalize("json", json.dumps(record))
        self.assertEqual(saved["source_url"], "https://example.org/article")
        self.assertIn("Body", saved["body"])
        self.assertEqual(len(saved["links"]), sources.MAX_LINKS)
        self.assertEqual(saved["link_count"], sources.MAX_LINKS + 2)

    def test_truncation_and_invalid_input(self):
        body, = self.normalize("text", "x" * (sources.MAX_BODY + 1))
        self.assertEqual(len(body["body"]), sources.MAX_BODY)
        self.assertEqual(body["truncated"], ["body"])
        with patch.object(sources, "MAX_BODY", 3):
            transcript, = self.normalize("vtt", "WEBVTT\n\n00:01.000 --> 00:02.000\nabcdef")
        self.assertEqual(transcript["cues"][0]["text"], "abc")
        self.assertEqual(transcript["truncated"], ["cues"])
        rows = [{"title": str(i)} for i in range(sources.MAX_SOURCES + 1)] + [{"unused": False}]
        result = self.run_cli("--format", "json", "-", data=json.dumps(rows).encode())
        payload = json.loads(result.stdout)
        self.assertEqual(len(payload["sources"]), sources.MAX_SOURCES)
        self.assertEqual(payload["omitted"], 1)
        self.assertEqual(payload["skipped"], 1)
        result = self.run_cli("--format", "text", "-", data=b"x" * (sources.MAX_INPUT_BYTES + 1))
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, b"")
        self.assertIn(b"exceed", result.stderr)
        result = self.run_cli("--format", "jsonl", "-", data=b'{"title":"good"}\n{bad}')
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, b"")
        self.assertIn(b"line 2", result.stderr)
        large_output = [{"body": "😀" * sources.MAX_BODY} for _ in range(10)]
        result = self.run_cli("--format", "json", "-", data=json.dumps(large_output).encode())
        payload = json.loads(result.stdout)
        self.assertLessEqual(len(result.stdout), sources.MAX_OUTPUT_BYTES)
        self.assertGreater(payload["omitted"], 0)
        self.assertEqual(len(payload["sources"]) + payload["omitted"], len(large_output))


if __name__ == "__main__":
    unittest.main()
