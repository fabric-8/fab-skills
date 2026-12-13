from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import bootstrap
import sync


class InstallTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home=Path(temp.name)
        for key in ('HOME','SUPPORT'):
            val=self.home if key=='HOME' else self.home/'state'
            change=patch.object(bootstrap,key,val)
            change.start()
            self.addCleanup(change.stop)
        env=patch.dict('os.environ',{'CLAUDE_CONFIG_DIR':str(self.home/'.claude')})
        env.start()
        self.addCleanup(env.stop)

    def test_both_offline_and_repeat(self):
        with patch.object(bootstrap.design,'prepare',side_effect=AssertionError):
            for _ in range(2):
                bootstrap.install({'claude','codex'})
        links=[self.home/base/'skills/extract-workflow' for base in ('.agents','.claude')]
        self.assertTrue(all(x.is_symlink() for x in links))
        self.assertTrue((links[0]/'SKILL.md').samefile(links[1]/'SKILL.md'))

    def test_preview(self):
        bootstrap.install({'claude'},preview=True)
        self.assertEqual(list(self.home.iterdir()),[])

    def test_local_override(self):
        other=self.home/'.claude/skills/extract-workflow'
        other.mkdir(parents=True)
        (other/'SKILL.md').write_text('mine')
        with self.assertRaises(ValueError):
            bootstrap.install({'claude','codex'})
        self.assertEqual((other/'SKILL.md').read_text(),'mine')
        self.assertFalse((self.home/'.agents').exists())

    def test_custom_design_is_kept(self):
        existing=self.home/'.agents/skills/gestures'
        existing.mkdir(parents=True)
        (existing/'SKILL.md').write_text('local edit')
        with self.assertRaises(ValueError):
            bootstrap.install({'claude','codex'},full=True)
        self.assertEqual((existing/'SKILL.md').read_text(),'local edit')

    @patch.object(sync,'origin',return_value='new')
    @patch.object(sync,'git')
    def test_origin_guard(self,git,origin):
        with self.assertRaises(ValueError):
            sync.update('old')
        git.assert_not_called()

    @patch.object(sync,'origin',return_value='trusted')
    @patch.object(sync,'git',side_effect=['main',' M SKILL.md'])
    def test_do_not_fetch_when_edited(self,git,origin):
        with self.assertRaises(ValueError):
            sync.update('trusted')
        self.assertEqual(git.call_count,2)
