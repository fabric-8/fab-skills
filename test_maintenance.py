import unittest
from unittest.mock import patch
import maintain as m

class Review(unittest.TestCase):
    def test_require_manual_for_scripts_permissions_and_new_files(self):
        for path in ['skills/example/run.sh','package-lock.json','hooks/hooks.json','skills/new/SKILL.md']:
            with self.subTest(path=path):
                self.assertIsInstance(m.classify({}, {path:('100644','new')}),str)
        for path in ['skills/example/run.sh','hooks/hooks.json','requirements.txt','config.yml']:
            with self.subTest(path=path):
                self.assertIsInstance(m.classify({path:('100644','old')},{path:('100644','new')}),str)
        self.assertIsInstance(m.classify({'a.md':('100644','a')},{'a.md':('100755','a')}),str)

    def test_manual_for_metadata_and_commands(self):
        path='skills/demo/SKILL.md'
        text='---\nname: demo\n---\nDo work'
        for changed in [text.replace('demo','anything'),text+'\n!'+chr(96)+'cmd'+chr(96),text+'\ncurl https://example.com']:
            with patch.object(m,'blob',side_effect=[text,changed]):
                self.assertTrue(m.review('a',{path:('100644','x')},'b',{path:('100644','y')}))

    def test_allow_simple_copy(self):
        with patch.object(m,'blob',side_effect=['A heading','A clearer heading']):
            self.assertEqual(m.review('a',{'overview.md':('100644','x')},'b',{'overview.md':('100644','y')}),'')

    def test_manifest(self):
        for after,need in [('{"version":"2"}',False),('{"version":"2","hooks":{}}',True)]:
            with patch.object(m,'blob',side_effect=['{"version":"1"}',after]):
                result=m.review('a',{'plugin.json':('100644','x')},'b',{'plugin.json':('100644','y')})
                self.assertEqual(bool(result),need)

    @patch.object(m,'run')
    @patch.object(m,'versions',return_value=('3.0.0','3.0.0'))
    @patch.object(m,'tree',return_value=('new', {'.claude-plugin/plugin.json':('100644','xyz')}))
    @patch.object(m,'blob',return_value='{"version":"3.0.0"}')
    def test_current_does_not_reinstall(self,blob,tree,versions,run):
        state={}
        m.check_every(state, True)
        run.assert_not_called()

    @patch.object(m,'run')
    @patch.object(m,'versions',return_value=('3.0.1','3.0.0'))
    @patch.object(m,'tree',return_value=('new', {'.claude-plugin/plugin.json':('100644','xyz')}))
    @patch.object(m,'blob',return_value='{"version":"3.0.0"}')
    def test_no_downgrade(self,blob,tree,versions,run):
        state={}
        m.check_every(state, True)
        self.assertIn('ahead',state['review'])
        run.assert_not_called()

    def test_paired_release_and_stale_source(self):
        for stale in (False,True):
            calls=[]
            def run(*args):
                if 'get-url' in args:
                    return 'https://github.com/'+m.EVERY+'.git'
                if 'rev-parse' in args:
                    return 'another' if stale else 'new'
                if args[0]!='/usr/bin/git':
                    calls.append(args)
                return ''
            tree={'.claude-plugin/plugin.json':('100644','hash')}
            inputs=[('new',tree),('old',tree)]
            versions=[('3.40.0','3.40.0'),('3.40.1','3.40.1')]
            state={'checked_revision':'old'}
            with patch.object(m,'run',side_effect=run), patch.object(m,'versions',side_effect=versions), patch.object(m,'tree',side_effect=inputs), patch.object(m,'blob',side_effect=['{"version":"3.40.1"}','{"version":"3.40.0"}']):
                if stale:
                    with self.assertRaises(RuntimeError):
                        m.check_every(state, True)
                    self.assertEqual(len(calls),1)
                    self.assertEqual(state['checked_revision'],'old')
                else:
                    m.check_every(state, True)
                    self.assertEqual([x[2] for x in calls],['marketplace','update','marketplace','add'])
                    self.assertEqual(state['checked_revision'],'new')
