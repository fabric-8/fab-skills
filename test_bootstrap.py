from pathlib import Path
import os
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent


class InstallTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)

    def setup_cli(self, *args, success=True):
        result = subprocess.run([ROOT/'setup', '--target', 'both', *args], cwd=self.home,
                                env={'HOME': str(self.home), 'PATH': os.environ['PATH']},
                                capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, success, result.stderr)

    def test_select_one_and_repeat(self):
        for _ in range(2):
            self.setup_cli('--skill', 'study-design')
        for provider in ('.agents', '.claude'):
            folder = self.home/provider/'skills'
            self.assertEqual([p.name for p in folder.iterdir()], ['study-design'])
            self.assertTrue((folder/'study-design').samefile(ROOT/'skills/study-design'))

    def test_default_and_legacy_opt_in(self):
        self.setup_cli()
        self.assertFalse((self.home/'.agents/skills/study-design').exists())
        self.setup_cli('--study-design')
        for name in ('extract-workflow', 'study-design'):
            for provider in ('.agents', '.claude'):
                self.assertTrue((self.home/provider/'skills'/name).samefile(ROOT/'skills'/name))

    def test_preview_and_rejected_options_leave_home_empty(self):
        self.setup_cli('--skill', 'study-design', '--dry-run')
        self.setup_cli('--skill', '../outside', success=False)
        self.setup_cli('--full', success=False)
        self.assertEqual(list(self.home.iterdir()), [])

    def test_conflict_checked_before_any_writes(self):
        local = self.home/'.claude/skills/study-design'
        local.mkdir(parents=True)
        (local/'SKILL.md').write_text('custom')
        self.setup_cli('--skill', 'study-design', success=False)
        self.assertFalse((self.home/'.agents').exists())
        self.assertEqual((local/'SKILL.md').read_text(), 'custom')
