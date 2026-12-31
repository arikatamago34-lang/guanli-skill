"""Offline checks. No network access and no persistent files."""
import io
import json
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parent))
import github_public as gh

SHA='b'*40
REPO='owner/library'
INFO=dict(full_name=REPO,license={'spdx_id':'MIT'},homepage='https://example.com/demo')
FRONT='---\nname: sample\ndescription: A test skill\n---\nRun npm with an API_KEY.'
ITEM=dict(repo=REPO,sha=SHA,path='skills/sample',kind='skill')


class GithubPublicTest(unittest.TestCase):
    def test_public_search(self):
        with patch.object(gh,'_get',return_value=json.dumps({'items':[dict(INFO,private=True),INFO]})) as fetch:
            response=gh.search('motion skills')
        self.assertEqual([x['repo'] for x in response['items']], [REPO])
        self.assertEqual(response['items'][0]['license'],'MIT')
        self.assertIn('motion+skills',fetch.call_args.args[0])
        with patch.object(gh,'_get',side_effect=AssertionError('must stay local')):
            for query in ('https://tracker.test', 'abc@company.com','C:\\Private','github_pat_secret','\n'):
                with self.assertRaises(ValueError):gh.search(query)

    def test_public_html_fallback(self):
        results=[dict(repo=dict(repository=dict(name='library',owner_login='owner')),
                      hl_trunc_description='<em>Motion</em> &amp; type')]
        data=dict(blackbirdSearchRoute=dict(results=results))
        with patch.object(gh,'_get',side_effect=OSError()), patch.object(gh,'_page',return_value=data):
            response=gh.search('motion')
        self.assertIn('公开网页',response['warning'])
        self.assertEqual(response['items'][0]['description'],'Motion & type')

    def test_manifest_only_review(self):
        files=['skills/sample/SKILL.md','skills/sample/preview/demo.gif','skills/sample/index.js',
               'tests/fake/SKILL.md','examples/foo/SKILL.md','template/SKILL.md']
        tree=[dict(path=path,type='blob',size=18) for path in files]
        with patch.object(gh,'_get',side_effect=[
            json.dumps(INFO),json.dumps([{'sha':SHA}]),json.dumps({'tree':tree}),FRONT]) as fetch:
            rows=gh.inspect_repo(REPO)
        self.assertEqual(len(rows),1)
        row=rows[0]
        self.assertEqual(row['name'],'sample')
        self.assertEqual(row['size'],54)
        self.assertEqual(row['kind'],'skill')
        self.assertEqual(row['samples'],['skills/sample/preview/demo.gif'])
        self.assertIn('Node.js',row['dependencies'])
        self.assertTrue(row['risks'])
        self.assertEqual(fetch.call_count,4)
        self.assertIn(SHA+'/skills/sample/SKILL.md',fetch.call_args.args[0])
        self.assertTrue(all('codeload.' not in args.args[0] for args in fetch.call_args_list))

    def test_html_subdirectory(self):
        meta=dict(codeViewRepoRoute=dict(refInfo=dict(currentOid=SHA)),
                  codeViewLayoutRoute=dict(repo=dict(ownerLogin='owner',name='library',public=True)))
        view=dict(codeViewTreeRoute=dict(path='skills/sample',refInfo=dict(currentOid=SHA),tree=dict(
            items=[dict(path='skills/sample/SKILL.md',contentType='file')])))
        with patch.object(gh,'_get',side_effect=[OSError(),FRONT]),patch.object(gh,'_page',side_effect=[meta,view]):
            row=gh.inspect_repo(REPO,'skills/sample')[0]
        self.assertEqual(row['sha'],SHA)
        self.assertIsNone(row['size'])
        self.assertTrue(row['risks'])

    def test_non_skills_and_broken_entries(self):
        tree=[dict(path='demo.gif',type='blob',size=222)]
        with patch.object(gh,'_inspect_tree',return_value=(gh._brief(INFO),SHA,tree,True)):
            self.assertEqual(gh.inspect_repo(REPO)[0]['kind'],'media')
            self.assertEqual(gh.inspect_repo(REPO,kind='link')[0]['size'],0)
            self.assertEqual(gh.inspect_repo(REPO,kind='tool')[0]['kind'],'tool')
            with self.assertRaises(ValueError):gh.inspect_repo(REPO,kind='skill')
            tree.append(dict(path='tests/fake',type='tree'))
            with self.assertRaises(ValueError):gh.inspect_repo(REPO,'tests/fake',kind='skill')
            tree.append(dict(path='SKILL.md',type='blob',size=20))
            with patch.object(gh,'_manifest',return_value='no front matter'):
                with self.assertRaises(ValueError):gh.inspect_repo(REPO)

    def test_unsafe_tree_items(self):
        tree=[dict(path='SKILL.md',type='blob',mode='100644',size=50),
              dict(path='data/link',type='blob',mode='120000',size=4)]
        with patch.object(gh,'_inspect_tree',return_value=(gh._brief(INFO),SHA,tree,True)),patch.object(gh,'_manifest',return_value=FRONT):
            self.assertIn('blocked',gh.inspect_repo(REPO)[0])
            self.assertNotIn('blocked',gh.inspect_repo(REPO,kind='link')[0])
            tree[1].update(path='assets/data',mode='100644',size=gh._MAX_BYTES+1)
            self.assertIn('blocked',gh.inspect_repo(REPO)[0])

    def test_refuse_malformed_origins(self):
        for repo in ('../test','o/n?t=4','o/..','o/.','x\\abc/xyz','https://x.com/x/y'):
            with self.assertRaises(ValueError):gh.inspect_repo(repo)
        for path in ('/test','a/../b','a  /x','con.abc','con .txt','a\\b','C:/temp','a..','xy.. /b','a//b'):
            with self.assertRaises(ValueError):gh.inspect_repo(REPO,path)
        with self.assertRaises(ValueError): gh._open('https://github.com@evil.example/abc',8)
        self.assertEqual(gh._website('https://127.0.0.1/login'),'')
        self.assertEqual(gh._website('https://user@github.com/'),'')
        self.assertEqual(gh._website('file:///C:/abc'),'')

    @staticmethod
    def source(names,sha=SHA):
        data=io.BytesIO()
        with zipfile.ZipFile(data,'w') as z:
            for name in names:
                path='library-'+sha+'/'+name
                if path.endswith('symlink'):
                    path=zipfile.ZipInfo(path)
                    path.external_attr=(stat.S_IFLNK|0o755)<<16
                z.writestr(path,FRONT)
        data.headers={'Content-Length':str(data.tell())}
        data.seek(0)
        return data

    def test_pinned_subtree(self):
        data=self.source(['README.md','skills/sample/SKILL.md','skills/sample/参考图/示例.png','skills/sample-2/SKILL.md'])
        with tempfile.TemporaryDirectory() as temp,patch.object(gh,'_open',return_value=data) as fetch:
            gh.download(ITEM,Path(temp))
            self.assertTrue(fetch.call_args.args[0].endswith('/zip/'+SHA))
            self.assertEqual((Path(temp)/'SKILL.md').read_text('utf8'),FRONT)
            self.assertTrue((Path(temp)/'参考图/示例.png').is_file())
            self.assertEqual(len(list(Path(temp).iterdir())),2)

    def test_unsafe_archives(self):
        for names in (['../evil'],['abc\\..\\evil'],['file:stream'],['.git/config'],['symlink'],
                      ['NUL.mp4'],['demo.gif','DEMO.GIF'],['test','test/child']):
            data=self.source(['skills/sample/'+name for name in names])
            with tempfile.TemporaryDirectory() as temp,patch.object(gh,'_open',return_value=data):
                with self.assertRaises(ValueError,msg=names):gh.download(ITEM,Path(temp))
                self.assertFalse(any(Path(temp).iterdir()))
        with tempfile.TemporaryDirectory() as temp:
            data=self.source(['skills/sample/SKILL.md'],sha='a'*40)
            with patch.object(gh,'_open',return_value=data),self.assertRaises(ValueError):
                gh.download(ITEM,Path(temp))
            with patch.object(gh,'_open',side_effect=AssertionError('no request')),self.assertRaises(ValueError):
                gh.download(dict(ITEM,sha='main'),Path(temp))


if __name__=='__main__':
    unittest.main()
