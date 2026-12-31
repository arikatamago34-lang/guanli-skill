"""Anonymous GitHub catalogue, read-only reviews, and consent-gated pinned ZIP download.

Only the store calls download(). Search and reviews retrieve public metadata and
small text manifests. Never use the caller's GitHub credentials, git or shell.
"""
from concurrent.futures import ThreadPoolExecutor
import html
import json
from pathlib import Path, PurePosixPath
import re
import stat
import tempfile
import time
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, Request
from urllib.error import URLError, HTTPError
from zipfile import ZipFile, BadZipFile, ZIP_STORED, ZIP_DEFLATED


_API = 'https://api.github.com'
_SITE = 'https://github.com'
_RAW = 'https://raw.githubusercontent.com'
_HOSTS = {'api.github.com','github.com','raw.githubusercontent.com','codeload.github.com'}
_SHA = re.compile('[a-f0-9]{40}')
_REPO = re.compile(r'[a-zA-Z0-9][a-zA-Z0-9-]{0,38}/[a-zA-Z0-9_.-]{1,100}')
_MEDIA = {'.jpg','.jpeg','.png','.webp','.gif','.mp4','.webm','.html','.htm'}
_BINARY = {'.exe','.com','.dll','.sys','.scr','.msi','.lnk','.url','.bat','.cmd','.vbs','.ps1'}
_SCRIPT = {'.py','.rb','.sh','.js','.mjs','.ts','.jsx','.tsx','.psm1'}
_MAX_BYTES = 160*1024**2
_MAX_ZIP = 96*1024**2
_MAX_FILES = 4000


def _require(ok, msg):
    if not ok:
        raise ValueError(msg)


def _safe_path(path):
    _require(isinstance(path,str) and 0<len(path)<=512, '项目路径无效或过长。')
    _require(len(path.split('/'))<=32, '项目目录层数过深。')
    for part in path.split('/'):
        _require(part and part==part.strip() and not part.endswith('.') and len(part)<=240 and
                 not re.search(r'[\x00-\x1f<>:"\\|?*\x7f]',part) and
                 not re.fullmatch(r'(?i)(?:con|prn|aux|nul|conin\$|conout\$|(?:com|lpt)[0-9¹²³])',part.split('.')[0].rstrip()) and
                 part.casefold()!='.git' and not re.fullmatch(r'(?i)git~[0-9]+',part), '项目包含 Windows 不支持的文件名或不安全的路径。')
    return path


def _check(repo, path):
    _require(isinstance(repo,str) and _REPO.fullmatch(repo) and not repo.endswith('.'), '请输入有效的 GitHub 仓库名 owner/repo。')
    _require(isinstance(path,str), '请使用仓库内的相对目录。')
    if path:
        _safe_path(path)


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # A moved repository has a new owner. Show its origin for a new review.
        raise ValueError('仓库已跳转，请核对 GitHub 当前的所有者和仓库名后重新检查。')


def _open(url,timeout):
    u=urlsplit(url)
    _require(u.scheme=='https' and u.netloc in _HOSTS and not u.fragment,'仅支持 GitHub 公开来源。')
    req=Request(url,headers={'User-Agent':'Skill-Hub-Discovery/4.0','Accept-Encoding':'identity'})
    return build_opener(_NoRedirect()).open(req,timeout=timeout)


def _get(url,limit=2*1024**2):
    with _open(url,9) as r:
        data=r.read(limit+1)
        _require(len(data)<=limit, 'GitHub 元数据过大，请指定更小的仓库。')
        return data.decode('utf-8-sig')


def _page(url):
    raw=_get(url,6*1024**2)
    block=re.search(r'<script[^>]*data-target="react-app\.embeddedData"[^>]*>(.*?)</script>',raw,re.S)
    _require(block,'暂时无法读取 GitHub 公开页面。')
    return json.loads(block[1])['payload']


def _text(value,limit=650):
    return ' '.join(str(value or '').split())[:limit]


def _website(url):
    try:
        p=urlsplit(url or '')
        if (url and len(url)<=800 and p.scheme=='https' and p.hostname and
                re.fullmatch(r'[a-z0-9.-]+\.[a-z]{2,24}',p.hostname) and
                p.netloc==p.hostname and not p.hostname.endswith('.local') and
                not re.search(r'[\s"\\<>]',url)):
            return url
    except ValueError:
        pass
    return ''


