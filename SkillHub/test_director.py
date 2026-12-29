"""Board tests are isolated from personal settings and the real project library."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import io
import json
from pathlib import Path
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


if __name__ == '__main__':
    unittest.main()
