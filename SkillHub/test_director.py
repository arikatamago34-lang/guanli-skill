"""Board tests are isolated from personal settings and the real project library."""
import argparse
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
import io
import json
from pathlib import Path
import sqlite3
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import director
import bridge


class TestDirector(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.store = Path(temp.name) / '临时 配置#1'
        self.parser = argparse.ArgumentParser()
        director.add_args(self.parser.add_subparsers(dest='op'))

    def call(self, *args, data=None):
        req = vars(self.parser.parse_args(['board', *args]))
        raw = json.dumps(data, ensure_ascii=False).encode('utf-8-sig')
        with patch('sys.stdin', io.TextIOWrapper(io.BytesIO(raw))):
            return director.dispatch(req, self.store)

    def save(self, **project):
        return director.dispatch(dict(op='boardSave', project=project), self.store)

    def test_read_only_and_separate_storage(self):
        self.assertEqual(self.call('list'), {'projects': []})
        self.assertFalse(self.store.exists())
        self.store.mkdir()
        old = self.store / 'studio.json'
        old.write_text('{"version":1,"selection":["V1"]}', encoding='utf8')
        first = self.save(title='课堂短片')
        self.assertEqual(first['shots'], [])
        self.assertEqual(self.call('get', first['id']), first)
        self.assertEqual(old.read_text(encoding='utf8'), '{"version":1,"selection":["V1"]}')

    def test_round_trip_versions_and_local_edit(self):
        script = '  第一场\n\n  第二场\n'
        first = self.call('save', data=dict(
            title='纸上故事', script=script, skills=['a', 'b'],
            shots=[dict(id='第一幕', duration=2.1, styles=['A2', 'V1'], visual='留白'),
                   dict(duration=4, notes='不改这条')]))
        self.assertEqual(first['version'], 1)
        pid = first['id']
        filename = self.store/'镜头修改.json'
        filename.write_text('{"duration":2.4,"styles":["A3"]}', encoding='utf-8-sig')
        second = self.call('patch', pid, '--shot', '第一幕', '--version', '1', '--file', str(filename))
        self.assertEqual(second['shots'][0], dict(first['shots'][0], duration=2.4, styles=['A3']))
        self.assertEqual(second['shots'][1], first['shots'][1])
        self.assertEqual(second['script'], script)
        self.assertEqual(self.call('get', pid, '--version', '1'), first)
        self.assertEqual(self.call('get', pid), second)
        self.assertEqual(self.call('list')['projects'], [dict(
            id=pid, version=2, title='纸上故事', updated=second['updated'], shotCount=2, duration=6.4)])
        self.assertRaises(ValueError, self.save, **first)
        self.assertRaises(ValueError, self.call, 'patch', pid, '--version', '1', '--shot', '第一幕', data={'title': '旧'})
        self.assertRaises(ValueError, self.call, 'patch', pid, '--version', '2', '--shot', '第一幕', data={'id': '新'})
        self.assertRaises(ValueError, self.call, 'patch', pid, '--version', '2', '--shot', '999', data={'title': '新'})
        self.assertEqual(self.call('get', pid), second)
        third = self.save(**dict(second, title='复审'))
        self.assertEqual(third['version'], 3)
        self.assertEqual(director.dispatch(dict(op='boardGet', id=pid, version=2), self.store), second)

    def test_article_before_any_shots(self):
        body = '  老街的书店怎么又开门了？\n\n居民们凑起租金，留住了这间书店。\n'
        draft = self.call('article', data={'title': '老街书店', 'article': body})
        pid = draft['id']
        self.assertEqual(draft['article'], body)
        self.assertEqual(draft['shots'], [])
        self.assertEqual(draft['skills'], [])
        self.assertTrue(all(draft[k] == '' for k in ('thesis','discussion','script','art','sound')))
        summary = self.call('list')['projects'][0]
        self.assertEqual((summary['shotCount'], summary['duration']), (0, 0))
        changes = self.store/'文章讨论.json'
        changes.write_text('{"thesis":"街坊共同维持书店","discussion":"还需说明为什么愿意出钱"}',
                           encoding='utf-8-sig')
        second = self.call('article', '--id', pid, '--version', '1', '--file', str(changes))
        self.assertEqual(second['article'], body)
        self.assertEqual(second['thesis'], '街坊共同维持书店')
        self.assertEqual(second['discussion'], '还需说明为什么愿意出钱')
        self.assertEqual(second['version'], 2)
        self.assertEqual(self.call('get', pid, '--version', '1'), draft)
        self.assertEqual(self.call('get', pid), second)
        self.assertRaises(ValueError, self.call, 'article', '--id', pid, '--version', '1',
                          data={'article': '过期的修改'})
        self.assertEqual(self.call('get', pid), second)

    def test_article_and_shot_edits_stay_separate(self):
        first = self.save(title='旧稿', article='旧文', thesis='观点', script='旁白', art='水墨',
                          dialogue='台词', skills=['demo'],
                          shots=[dict(id='s1', source='第 1 段', styles=['A1'], duration=2)])
        pid = first['id']
        second = self.call('article', '--id', pid, '--version', '1',
                           data={'article':'文章第二版','discussion':'补充例证'})
        self.assertEqual(second, dict(first, article='文章第二版', discussion='补充例证',
                                      version=2, updated=second['updated']))
        third = self.call('patch', pid, '--shot', 's1', '--version', '2', data={'source':'第 2 段'})
        self.assertEqual(third['article'], second['article'])
        self.assertEqual(third['shots'], [dict(first['shots'][0], source='第 2 段')])
        restored = self.save(**dict(first, version=3))
        self.assertEqual(restored, dict(first, version=4, updated=restored['updated']))
        self.assertEqual(self.call('get', pid, '--version', '3'), third)

    def test_legacy_snapshots_and_older_clients(self):
        first = self.save(title='旧版', script='原稿', shots=[dict(id='s1'), dict(id='s2')])
        pid = first['id']
        def legacy(board):
            old = {k:v for k,v in board.items() if k not in director.ARTICLE_TEXT}
            old['shots'] = [{k:v for k,v in s.items() if k!='source'} for s in board['shots']]
            return old
        raw = json.dumps(legacy(first), ensure_ascii=False)
        dbfile = self.store/'boards'/'director.sqlite3'
        with closing(sqlite3.connect(dbfile)) as db, db:
            db.execute('UPDATE drafts SET payload=? WHERE id=?', (raw,pid))
        self.assertEqual(self.call('get', pid), first)
        second = self.save(**dict(first, article='全文', thesis='论点', discussion='补充例子',
                                  shots=[dict(s, source='段落'+s['id']) for s in first['shots']]))
        old_client = legacy(second)
        old_client['shots'].reverse()
        third = self.save(**old_client)
        self.assertEqual(third['shots'], second['shots'][::-1])
        for key in director.ARTICLE_TEXT:
            self.assertEqual(third[key], second[key])
        fourth = self.save(**dict(third, discussion=''))
        self.assertEqual(fourth['discussion'], '')
        self.assertEqual(self.call('get', pid, '--version', '1'), first)
        with closing(sqlite3.connect(dbfile)) as db:
            self.assertEqual(db.execute('SELECT payload FROM drafts WHERE id=? AND version=1',
                                        (pid,)).fetchone()[0],raw)

    def test_article_input_scope_and_limits(self):
        valid = dict(title='文章', article='全文')
        for bad in [dict(title='标题'), dict(article='全文'), dict(title='标题', article=' \t'),
                    dict(valid, discussion={}), dict(valid, thesis=False), dict(valid, article='x'*120001),
                    dict(valid, approved=True), dict(valid, shots=[]), dict(valid, script='台词'),
                    dict(valid, id='a'*16, version=1), dict(valid, styles=[]), {}]:
            self.assertRaises(ValueError,self.call,'article',data=bad)
        self.assertRaises(ValueError,self.save,title='镜头',shots=[dict(source='x'*12001)])
        self.assertEqual(self.call('list'), {'projects': []})
        first = self.call('article', data=valid)
        for flags in [('--id',first['id']), ('--version','1'),
                      ('--id',first['id'],'--version','0'), ('--id','bad','--version','1')]:
            self.assertRaises(ValueError,self.call,'article',*flags,data=valid)
        self.assertEqual(self.call('get', first['id']), first)

    def test_reject_invalid_data(self):
        for bad in [dict(title=' '), dict(title='a'*201), dict(skills='x'), dict(shots=[{}]*501),
                    dict(approved=True), dict(id='../../no'), dict(shots=[dict(id='1'), dict(id='1')]),
                    dict(script='x'*120001), dict(shots=[dict(notes='x'*12000)]*360)]:
            self.assertRaises(ValueError, self.save, **dict({'title': '测试'}, **bad))
        for bad in [dict(duration=x) for x in (-1, 86401, '5', True, float('nan'), float('inf'))] + [
                dict(styles=['']), dict(id='../xyz'), dict(approval=True), dict(materials={})]:
            self.assertRaises(ValueError, self.save, title='测试', shots=[bad])
        self.assertEqual(self.call('list'), {'projects': []})

    def test_conflict(self):
        board = self.save(title='协作')
        def compete(title):
            try:
                return self.save(**dict(board, title=title))
            except ValueError:
                return None
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(compete, ('a', 'b')))
        self.assertEqual(results.count(None), 1)
        self.assertIn(self.call('get', board['id']), results)

    def test_desktop_cli_round_trip(self):
        def cli(*args):
            return bridge.command(bridge.args_parser().parse_args(['board', *args]))

        with patch.object(bridge, 'STORE', self.store):
            self.assertEqual(cli('list'), {'projects': []})
            first = bridge.desktop(dict(op='boardSave', project={
                'title': '第一版', 'shots': [{'id': 's01', 'styles': ['A1']}] }))
            self.assertEqual(cli('get', first['id']), first)
            change = self.store/'改写.json'
            change.write_text('{"styles":["A2"]}', encoding='utf8')
            second = cli('patch', first['id'], '--version', '1', '--shot', 's01', '--file', str(change))
            self.assertEqual(bridge.desktop(dict(op='boardGet', id=first['id'])), second)
            self.assertEqual(cli('get', first['id'], '--version', '1'), first)
            self.assertEqual(bridge.desktop(dict(op='boardList')), cli('list'))
            change.write_text('{"article":"书店再次开张了。"}', encoding='utf8')
            third = cli('article', '--id', first['id'], '--version', '2', '--file', str(change))
            self.assertEqual(third['shots'], second['shots'])
            self.assertEqual(bridge.desktop(dict(op='boardGet', id=first['id'])), third)


if __name__ == '__main__':
    unittest.main()