def _brief(item):
    repo=item['full_name']
    _check(repo,'')
    lic=item.get('license') or {}
    license_id=lic.get('spdx_id')
    return dict(repo=repo,path='',title=repo.split('/')[1],url=f'{_SITE}/{repo}',
                stars=int(item.get('stargazers_count') or 0),
                description=_text(item.get('description')),
                updated=_text(item.get('pushed_at') or item.get('updated_at'),32),
                license=_text(license_id if license_id!='NOASSERTION' else '',64) or '待核对',
                homepage=_website(item.get('homepage')))


def _search_html(query):
    data=_page(_SITE+'/search?'+urlencode({'q':query,'type':'repositories'}))
    payload=data.get('blackbirdSearchRoute',data)
    for hit in payload['results']:
        if hit.get('archived') or hit.get('public') is False:
            continue
        repo=hit['repo']['repository']
        yield dict(full_name=repo['owner_login']+'/'+repo['name'],stargazers_count=hit.get('followers'),
                   updated_at=repo.get('updated_at'),
                   description=html.unescape(re.sub('<[^>]*>','',hit.get('hl_trunc_description') or '')))


_NETWORK=(OSError,URLError,UnicodeError,ValueError,KeyError,TypeError,IndexError)


def search(query,limit=6):
    """Short public terms only. The private-topic mapper runs before this function."""
    _require(isinstance(query,str) and re.fullmatch(r'[\w. +#-]{1,100}',query) and query.strip() and
             not re.search(r'(?i)(?:gh[pousr]_|github_pat_|sk-[a-z0-9_-]{16,})',query),
             '请输入 1–100 字的公开关键词，请勿提供凭据、路径或全文。')
    limit=max(1,min(12,int(limit)))
    warning=''
    params=urlencode(dict(q=query.strip()+' archived:false',per_page=limit))
    try:
        data=json.loads(_get(_API+'/search/repositories?'+params))
        rows=data['items']
        if data.get('incomplete_results'):
            warning='GitHub 本次返回了部分结果。'
    except _NETWORK:
        try:
            rows=list(_search_html(query.strip()))
            warning='GitHub 接口暂不可用，已通过公开网页检索。许可证需在安装前核对。'
        except _NETWORK as err:
            raise ValueError('GitHub 搜索受限或网络暂不可用。请稍后重试，也可直接检查仓库地址。') from err
    items=[]
    for row in rows:
        if row.get('private') or row.get('archived') or row.get('disabled'):
            continue
        try:
            items.append(_brief(row))
        except (KeyError,TypeError,ValueError):
            continue
    return dict(items=items[:limit],warning=warning)


def _html_tree(route,prefix=''):
    tree=route['tree']['items']
    return [dict(path=x['path'],type='tree' if x['contentType']=='directory' else
                 'blob' if x['contentType']=='file' else 'other') for x in tree
            if not prefix or x['path'].startswith(prefix+'/')]


def _folder(repo,sha,sub):
    value=_page(f'{_SITE}/{repo}/tree/{sha}/{quote(sub)}')['codeViewTreeRoute']
    _require(value['refInfo']['currentOid']==sha and value['path']==sub,'项目目录或版本不匹配。')
    return _html_tree(value,sub)


def _inspect_web(repo,path):
    data=_page(f'{_SITE}/{repo}')
    route=data['codeViewRepoRoute']
    state=data['codeViewLayoutRoute']['repo']
    _require(state.get('public') and not state.get('isArchived') and
             (state['ownerLogin']+'/'+state['name']).casefold()==repo.casefold(),
             '仅支持来源一致且未归档的公开仓库。')
    about=data.get('sidebarAbout') or {}
    base=_brief(dict(full_name=state['ownerLogin']+'/'+state['name'],description=about.get('description'),
                     homepage=about.get('website'),stargazers_count=about.get('stargazerCount')))
    sha=route['refInfo']['currentOid']
    _require(_SHA.fullmatch(sha),'无法确定项目版本。')
    nodes=_folder(repo,sha,path) if path else _html_tree(route)
    if not path and not any(n['path']=='SKILL.md' for n in nodes):
        for sub in ('skills','.agents/skills','.claude/skills'):
            if any(n['path']==sub and n['type']=='tree' for n in nodes):
                nodes.extend(_folder(repo,sha,sub))
                break
    return base,sha,nodes,False


