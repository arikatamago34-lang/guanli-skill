"""Probe a fresh local Codex process without starting a chat or running a skill."""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading


def probe(cwd):
    exe = shutil.which('codex.exe') or shutil.which('codex')
    if not exe:
        raise RuntimeError('找不到 Codex 命令行程序')
    proc = subprocess.Popen(
        [exe, 'app-server', '--stdio'], cwd=cwd, stdin=subprocess.PIPE,
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
    )
    expired = threading.Event()

    def timeout():
        expired.set()
        if proc.poll() is None:
            proc.kill()

    timer = threading.Timer(45, timeout)
    timer.start()

    def request(method, ident=None, params=None):
        message = {'method': method}
        if ident is not None:
            message.update(id=ident, params=params)
        proc.stdin.write((json.dumps(message, ensure_ascii=False) + '\n').encode())
        proc.stdin.flush()
        if ident is None:
            return
        for line in proc.stdout:
            reply = json.loads(line)
            if reply.get('id') != ident:
                continue
            if 'error' in reply:
                raise RuntimeError(f"{method} 返回错误 {reply['error'].get('code')}")
            return reply['result']
        if expired.is_set():
            raise RuntimeError(f'{method} 在 45 秒内未收到响应')
        raise RuntimeError(f'{method} 未收到响应，请核对 Codex 本地运行目录权限')

    try:
        init = request('initialize', 1, {'clientInfo': {'name': 'skillhub_verify', 'version': '1.0'}})
        request('initialized')
        response = request('skills/list', 2, {'cwds': [str(cwd)], 'forceReload': True})
        for item in response['data']:
            if Path(item['cwd']).resolve() == cwd:
                return Path(init['codexHome']), item['skills']
        raise RuntimeError('没有收到目标目录的技能清单')
    finally:
        timer.cancel()
        try:
            proc.stdin.close()
        except OSError:
            pass
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()
        proc.stdout.close()


def field(front, key):
    match = re.search(r'(?m)^' + key + r':[ \t]*(.*(?:\n[ \t]+.*)*)', front)
    if not match:
        return ''
    text = re.sub(r'^[>|][+-]?\s*', '', match[1]).strip()
    return ' '.join(text.strip("\"'").split())


def check(cwd, name):
    home, skills = probe(cwd)
    expected = home / 'skills' / name / 'SKILL.md'
    explicit = [s for s in skills if s['name'] == name]
    report = dict(cwd=str(cwd), name=name, matches=len(explicit), enabled=False,
                  path_matches=False, description_matches=False, passed=False)
    if not expected.is_file():
        report['error'] = '当前 Codex 主目录缺少目标入口'
        return report
    chunks = re.split(r'(?m)^---[ \t]*$', expected.read_text(encoding='utf-8-sig'), 2)
    if len(chunks) != 3 or chunks[0].strip() or field(chunks[1], 'name') != name:
        report['error'] = '目标入口的名称或 frontmatter 有误'
        return report
    description = field(chunks[1], 'description')
    for skill in explicit:
        path = Path(skill['path'])
        if not path.is_file() or not path.samefile(expected):
            continue
        report.update(enabled=skill.get('enabled') is True, path=str(path), path_matches=True,
                      description_matches=bool(description and '[TODO' not in description and
                                               ' '.join(skill['description'].split()) == description),
                      scope=skill.get('scope'))
        report['passed'] = report['enabled'] and report['description_matches']
        if report['passed']:
            break
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cwd', type=Path, default=Path.cwd())
    parser.add_argument('--name', default='guanli-skill')
    args = parser.parse_args()
    try:
        if not re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9._-]{0,99}', args.name):
            raise ValueError('技能名称无效')
        result = check(args.cwd.resolve(strict=True), args.name)
    except (RuntimeError, OSError, ValueError, KeyError, TypeError) as exc:
        result = dict(name=args.name, passed=False,
                      error=str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__)
    sys.stdout.buffer.write((json.dumps(result, ensure_ascii=False) + '\n').encode())
    sys.exit(0 if result['passed'] else 1)
