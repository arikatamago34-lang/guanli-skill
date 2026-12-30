"""Director boards shared by the Windows UI and the local skill.

Each save appends an immutable project snapshot. Selection, authorizations and
personal settings are deliberately not part of the board format.
"""
from contextlib import closing
from datetime import datetime
import json
import re
import sqlite3
import sys
import uuid
from pathlib import Path


ARTICLE_TEXT = ('article', 'thesis', 'discussion')
PROJECT_TEXT = (*ARTICLE_TEXT, 'brief', 'script', 'dialogue', 'captions', 'art', 'sound', 'review', 'notes')
SHOT_TEXT = ('title', 'purpose', 'source', 'visual', 'camera', 'voice', 'subtitle', 'sound',
             'transition', 'materials', 'skill', 'notes')
SHOT_EDITABLE = {'duration', 'styles', *SHOT_TEXT}
MAX_BYTES = 4 * 1024 * 1024


def add_args(subparsers):
    parser = subparsers.add_parser('board', help='导演工作台的项目和历史稿')
    commands = parser.add_subparsers(dest='boardOp', required=True)
    commands.add_parser('list', help='列出各项目的最新版本')
    get = commands.add_parser('get', help='查看完整项目或指定历史版本')
    get.add_argument('id')
    get.add_argument('--version', type=int)
    save = commands.add_parser('save', help='新建项目，或用当前 id 和 version 保存新版本')
    article = commands.add_parser('article', help='新建文章，或只修订文章、标题、核心观点与讨论记录')
    article.add_argument('--id', help='修改已有项目时与 --version 一起提供')
    article.add_argument('--version', type=int, help='修改前的项目版本')
    patch = commands.add_parser('patch', help='只更新一个镜头的指定字段')
    patch.add_argument('id')
    patch.add_argument('--version', type=int, required=True)
    patch.add_argument('--shot', required=True, help='镜头的稳定 id')
    for command in (save, article, patch):
        command.add_argument('--file', default='-', help='UTF-8 JSON 文件，默认从标准输入读取')


def _json_input(filename):
    if filename == '-':
        raw = sys.stdin.buffer.read(MAX_BYTES + 1)
    else:
        with Path(filename).open('rb') as f:
            raw = f.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError('导演稿不能超过 4 MiB')
    try:
        return json.loads(raw.decode('utf-8-sig'))
    except (ValueError, RecursionError) as exc:
        raise ValueError('请输入有效的 UTF-8 JSON 对象') from exc


def _fields(obj, allowed, label):
    if not isinstance(obj, dict):
        raise ValueError(label + '必须是 JSON 对象')
    unknown = set(obj) - allowed
    if unknown:
        raise ValueError(label + '包含不支持的字段 ' + str(next(iter(unknown)))[:80])


def _text(value, field, maxlen):
    if not isinstance(value, str) or len(value) > maxlen or '\0' in value:
        raise ValueError(f'{field} 需要文本，最多 {maxlen} 个字符')
    return value


def _names(values, field):
    if not isinstance(values, list) or len(values) > 500:
        raise ValueError(field + ' 需要最多 500 项的文本数组')
    names = [_text(x, field, 1200).strip() for x in values]
    if '' in names:
        raise ValueError(field + ' 中不能有空值')
    return list(dict.fromkeys(names))


def _id(value):
    if not isinstance(value, str) or not re.fullmatch('[a-f0-9]{16}', value):
        raise ValueError('请使用项目列表中的项目编号')
    return value


def _version(value, new=False):
    if type(value) is not int or not (value == 0 if new else 1 <= value <= 2**63 - 2):
        raise ValueError('新项目的版本应为 0' if new else '请指定有效的版本号')
    return value


def _shot(raw):
    _fields(raw, SHOT_EDITABLE | {'id'}, '分镜')
    sid = raw.get('id', '')
    if sid == '':
        sid = uuid.uuid4().hex[:16]
    if not isinstance(sid, str) or not re.fullmatch(r'[\w-]{1,80}', sid):
        raise ValueError('镜头编号限 1 至 80 位文字、数字、下划线或短横线')
    duration = raw.get('duration', 0)
    if type(duration) not in (int, float) or not 0 <= duration <= 86400:
        raise ValueError('单个镜头时长应为 0 至 86400 之间的秒数')
    return dict(id=sid, duration=duration, styles=_names(raw.get('styles', []), 'styles'),
                **{k: _text(raw.get(k, ''), k, 12000) for k in SHOT_TEXT})


def _project(raw):
    _fields(raw, {'id', 'version', 'updated', 'title', 'skills', 'shots', *PROJECT_TEXT}, '项目')
    title = _text(raw.get('title', ''), '项目标题', 200).strip()
    if not title:
        raise ValueError('请填写项目标题')
    pid = raw.get('id', '')
    version = _version(raw.get('version', 0), new=pid == '')
    shots = raw.get('shots', [])
    if not isinstance(shots, list) or len(shots) > 500:
        raise ValueError('分镜需要最多 500 项的数组')
    shots = [_shot(x) for x in shots]
    if len({s['id'] for s in shots}) != len(shots):
        raise ValueError('镜头编号重复，请分别设置唯一编号')
    return dict(id=_id(pid) if pid != '' else uuid.uuid4().hex[:16], version=version,
                title=title, shots=shots, skills=_names(raw.get('skills', []), 'skills'),
                **{k: _text(raw.get(k, ''), k, 120000) for k in PROJECT_TEXT})