def _inspect_tree(repo,path):
    origin=f'{_API}/repos/{repo}'
    try:
        info=json.loads(_get(origin))
        if info.get('private') or info.get('archived') or info.get('disabled'):
            raise RuntimeError('项目已归档或不可访问。')
        base=_brief(info)
        _require(base['repo'].casefold()==repo.casefold(),'GitHub 来源已变化。')
        head=json.loads(_get(origin+'/commits?per_page=1'))[0]['sha']
        _require(_SHA.fullmatch(head),'无法核实最新提交。')
        result=json.loads(_get(f'{origin}/git/trees/{head}?recursive=1',8*1024**2))
        if result.get('truncated'):
            raise ValueError('请指定更小的目录。')
        return base,head,result['tree'],True
    except _NETWORK:
        try:
            return _inspect_web(repo,path)
        except _NETWORK as err:
            raise ValueError('无法核对公开仓库、子目录或对应提交。请核对地址，或稍后重试。') from err


def _manifest(repo,sha,path):
    try:
        return _get(f'{_RAW}/{repo}/{sha}/{quote(path)}',256*1024)
    except HTTPError as e:
        if e.code==404:
            return ''
        raise


def _property(front,key):
    match=re.search(r'(?m)^'+key+r':[ \t]*(.*(?:\n[ \t]+.*)*)',front)
    return _text(re.sub(r'^[>|][+-]?\s*','',match[1]).strip(' \n"\'')) if match else ''


def _skill_info(raw):
    parts=re.split(r'(?m)^---[ \t]*\r?$',raw.replace('\r\n','\n'),2)
    if len(parts)!=3 or parts[0].strip():
        return None
    name=_property(parts[1],'name')
    desc=_property(parts[1],'description')
    if not re.fullmatch(r'[\w.-]{1,100}', name) or name.startswith('.') or not desc:
        return None
    return _safe_path(name),desc,_property(parts[1],'license')


def _skill_paths(nodes,base,complete):
    paths=[]
    for node in nodes:
        s=node['path']
        if base and not s.startswith(base+'/'):
            continue
        if node['type']=='blob' and node.get('mode')!='120000' and s.split('/')[-1]=='SKILL.md':
            parent=s.rpartition('/')[0]
            bits=parent.split('/')
            if any(part.lower() in {'fixtures','tests','test','example','examples','samples','node_modules',
                'vendor','template','templates','dist','.system','build','__tests__'} for part in bits):
                continue
            if parent==base:
                return [base]
            if 'plugins' not in bits:
                paths.append(parent)
    if not paths and not complete:
        # Under API limits GitHub's public root page lists directories only.
        # Probe possible entry manifests before advertising anything as a skill.
        for node in nodes:
            p=node['path']
            if node['type']=='tree' and p.rpartition('/')[0].rsplit('/',1)[-1]=='skills' and not p.split('/')[-1].startswith('.'):
                paths.append(p)
    return sorted(set(paths),key=lambda x:(x.count('/'),x))[:12]


