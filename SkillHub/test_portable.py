"""Offline checks that run without an existing personal skill collection."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bridge
import scan


class PortableTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.personal = self.root/'codex'/'skills'
        self.enterContext(patch.multiple(scan, PERSONAL=self.personal,
                                        SHARED=self.root/'shared', CACHE=self.root/'cache'))
        self.enterContext(patch.object(bridge, 'STORE', self.root/'store'))

    @staticmethod
    def call(*args):
        return bridge.command(bridge.args_parser().parse_args(args))

    def test_empty_and_missing_gallery(self):
        self.assertEqual(self.call('status')['skills'], 0)
        self.assertFalse(self.call('recommend', '制作短片')['plans'])
        with patch.object(bridge, 'open_view', side_effect=AssertionError('empty gallery')):
            self.assertFalse(self.call('preview', '视频动效')['hubReady'])
        self.assertFalse(bridge.STORE.exists())

    def test_discovery(self):
        folder = self.personal/'demo'
        folder.mkdir(parents=True)
        (folder/'SKILL.md').write_text('---\nname: demo\ndescription: 本地测试\n---\n', encoding='utf8')
        (folder/'demo.py').write_text('raise AssertionError("must never run")')
        self.assertEqual(self.call('search', 'demo')['total'], 1)
        self.assertEqual(scan.scan([str(self.personal)])['stats']['merged'], 1)
        self.assertEqual(self.call('board','list'), {'projects': []})

    def test_portable_entry(self):
        env = dict(os.environ, USERPROFILE=str(self.root), HOME=str(self.root),
                   CODEX_HOME=str(self.root/'codex'), SKILLHUB_HOME='')
        path = HERE.parent/'guanli-skill'/'scripts'/'guanli.py'
        result = subprocess.run([sys.executable,'-I','-B','-X','utf8',str(path),'status'],
                                cwd=self.root, env=env, capture_output=True, check=True, timeout=30)
        data = json.loads(result.stdout)
        self.assertEqual(data['version'], '3.1')
        self.assertTrue(HERE.samefile(data['home']))

    def test_previews_exclude_text(self):
        def example(key, video):
            return dict(id=key, description='', title=key, sources=['demo'], tags=[],
                        video=video, image='', available=True)
        data = {'styles':[example('V1','test.mp4'),example('V2','')]}
        result = bridge.shortlist(data, '视频动效')
        self.assertEqual(result['ids'], ['V1'])
        self.assertEqual(result['items'][0]['media'], '视频')


if __name__ == '__main__':
    unittest.main()
