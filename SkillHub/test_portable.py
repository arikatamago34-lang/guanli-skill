"""Offline checks that run without an existing personal skill collection."""
import json
import os
import shutil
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
        self.enterContext(patch.multiple(scan, BASE=self.root/'catalogue', PERSONAL=self.personal,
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

    def test_video_starts_in_conversation(self):
        with patch.object(bridge, 'library', side_effect=AssertionError('no automatic search')):
            for query in ('直接制作短片', '口播', '做公众号和视频', '海报、视频和网页', '无声动画', 'video',
                          '把这张海报做成10秒动画','制作一个短视频并配套海报','做一个讲网页设计的动画',
                          '拍一条 Vlog','制作一支预告片','做一个介绍软件的视频','游戏宣传片'):
                result = self.call('recommend', query)
                self.assertTrue(result['articleRequired'])
                self.assertFalse(result['plans'] or result['styles'] or result['candidates'])
                self.assertIn('当前对话', result['message'])
            for flag in (False, 'true', 1, None):
                self.assertTrue(bridge.desktop(dict(op='advise',query='雨停之前',scene='视频动效',
                                                    afterArticle=flag))['articleRequired'])

    def test_article_phase_is_not_saved(self):
        result=self.call('recommend','短片','--after-article')
        self.assertEqual(result['scene'],'视频动效')
        self.assertIn('counts',result)
        self.assertTrue(self.call('recommend','短片')['articleRequired'])
        req=dict(op='advise',query='雨停之前',scene='视频动效')
        self.assertIn('counts',bridge.desktop(dict(req,afterArticle=True)))
        self.assertTrue(bridge.desktop(req)['articleRequired'])
        self.assertFalse(bridge.STORE.exists())

    def test_other_formats_keep_recommendations(self):
        for query in ('视频封面','网页滚动动画','视频剪辑软件','论文答辩 PPT','公众号文章','网页小游戏',
                      '给 PPT 添加动画','写公众号文章，不做视频','将现有视频写成一篇公众号文章',
                      '做一个带视频、图片的网页','用 GSAP 插件做滚动动画','开发一个闯关游戏，需要动效'):
            self.assertIn('counts',self.call('recommend',query),query)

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
        # Test an actual portable layout, even when the developer has a split installation.
        source = HERE.parent/'guanli-skill'/'scripts'/'guanli.py'
        if not source.is_file():
            source = HERE/'integration'/'guanli-skill'/'scripts'/'guanli.py'
        path = self.root/'guanli-skill'/'scripts'/'guanli.py'
        path.parent.mkdir(parents=True)
        shutil.copyfile(source, path)
        hub = self.root/'SkillHub'
        hub.mkdir()
        for name in ('bridge.py','recommend.py','scan.py','styles.py','director.py','discovery.py','github_public.py','resource_store.py'):
            shutil.copyfile(HERE/name,hub/name)
        result = subprocess.run([sys.executable,'-I','-B','-X','utf8',str(path),'status'],
                                cwd=self.root, env=env, capture_output=True, check=True, timeout=30)
        data = json.loads(result.stdout)
        self.assertEqual(data['version'], '4.0')
        self.assertTrue(hub.samefile(data['home']))
        self.assertEqual(data['skills'], 0)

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