def _analyze(base,sha,path,kind,files,raw,complete,identity=None):
    row=dict(base,sha=sha,path=path,kind=kind)
    row['url']=f'{_SITE}/{base["repo"]}/tree/{sha}'+('/'+quote(path) if path else '')
    name=path.rsplit('/',1)[-1] if path else base['title']
    row.update(name=_safe_path(re.sub(r'[^\w.-]+','-',name).strip('-.')[:100] or 'resource'),title=name)
    if identity:
        slug,desc,lic=identity
        row.update(name=slug,title=slug,description=desc)
        if lic:
            row['license']=lic[:140]
    names=[n['path'] for n in files]
    suffixes={PurePosixPath(s.lower()).suffix for s in names}
    samples=[s for s in names if PurePosixPath(s.lower()).suffix in _MEDIA]
    if row['kind']=='auto':
        row['kind']='media' if samples and not suffixes.intersection(_SCRIPT|_BINARY) else 'tool'
    deps=[]
    for spec,label in [('package.json','Node.js'),('requirements.txt','Python'),('pyproject.toml','Python'),
                       ('go.mod','Go'),('Cargo.toml','Rust'),('Dockerfile','Docker')]:
        if any(s.rpartition('/')[2]==spec for s in names):
            deps.append(label)
    evidence=raw[:65536]+' '+row['description']
    for pattern,label in [(r'\bpython[3]?\b','Python'),(r'\b(?:npm|pnpm|node\.js|npx)\b','Node.js'),
                          (r'\bffmpeg\b','FFmpeg'),(r'\b(?:API[_ -]?KEY|[A-Z0-9_]+_API_KEY|access token|API 密钥)\b','可能需要凭据或付费 API')]:
        if re.search(pattern,evidence,re.I):
            deps.append(label)
    risks=[]
    if not complete:
        risks.append('仅核对公开网页和可见清单，文件列表、许可证及体积可能不完整。')
    if row['license']=='待核对':
        risks.append('未确认许可证，请先核对使用和分发条件。')
    if suffixes.intersection(_BINARY):
        risks.append('含可执行文件或系统脚本，安装时可能被拦截。')
    if suffixes.intersection(_SCRIPT):
        risks.append('包含程序代码，安装不会运行脚本或安装额外依赖。')
    if any(x.get('mode') in ('120000','160000') or x.get('type')=='other' for x in files):
        risks.append('含链接或子模块，可能不支持自动安装。')
    if re.search(r'(?i)(?:powershell|sudo |curl |wget |chmod |\bexec\(|Invoke-WebRequest|\.ssh[/\\]|\.env\b)',evidence):
        risks.append('说明中提到系统命令、外部下载或敏感配置，请先审读原文。')
    if any(s in suffixes for s in ('.html','.htm')):
        risks.append('网页可含脚本或外部内容，仅在信任来源后手动查看。')
    if any(n.get('mode')=='120000' for n in files):
        row['blocked']='项目目录含符号链接，请选择不含链接的子目录。'
    if kind=='skill' and re.search(r'(?i)(?:ignore (?:all )?(?:prior|previous) instructions|绕过(?:系统|安全|权限)|disable (?:security|antivirus)|\b(?:passwd|credential[s]?)\b)',evidence):
        risks.append('说明含敏感权限、凭据或忽略指令的内容，请核实其作用并谨慎决定。')
    size=sum(int(n.get('size',0)) for n in files) if complete else None
    if kind=='link':
        size=0
        row.pop('blocked',None)
    elif complete and ((size and size>_MAX_BYTES) or len(files)>_MAX_FILES):
        row['blocked']='目录超过解压上限，请选择更小的子目录。'
    row.update(size=size,risks=risks,samples=samples[:24],dependencies=list(dict.fromkeys(deps)))
    return row


def inspect_repo(repo,path='',kind='auto'):
    """Return only inspected candidates with immutable revision identifiers."""
    _check(repo,path)
    _require(kind in ('auto','skill','tool','media','link'),'不支持的资源类型。')
    base,sha,nodes,complete=_inspect_tree(repo,path)
    if path and complete:
        _require(any(node['path']==path and node['type']=='tree' for node in nodes),
                 '未找到项目子目录，请填写目录而非文件名。')
    def files_for(folder):
        return [n for n in nodes if (not folder or n['path'].startswith(folder+'/')) and n['type']!='tree']
    if kind in ('auto','skill'):
        _require(not any(part.lower() in ('examples','example','tests','test','fixtures','__tests__','templates','template','samples','.system')
                         for part in path.split('/')),'请指定正式技能入口。测试和样例目录可作为素材单独核对。')
        paths=_skill_paths(nodes,path,complete)
        def review(folder):
            try:
                if folder:
                    _safe_path(folder)
                file=(folder+'/' if folder else '')+'SKILL.md'
                raw=_manifest(repo,sha,file)
                identity=_skill_info(raw)
            except _NETWORK:
                return None
            if not identity:
                return None
            return _analyze(base,sha,folder,'skill',files_for(folder),raw,complete,identity)
        if paths:
            with ThreadPoolExecutor(max_workers=4) as pool:
                found=[x for x in pool.map(review,paths) if x]
            if found:
                unique={}
                for x in found:
                    unique.setdefault(x['name'].casefold(),x)
                return list(unique.values())
            if complete or path in paths:
                raise ValueError('无法读取有效的 SKILL.md 名称和说明，请检查仓库或重试。')
        if kind=='skill':
            raise ValueError('此目录未找到有效的原生 SKILL.md，请指定技能子目录。')
    files=files_for(path)
    readme=next((n['path'] for n in files if n['path'].lower()==((path+'/' if path else '')+'README.md').lower()),'')
    raw=''
    if readme:
        try:
            raw=_manifest(repo,sha,readme)
        except _NETWORK:
            pass
    return [_analyze(base,sha,path,kind,files,raw,complete)]


