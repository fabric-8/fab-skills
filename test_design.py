import hashlib
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import design


class DesignTests(unittest.TestCase):
    def test_pins(self):
        self.assertEqual(set(design.names()), {
            'macos-design', 'prototype', 'pick-ui-library', 'review-animations',
            'gestures', 'choreograph',
        })
        self.assertEqual(design.claude_alias('macos-design'), 'macos-native-ui-design')
        self.assertEqual(design.claude_alias('prototype'), 'prototype')
        self.assertEqual(
            {name for name in design.names() if design.LOCK['skills'][name].get('manual_invocation')},
            {'prototype', 'pick-ui-library', 'review-animations'},
        )

    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name)
        self.dest = self.root / 'staging'
        self.markdown = b'---\nname: sample\n---\nSample content\n'
        self.license = b'Sample license\n'
        self.overlay = b'policy:\n  allow_implicit_invocation: false\n'
        self.base_url = 'https://raw.githubusercontent.com/owner/repo/' + '1' * 40

    def prepare_fixture(self, downloads=None):
        def digest(data):
            return hashlib.sha256(data).hexdigest()

        fixture = {
            'sources': {'owner/repo': {'revision': '1' * 40, 'license_sha256': digest(self.license)}},
            'manual_invocation_sha256': digest(self.overlay),
            'skills': {'sample': {
                'source': 'owner/repo',
                'path': 'skills/sample',
                'manual_invocation': True,
                'files': {'SKILL.md': digest(self.markdown)},
            }},
        }
        patcher = patch.object(design, 'LOCK', fixture)
        patcher.start()
        self.addCleanup(patcher.stop)
        sources = {
            self.base_url + '/skills/sample/SKILL.md': self.markdown,
            self.base_url + '/LICENSE': self.license,
        }
        if downloads:
            sources.update(downloads)
        return patch.object(design, 'urlopen', side_effect=lambda url, timeout: BytesIO(sources[url]))

    def test_prepare_preserves_pinned_bytes_and_overlay(self):
        with self.prepare_fixture() as download:
            self.assertEqual(design.prepare('sample', self.dest), self.dest)
        self.assertEqual({call.args[0] for call in download.call_args_list}, {
            self.base_url + '/skills/sample/SKILL.md', self.base_url + '/LICENSE',
        })
        self.assertEqual((self.dest / 'SKILL.md').read_bytes(), self.markdown)
        self.assertEqual((self.dest / 'LICENSE').read_bytes(), self.license)
        self.assertEqual((self.dest / 'agents/openai.yaml').read_bytes(), self.overlay)
        self.assertTrue(design.matches('sample', self.dest))

    def test_checksum_failure_removes_staging(self):
        with self.prepare_fixture({self.base_url + '/LICENSE': b'tampered license'}):
            with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch for sample/LICENSE'):
                design.prepare('sample', self.dest)
        self.assertFalse(self.dest.exists())

    def test_existing_destination_is_untouched(self):
        self.dest.mkdir()
        marker = self.dest / 'marker'
        marker.write_text('existing', encoding='utf-8')
        with self.prepare_fixture() as download:
            with self.assertRaises(FileExistsError):
                design.prepare('sample', self.dest)
            download.assert_not_called()
        self.assertEqual(list(self.dest.iterdir()), [marker])
        self.assertEqual(marker.read_text(encoding='utf-8'), 'existing')

    def test_matches_rejects_altered_extra_missing_and_linked_entries(self):
        self.prepare_fixture()
        self.dest.mkdir()
        skill = self.dest / 'SKILL.md'
        skill.write_bytes(self.markdown)
        license_file = self.dest / 'LICENSE'
        license_file.write_bytes(self.license)
        agents = self.dest / 'agents'
        agents.mkdir()
        overlay = agents / 'openai.yaml'
        overlay.write_bytes(self.overlay)
        self.assertTrue(design.matches('sample', self.dest))

        skill.write_bytes(self.markdown + b'x')
        self.assertFalse(design.matches('sample', self.dest))
        skill.write_bytes(self.markdown)
        extra = self.dest / 'extra'
        extra.mkdir()
        self.assertFalse(design.matches('sample', self.dest))
        extra.rmdir()
        self.assertTrue(design.matches('sample', self.dest))

        alias = self.root / 'alias'
        alias.symlink_to(self.dest, target_is_directory=True)
        self.assertFalse(design.matches('sample', alias))
        saved_license = self.root / 'LICENSE'
        license_file.rename(saved_license)
        self.assertFalse(design.matches('sample', self.dest))
        license_file.symlink_to(saved_license)
        self.assertFalse(design.matches('sample', self.dest))


if __name__ == '__main__':
    unittest.main()