def _get(db, pid, version):
    if version is None:
        row = db.execute('SELECT payload FROM drafts WHERE id=? ORDER BY version DESC LIMIT 1',
                         (pid,)).fetchone()
    else:
        row = db.execute('SELECT payload FROM drafts WHERE id=? AND version=?',
                         (pid, version)).fetchone()
    if row is None:
        raise ValueError('未找到该项目或指定版本')
    # Older snapshots remain immutable on disk, including when restored.
    project = json.loads(row[0])
    for key in ARTICLE_TEXT:
        project.setdefault(key, '')
    for shot in project['shots']:
        shot.setdefault('source', '')
    return project


def _read(path, req):
    listing = req['op'] == 'boardList'
    if not listing:
        pid = _id(req.get('id'))
        version = req.get('version')
        if version is not None:
            _version(version)
    if not path.is_file() or not path.stat().st_size:
        if listing:
            return {'projects': []}
        raise ValueError('还没有保存导演项目')
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True, timeout=10)) as db:
        if not listing:
            return _get(db, pid, version)
        db.row_factory = sqlite3.Row
        rows = db.execute("""
            SELECT id, title, version, updated, shotCount, duration FROM drafts
            JOIN (SELECT id, MAX(version) AS version FROM drafts GROUP BY id)
            USING (id, version) ORDER BY updated DESC, id
        """)
        return {'projects': [dict(r) for r in rows]}


def _save(path, raw):
    board = _project(raw)
    # Older clients omit fields they do not know. Preserve missing values by
    # stable shot id, never by row position. Explicit empty strings still clear.
    if board['version'] and (not all(k in raw for k in ARTICLE_TEXT) or
                             'shots' not in raw or any('source' not in s for s in raw['shots'])):
        prior = _read(path, dict(op='boardGet', id=board['id'], version=board['version']))
        for key in ARTICLE_TEXT:
            if key not in raw:
                board[key] = prior[key]
        if 'shots' not in raw:
            board['shots'] = prior['shots']
        else:
            sources = {s['id']: s['source'] for s in prior['shots']}
            for shot, original in zip(board['shots'], raw['shots']):
                if 'source' not in original:
                    shot['source'] = sources.get(shot['id'], '')
    expected = board['version']
    board['version'] += 1
    board['updated'] = datetime.now().astimezone().isoformat(timespec='microseconds')
    payload = json.dumps(board, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
    if len(payload.encode('utf-8')) > MAX_BYTES:
        raise ValueError('导演稿不能超过 4 MiB')
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        # Serialise version checks and appends across CLI and desktop processes.
        db.execute('BEGIN IMMEDIATE')
        db.execute("""
            CREATE TABLE IF NOT EXISTS drafts (
                id TEXT NOT NULL, version INTEGER NOT NULL, updated TEXT NOT NULL,
                title TEXT NOT NULL, shotCount INTEGER NOT NULL, duration REAL NOT NULL,
                payload TEXT NOT NULL, PRIMARY KEY (id, version)
            )
        """)
        latest = db.execute('SELECT MAX(version) FROM drafts WHERE id=?', (board['id'],)).fetchone()[0]
        if (latest or 0) != expected:
            raise ValueError('项目版本已变化或不存在，请先读取最新版，核对后再保存。原稿已保留。')
        db.execute('INSERT INTO drafts VALUES (?,?,?,?,?,?,?)',
                   (board['id'], board['version'], board['updated'], board['title'],
                    len(board['shots']), round(sum(x['duration'] for x in board['shots']), 6), payload))
    return board


def dispatch(req, store):
    path = Path(store) / 'boards' / 'director.sqlite3'
    if req['op'] == 'board':
        action = req['boardOp']
        if action == 'save':
            req = dict(op='boardSave', project=_json_input(req['file']))
        elif action == 'article':
            pid, version = req.get('id'), req.get('version')
            if (pid is None) != (version is None):
                raise ValueError('修改已有文章时须同时提供 --id 和 --version')
            changes = _json_input(req['file'])
            _fields(changes, {'title', *ARTICLE_TEXT}, '文章修改')
            if not changes:
                raise ValueError('请提供要修改的文章字段')
            if pid is None or 'article' in changes:
                if not _text(changes.get('article', ''), 'article', 120000).strip():
                    raise ValueError('请提供完整的文章正文')
            board = {} if pid is None else _read(
                path, dict(op='boardGet', id=pid, version=_version(version)))
            board.update(changes)
            req = dict(op='boardSave', project=board)
        elif action == 'patch':
            changes = _json_input(req['file'])
            _fields(changes, SHOT_EDITABLE, '镜头修改')
            if not changes:
                raise ValueError('请提供要修改的镜头字段')
            board = _read(path, dict(req, op='boardGet', version=_version(req['version'])))
            shot = next((x for x in board['shots'] if x['id'] == req['shot']), None)
            if shot is None:
                raise ValueError('未找到该镜头编号')
            shot.update(changes)
            req = dict(op='boardSave', project=board)
        elif action in ('list', 'get'):
            req = dict(req, op='board' + action.title())
        else:
            raise ValueError('未知的导演工作台命令')
    if req['op'] in ('boardList', 'boardGet'):
        return _read(path, req)
    if req['op'] == 'boardSave':
        return _save(path, req.get('project'))
    raise ValueError('未知的导演工作台请求')