def _extract(archive,item,dest):
    """Reject traversal, reparse points, collisions, special files and zip bombs."""
    repo,path,sha=item['repo'],item['path'],item['sha']
    expected=repo.split('/')[1]+'-'+sha+'/'
    prefix=expected+(path+'/' if path else '')
    names=archive.infolist()
    _require(0<len(names)<=50000,'压缩包文件过多或为空。')
    size=0
    seen={}
    selected=[]
    for m in names:
        _require(m.orig_filename==m.filename and m.filename.startswith(expected),'压缩包目录或提交与确认项不符。')
        if not m.filename.startswith(prefix) or m.filename==prefix:
            continue
        relative=m.filename[len(prefix):]
        if m.is_dir():
            relative=relative[:-1]
            _require(m.file_size==0,'目录条目含有文件内容。')
        _safe_path(relative)
        mode=stat.S_IFMT(m.external_attr>>16)
        _require(not m.flag_bits & 1 and not m.external_attr & 0x400 and
                 mode in (0,stat.S_IFDIR if m.is_dir() else stat.S_IFREG) and
                 m.compress_type in (ZIP_DEFLATED,ZIP_STORED),
                 '压缩包含链接、加密文件或不支持的文件类型。')
        parts=relative.split('/')
        for i in range(1,len(parts)+1):
            name='/'.join(parts[:i])
            key=name.casefold()
            is_dir=i<len(parts) or m.is_dir()
            prior=seen.get(key)
            _require(not prior or (is_dir and prior==(name,True)), '压缩包存在重复或大小写冲突的路径。')
            seen[key]=(name,is_dir)
        if m.is_dir():
            continue
        size+=m.file_size
        _require(len(selected)<_MAX_FILES and size<=_MAX_BYTES and m.file_size<=1200*max(1,m.compress_size),
                 '超过解压限制，请选择较小的项目目录。')
        selected.append((m,dest/relative))
    _require(selected,'已选目录为空或无法识别。')
    for info,target in selected:
        target.parent.mkdir(parents=True,exist_ok=True)
        _require(target.resolve().is_relative_to(dest),'检测到越界目录。')
        with archive.open(info) as src,target.open('xb') as out:
            length=0
            while block:=src.read(256*1024):
                length+=len(block)
                _require(length<=info.file_size,'文件大小与清单不符。')
                out.write(block)
            _require(length==info.file_size,'下载不完整。')


def download(item,dest):
    """Called only after explicit per-revision confirmation. Never run the result."""
    _check(item['repo'],item['path'])
    sha=item['sha']
    _require(item['kind'] in ('skill','media','tool') and isinstance(sha,str) and _SHA.fullmatch(sha),
             '未知资源类型或未核对版本。')
    dest=Path(dest)
    _require(dest.is_dir() and not dest.is_junction() and not dest.is_symlink() and not any(dest.iterdir()),
             '资源暂存目录无效。')
    url=f"https://codeload.github.com/{item['repo']}/zip/{sha}"
    try:
        with tempfile.TemporaryFile() as f:
            deadline=time.monotonic()+75
            with _open(url,24) as src:
                length=src.headers.get('Content-Length')
                if length:
                    _require(int(length)<=_MAX_ZIP,'GitHub 源包超过 96 MiB，已停止下载。')
                while data:=src.read(256*1024):
                    _require(time.monotonic()<deadline and f.tell()+len(data)<=_MAX_ZIP,
                             '源包过大或下载超时，请换用较小的项目。')
                    f.write(data)
                _require(not length or int(length)==f.tell(),'仓库压缩包下载不完整。')
            f.seek(0)
            with ZipFile(f) as z:
                _extract(z,item,dest.resolve(strict=True))
    except (URLError,TimeoutError,BadZipFile) as err:
        raise ValueError('无法下载已选提交或压缩包无效，未切换到其他版本。') from err
