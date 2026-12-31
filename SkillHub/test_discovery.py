"""End-to-end discovery tests against a blank Windows profile and fake public GitHub.

Use the real CLI parser, desktop dispatcher, local catalogue, store, and junctions.
No external files, third-party code or network calls are needed.
"""
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parent))
import bridge
import discovery
import github_public
import scan


@unittest.skipUnless(sys.platform=='win32','Windows desktop and junctions')
class DiscoveryIntegrationTest(unittest.TestCase):
    def setUp(self):
        self.temp=Path(self.enterContext(TemporaryDirectory()))
        home=self.temp/'user'
        codex=home/'.codex'
        self.skills=codex/'skills'
        self.enterContext(patch.dict(os.environ,USERPROFILE=str(home),HOME=str(home),
                                     CODEX_HOME=str(codex),LOCALAPPDATA=str(home/'local')))
        self.enterContext(patch.multiple(scan,BASE=self.temp/'app',HOME=home,CODEX_HOME=codex,
                                        PERSONAL=self.skills,SHARED=home/'.agents'/'skills',
                                        CACHE=codex/'plugins'/'cache'))
        self.enterContext(patch.object(bridge,'STORE',self.temp/'data'/'guanli'))
        self.enterContext(patch.object(github_public,'_open',side_effect=AssertionError('No real network')))
        self.enterContext(patch.object(bridge,'open_view',side_effect=AssertionError('No automatic preview')))
        self.search=self.enterContext(patch.object(github_public,'search',return_value={
            'items':[{'repo':'example/demo','description':'test','stars':1}],'warning':''}))
        self.sha='a'*40
        self.review=self.enterContext(patch.object(github_public,'inspect_repo',side_effect=self.inspect))
        self.download=self.enterContext(patch.object(github_public,'download',side_effect=self.payload))

    @staticmethod
    def cli(*args):
        return bridge.command(bridge.args_parser().parse_args(args))

    @staticmethod
    def ui(action,**kwargs):
        return bridge.desktop(dict(op='discover',action=action,**kwargs))

    def inspect(self,repo,path='',kind='auto'):
        kind='skill' if kind=='auto' else kind
        name='demo-'+kind
        return [dict(repo=repo,path=path,sha=self.sha,kind=kind,name=name,title=name,
                     description='测试创作资源',risks=[],license='MIT',dependencies=[],
                     samples=['demo.gif'],size=128,stars=1,updated='2026-01-01',
                     url='https://github.com/'+repo,homepage='https://example.com/')]

    def payload(self,item,folder):
        self.assertTrue(folder.resolve().is_relative_to(self.temp.resolve()))
        if item['kind']=='skill':
            text='---\nname: '+item['name']+'\ndescription: 测试技能\n---\n'+item['sha']
            (folder/'SKILL.md').write_bytes(text.encode())
        elif item['kind']=='media':
            (folder/'demo.gif').write_bytes(b'GIF89a')
            (folder/'examples.html').write_bytes(b'<p>Local demo</p>')
        elif item['kind']=='tool':
            (folder/'example.py').write_bytes(b'raise AssertionError("never run me")')
        else:
            self.fail('Bookmarks must not download files.')

    def staged(self,kind='skill'):
        row=self.ui('inspect',repo='example/demo',kind=kind)['items'][0]
        self.cli('discover','enqueue',row['id'])
        return row['id']

    def apply(self,key):
        output=self.cli('discover','apply',key,'--approve')
        result=output['results'][0]
        self.assertTrue(result['ok'],result)
        return next(x for x in output['records'] if x['id']==result['recordId'])

    def test_article_gate_and_local_only(self):
        self.assertTrue(self.cli('recommend','直接制作短片','--discover')['articleRequired'])
        self.assertTrue(self.cli('discover','search','做一个视频')['articleRequired'])
        self.assertTrue(self.ui('search',query='公众号和视频',afterArticle='true')['articleRequired'])
        self.assertTrue(self.cli('recommend','网页设计')['gaps'])
        self.search.assert_not_called()
        self.review.assert_not_called()
        self.download.assert_not_called()

    def test_empty_library_private_search_and_active_review(self):
        self.assertEqual(self.cli('status')['skills'],0)
        self.assertEqual(self.cli('status')['styles'],0)
        response=self.cli('recommend','做亲子视频，原稿有未公开标记QXZ','--after-article','--discover')
        self.assertTrue(response['gaps'])
        data=response['discovery']
        self.assertGreater(data['liveCount'],0)
        self.assertTrue(data['reviewed'])
        self.assertTrue(any(x['kind']=='skill' for x in data['reviewed']))
        self.assertTrue(any(x['kind']=='media' for x in data['reviewed']))
        self.search.assert_called_once_with(data['terms'],limit=6)
        self.assertNotIn('QXZ',str(self.search.call_args_list)+str(self.review.call_args_list))
        self.assertNotIn('QXZ',(bridge.STORE/discovery.CATALOG).read_text(encoding='utf8'))
        self.assertEqual(self.ui('state')['queue'],[])
        self.assertEqual(self.ui('state')['records'],[])
        self.download.assert_not_called()
        self.assertFalse(self.skills.exists())

    def test_public_input_filters_and_offline_fallback(self):
        for text in ('private@example.com','https://example.com','C:\\secret\\draft.txt','a'*64):
            with self.assertRaises(ValueError):
                self.cli('discover','search',text,'--public')
        self.search.assert_not_called()
        self.cli('discover','search','animation demo','--public')
        self.search.assert_called_once_with('animation demo',limit=6)
        self.search.side_effect=OSError('offline')
        data=self.ui('search',query='我想做一个网页')
        self.assertTrue(data['warning'])
        self.assertEqual(data['liveCount'],0)
        self.download.assert_not_called()

    def test_consent_required_and_scoped_to_single_review(self):
        skill=self.staged()
        media=self.staged('media')
        with self.assertRaises(ValueError):self.cli('discover','apply',skill)
        for value in ('yes',1,False,None):
            with self.assertRaises(ValueError):
                self.ui('apply',ids=[skill],approve=value)
        with self.assertRaises(ValueError):self.ui('apply',ids=['not-in-queue'],approve=True)
        self.download.assert_not_called()
        self.assertFalse(self.skills.exists())
        self.sha='b'*40
        result=self.ui('apply',ids=[skill],approve=True,repo='wrong/source',sha=self.sha)
        self.assertTrue(result['results'][0]['ok'],result)
        self.assertEqual([x['id'] for x in result['queue']],[media])
        self.download.assert_called_once()
        sent=self.download.call_args.args[0]
        self.assertEqual((sent['repo'],sent['sha']),('example/demo','a'*40))
        self.assertTrue((self.skills/'demo-skill').is_junction())
        scan_result=bridge.desktop(dict(op='scan',extra=[]))
        self.assertEqual(len(scan_result['items']),1)
        self.assertEqual(scan_result['items'][0]['resourceId'],result['records'][0]['id'])
        self.assertEqual(self.cli('search','demo-skill')['total'],1)
        with self.assertRaises(ValueError): self.ui('apply',ids=[skill],approve=True)

    def test_dedup_and_reject_stale_or_removed_reviews(self):
        key=self.staged()
        self.ui('enqueue',ids=[key,key])
        self.assertEqual(len(self.ui('state')['queue']),1)
        with self.assertRaises(ValueError):self.ui('settings',root=str(self.temp/'other'))
        self.ui('dequeue',ids=[key])
        with self.assertRaises(ValueError):self.ui('apply',ids=[key],approve=True)
        data=discovery._state(bridge)
        data['pool'][0]['reviewed']='2001-01-01T00:00:00+00:00'
        discovery._save(bridge,data)
        with self.assertRaises(ValueError):self.ui('enqueue',ids=[key])
        self.download.assert_not_called()
        self.apply(self.staged())
        duplicate=self.ui('inspect',repo='example/other')['items'][0]
        self.assertTrue(duplicate.get('duplicate') or duplicate.get('blocked'))
        with self.assertRaises(ValueError):self.ui('enqueue',ids=[duplicate['id']])
        self.download.assert_called_once()

    def test_changed_selection_requires_review(self):
        key=self.staged()
        data=discovery._state(bridge)
        data['queue'][0]['sha']='b'*40
        discovery._save(bridge,data)
        self.assertFalse(self.ui('apply',ids=[key],approve=True)['results'][0]['ok'])
        self.download.assert_not_called()

    def test_html_only_counts_as_sample(self):
        row=self.ui('inspect',repo='test/SpinKit',kind='media')['items'][0]
        url=self.ui('visit',id=row['id'],field='sample')['url']
        self.assertEqual(url,'https://github.com/test/SpinKit/blob/'+self.sha+'/demo.gif')
        self.ui('enqueue',ids=[row['id']])
        installed=self.apply(row['id'])
        (Path(installed['location'])/'demo.gif').unlink()
        result=self.cli('recommend','科普视频','--after-article')
        self.assertTrue(result['pages'])
        self.assertFalse(result['styles'])
        self.assertNotIn('缺少匹配的本机样例',result['gaps'])

    def test_media_gallery_removal_and_restore(self):
        record=self.apply(self.staged('media'))
        self.assertEqual(self.cli('status')['skills'],0)
        gallery=bridge.desktop(dict(op='scan',extra=[]))['styles']
        self.assertTrue(any(x['entry'].endswith('examples.html') for x in gallery))
        self.assertTrue(any(x['image'].endswith('demo.gif') for x in gallery))
        self.assertEqual(len(gallery),len(set(x['id'] for x in gallery)))
        self.assertEqual(self.cli('status')['styles'],len(gallery))
        with self.assertRaises(ValueError):self.ui('remove',id=record['id'])
        self.cli('discover','remove',record['id'],'--approve')
        self.assertEqual(self.cli('status')['styles'],0)
        self.assertTrue(Path(record['location']).is_dir())
        with self.assertRaises(ValueError):self.cli('discover','rollback',record['id'])
        self.ui('rollback',id=record['id'],approve=True)
        self.assertEqual(self.cli('status')['styles'],len(gallery))
        self.download.assert_called_once()

    def test_update_needs_fresh_approval_retains_history(self):
        previous=self.apply(self.staged())
        self.assertEqual(self.ui('updates')['updates'],[])
        self.sha='c'*40
        report=self.cli('discover','updates')
        self.assertEqual(len(report['updates']),1)
        update=report['updates'][0]
        self.assertEqual(update['updateId'],previous['id'])
        self.assertEqual(report['records'][0]['sha'],previous['sha'])
        self.ui('enqueue',ids=[update['id']])
        with self.assertRaises(ValueError): self.ui('apply',ids=[update['id']])
        self.download.assert_called_once()
        fresh=self.apply(update['id'])
        self.assertEqual(fresh['sha'],self.sha)
        self.assertTrue(fresh['canRollback'])
        self.assertTrue(Path(previous['location']).exists())
        self.cli('discover','rollback',fresh['id'],'--approve')
        self.assertEqual(self.ui('state')['records'][0]['sha'],previous['sha'])

    def test_tools_and_adapters_have_separate_approval(self):
        source=self.apply(self.staged('tool'))
        self.assertEqual(self.cli('status')['skills'],0)
        adapter=self.cli('discover','adapt',source['id'])['items'][0]
        self.assertTrue(adapter['adapter'])
        self.ui('enqueue',ids=[adapter['id']])
        self.assertFalse(self.skills.exists())
        with self.assertRaises(ValueError): self.ui('apply',ids=[adapter['id']])
        record=self.apply(adapter['id'])
        self.assertEqual(record['toolId'],source['id'])
        self.assertEqual(self.cli('status')['skills'],1)
        self.download.assert_called_once()

    def test_bookmark_only_and_manual_link_validation(self):
        row=self.apply(self.staged('link'))
        self.assertEqual(row['location'],'')
        self.assertEqual(self.ui('visit',id=row['id'],field='url')['url'],row['url'])
        with self.assertRaises(ValueError):self.ui('visit',id=row['id'],field='location')
        self.download.assert_not_called()
        self.assertEqual(self.cli('status')['skills'],0)

    def test_preferences_opt_in_and_disable(self):
        self.cli('preference','--scene','文档办公','--likes','不外发的个人备注')
        first=self.ui('state')
        self.assertFalse(first['profile'] or first['weekly'] or first['interests'])
        report=self.cli('discover','settings','--profile','--weekly')
        self.assertTrue(report['profile'] and report['weekly'])
        self.assertEqual(report['interests'],['文档办公'])
        self.assertNotIn('个人备注',str(report))
        cleared=self.ui('settings',profile=False,weekly=False)
        self.assertFalse(cleared['interests'] or cleared['due'])
        self.search.assert_not_called()
        self.review.assert_not_called()


if __name__=='__main__':
    unittest.main()
