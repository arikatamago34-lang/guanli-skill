"""Read-only skill discovery. No imports or commands from discovered packages."""
import os, json, re, sys
from pathlib import Path
from datetime import datetime

BASE = Path(__file__).resolve().parent
HOME = Path.home()
CODEX_HOME = Path(os.environ.get('CODEX_HOME') or HOME/'.codex').expanduser().absolute()
PERSONAL = CODEX_HOME/'skills'
SHARED = HOME/'.agents/skills'
CACHE = CODEX_HOME/'plugins/cache'
SKIP = {'node_modules','__pycache__','tests','test','fixtures','examples','example','samples','workspace','plugin','cursor-plugin','dist','vendor','venv','build','target'}
def metadata(path):
    with path.open(encoding='utf-8-sig') as file:
        raw = file.read(65536)
    chunks = re.split(r'(?m)^---[ \t]*$',raw,2)
    front = chunks[1] if len(chunks)==3 and not chunks[0].strip() else ''
    def get(key):
        match = re.search(r'(?m)^'+key+r':[ \t]*(.*(?:\n[ \t]+.*)*)',front)
        if not match: return ''
        return ' '.join(re.sub(r'^[>|][+-]?\s*','',match[1]).strip(' \n"\'').split())
    return get('name'), get('description')[:2200]

def scan(extra=()):
    rows, issues, seen, names = [], [], {}, {}
    stats = dict(links=0, verified=0, merged=0, other=0)
    def warn(path,message):
        issues.append({'path':str(path),'message':str(message)})
    def add(folder, source, plugin=''):
        entry = folder/'SKILL.md'
        try:
            real = entry.resolve(strict=True)
            if real in seen:
                stats['merged'] += 1
                return
            name,desc = metadata(entry)
            valid = bool(re.fullmatch(r'[\w.-]{1,128}',name) and desc)
            if not valid: warn(entry,'缺少规范的名称或描述，需核对入口')
            name = name or folder.name
            if folder.is_junction() or folder.is_symlink():
                if not entry.samefile(real): raise ValueError('联接目标不一致')
                stats['verified'] += 1
            key = ((plugin+':') if plugin else '')+name
            if source == 'archive' and name.casefold() in names:
                main=names[name.casefold()]
                main['copies'].append(str(real))
                seen[real]=main
                stats['other']+=1
                return
            uid = source+'/'+key
            if any(r['id']==uid for r in rows):
                uid += '/'+str(real)
                warn(entry,'存在同名入口，请核对来源')
            row = dict(id=uid,name=name,slug=folder.name,source=source,plugin=plugin,
                       entry=str(entry),target=str(real),desc=desc,valid=valid,copies=[],
                       modified=int(entry.stat().st_mtime))
            seen[real]=row
            names.setdefault(name.casefold(),row)
            rows.append(row)
        except (ValueError,OSError,RuntimeError) as exc:
            warn(entry,exc)
    for root,src in [(PERSONAL,'personal'),(SHARED,'shared'),(PERSONAL/'.system','system')]:
        try:
            if not root.exists(): continue
            for folder in sorted(root.iterdir()):
                if folder.name.startswith('.'):continue
                if folder.is_junction() or folder.is_symlink():stats['links']+=1
                elif not (folder/'SKILL.md').is_file():continue
                add(folder,src)
        except OSError as exc: warn(root,exc)
    # One current cached version per plugin. Never infer activation from its cache.
    best={}
    def version(v): return tuple(map(int,re.findall(r'\d+',v.split('-')[0])))
    for path in sorted(CACHE.glob('*/*/*/skills/*/SKILL.md')):
        channel,plugin,v,_,skill,_=path.relative_to(CACHE).parts
        rank=(version(v),channel.endswith('remote'))
        if (plugin,skill) not in best or rank>best[plugin,skill][0]:
            best[plugin,skill]=(rank,path)
    for (plugin,_),(_,p) in best.items(): add(p.parent,'plugin',plugin)
    # Optional per-user migration settings are data, never executable code.
    local = BASE/'data'/'guanli'/'local.json'
    config = {}
    if local.is_file():
        try:
            obj = json.loads(local.read_text(encoding='utf-8-sig'))
            if isinstance(obj, dict): config=obj
        except (ValueError,OSError) as exc: warn(local,exc)
    roots = [Path(r) for r in config.get('roots',[]) if isinstance(r,str) and
             Path(r).is_absolute() and not Path(r).drive.startswith('\\')]
    examples = {}
    for key,info in config.get('examples',{}).items():
        if not isinstance(info,dict): continue
        fn = info.get('filename','')
        if (isinstance(fn,str) and re.fullmatch(r'[\w.-]+\.(?:png|jpe?g|gif|webp|mp4|webm)',fn,re.I)
                and (BASE/'ui'/'examples'/fn).is_file()):
            examples[key] = {'filename':fn,'label':str(info.get('label',key))}
    for root in dict.fromkeys([*roots, *map(Path,extra)]):
        if not root.is_dir():
            warn(root,'目录不存在或未连接')
            continue
        for here,dirs,files in os.walk(root,onerror=lambda exc:warn(exc.filename,exc)):
            path=Path(here)
            dirs[:]=sorted(d for d in dirs if d.casefold() not in SKIP and
                not re.search(r'-[a-f0-9]{16}$',d) and
                (not d.startswith('.') or d=='.agents') and not (path/d).is_junction()
                and not (path/d).is_symlink() and len(path.relative_to(root).parts)<12)
            if 'SKILL.md' in files: add(path,'archive')
    cards={}
    for filename in ['other','web','science','art','tools','office','plugins','special','curated']:
        file=BASE/(filename+'.json')
        if file.exists():cards.update(json.loads(file.read_text(encoding='utf-8-sig')))
    for row in rows:
        slug=row['slug']
        card=cards.get(slug) or cards.get(row['name'])
        if card and row['name'].lower()==slug.lower(): row['card']=card
    return dict(items=rows,stats=stats,issues=issues,examples=examples,roots=[str(x) for x in (PERSONAL,SHARED,CACHE,*roots)],extra=list(extra),
                time=datetime.now().strftime('%m-%d %H:%M'))
if __name__=='__main__':
    sys.stdout.buffer.write(json.dumps(scan(sys.argv[1:]),ensure_ascii=False).encode('utf-8'))
