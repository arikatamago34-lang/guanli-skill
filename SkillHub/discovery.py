"""Skill Hub 4.0. Only public terms leave the machine. Every install is pinned to a review."""
from __future__ import annotations
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urlsplit
import hashlib
import json
import re
import time
import uuid

import github_public as github
import resource_store as resources
from recommend import _intent

# These are public search hints, never installation authority. Check each against live GitHub.
CATEGORIES = {
    '视频动效':('remotion skills','视频画面编排、字幕与动效',['remotion-dev/skills:skills/remotion-create','anthropics/skills:skills/slack-gif-creator']),
    '界面设计':('frontend design skill','网页排版、交互层次与适配',['anthropics/skills:skills/frontend-design']),
    '影像设计':('canvas design skill','视觉构图、插画与平面输出',['anthropics/skills:skills/canvas-design','anthropics/skills:skills/algorithmic-art']),
    '文档办公':('pptx skills','文档结构、版式与可编辑交付',['anthropics/skills:skills/pptx']),
    '科研答辩':('presentation skills','答辩主线、图表与演示文稿',['anthropics/skills:skills/pptx']),
    '学术科研':('scientific skills','文献整理、资料核查与研究表达',[]),
    '写作表达':('writing skills','文章结构和协作修订',['anthropics/skills:skills/doc-coauthoring']),
    '软件插件':('developer skills','软件开发、插件与运行测试',['openai/skills:skills/.curated/playwright']),
    '游戏互动':('game development skill','互动原型、游戏机制与测试',[]),
    '学习提升':('learning skills','知识梳理与练习反馈',[]),
    '开发动效':('web animation skills','网页滚动与交互动效',['tobiasahlin/SpinKit:']),
    '开发工具':('coding agent skills','开发流程与质量检查',['openai/skills:skills/.curated/playwright']),
    '效率工具':('productivity skills','整理资料与重复任务',[]),
    '其他':('agent skills','创作工具与工作流',[]),
}
TYPES={'skill':'原生技能','tool':'工具源码','media':'素材库','link':'在线收藏'}
REPO=re.compile(r'[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}')
CATALOG='discovery.json'
def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')

def clean(value,n=200):
    return ' '.join(str(value or '').split())[:n]

def destination(value):
    value=value.strip()
    if not value: return ''
    p=Path(value)
    if not re.fullmatch(r'[A-Za-z]:[\\/].+',value) or not p.is_absolute() or '..' in p.parts or ':' in value[2:]:
        raise ValueError('请选择本机磁盘上的独立资源文件夹。')
    for part in (p,*p.parents):
        if part.is_symlink() or part.is_junction() or (part.exists() and not part.is_dir()):
            raise ValueError('资源路径中存在文件或联接，请选用实际文件夹。')
    return str(p)

def parse_repo(text,path=''):
    value=text.strip().strip('/').removesuffix('.git')
    if value.startswith('https://github.com/'):
        value=value[len('https://github.com/'):]
        parts=value.split('/')
        if len(parts)>2:
            if len(parts)<4 or parts[2]!='tree' or parts[3] not in ('main','master') or path:
                raise ValueError('请输入仓库首页，子目录另填。只检查默认分支的当前提交。')
            value='/'.join(parts[:2])
            path='/'.join(parts[4:])
    if not REPO.fullmatch(value) or value.split('/')[1] in ('.','..'):
        raise ValueError('请填写公开 GitHub 仓库 owner/name 或仓库首页地址。')
    if path and (len(path)>500 or any(x in ('','.','..') for x in path.split('/')) or re.search(r'[\\:?#%\x00-\x1f]',path)):
        raise ValueError('请检查仓库内的相对目录。')
    return value,path

def purpose(query,category=''):
    category=category if category in CATEGORIES else query if query in CATEGORIES else _intent(query.casefold())
    if category not in CATEGORIES: category='其他'
    terms,focus,examples=CATEGORIES[category]
    if category=='文档办公':
        if re.search('表格|excel|xlsx|数据看板',query,re.I):
            terms,examples='xlsx skills',['anthropics/skills:skills/xlsx']
        elif re.search('word|docx|文档',query,re.I) and not re.search('ppt|幻灯',query,re.I):
            terms,examples='docx skills',['anthropics/skills:skills/docx']
    if re.search('动效库|素材库|动画库|样片库|动效素材|css animation',query,re.I):
        terms,examples='css animation examples',['tobiasahlin/SpinKit:']
    elif re.search('三维|three[. ]?js|3d',query,re.I):
        terms='threejs skills'
    elif re.search('字幕|caption',query,re.I) and category=='视频动效':
        terms,examples='remotion captions',['remotion-dev/skills:skills/remotion-captions']
    return category,terms,focus,examples

def categorize(item):
    text=item['name']+' '+item['repo']+' '+item['description'][:180]
    for pattern,c in [('remotion|video|animat|motion|caption|gif|spinkit','视频动效'),
                      ('frontend|web-design|webapp|ui-design|webpage|css','界面设计'),
                      ('pptx|docx|xlsx|slides|presentation|spreadsheet|office|pdf','文档办公'),
                      ('design|image|artwork|illustrat|poster|canvas|photo','影像设计'),
                      ('research|citation|academic|scientific|scholar','学术科研'),
                      ('writing|editorial|coauthor|article','写作表达'),
                      ('game|godot|unity','游戏互动'),('learn|tutor','学习提升')]:
        if re.search(pattern,text,re.I): return c
    return '开发工具' if item['kind']=='tool' else '其他'

def public_search(req,interests,installed):
    query=req.get('query','').strip()
    if not query and req.get('mode','topic')=='topic' and interests:query=interests[0]
    if not query or len(query)>3000: raise ValueError('请填写想法或检索词。')
    public=req.get('mode')=='public'
    category,terms,focus,examples=purpose(query,req.get('scene',''))
    if public:
        if len(query)>72 or re.search(r'[/\\:@#?=&%]|gh[pousr]_|github_pat_|sk-|[a-z0-9]{32,}',query,re.I):
            raise ValueError('仅填写可公开的简短关键词，不要输入网址、凭据或个人资料。')
        terms=query
        examples=[]
    elif (category=='视频动效' or _intent(query.casefold())=='视频动效') and req.get('afterArticle') is not True:
        return dict(articleRequired=True,items=[],terms='',warning='',message='先在当前对话中与 GPT 讨论并确认完整文章，之后再查找视频创作资源。')
    try:
        data=github.search(terms,limit=6)
    except (OSError,ValueError,RuntimeError,TimeoutError) as ex:
        data=dict(items=[],warning='在线搜索暂不可用，已列出可单独核实的项目线索。'+clean(ex))
    items=[]
    known={r['repo'].lower() for r in installed if r['active']}
    for example in examples:
        repo,path=example.split(':')
        items.append(dict(repo=repo,path=path,title=path.split('/')[-1] or repo,stars=None,license='',updated='',
                          url='https://github.com/'+repo,description='内置检索线索，查看详情时在线核对路径与版本。',
                          reason='适合核对'+focus+'。',hint=True,kind='media' if repo=='tobiasahlin/SpinKit' else 'auto'))
    for row in data['items']:
        repo=row['repo']
        if not REPO.fullmatch(repo) or any(x['repo'].lower()==repo.lower() and not x['path'] for x in items):continue
        row=dict(row,path=row.get('path') or '',reason='GitHub 关键词匹配。'+('' if public else '建议核对'+focus+'。'))
        items.append(row)
    names={x.casefold() for x in interests}
    for item in items:
        item['installed']=any(r['active'] and item['repo'].lower()==r['repo'].lower() and item['path']==r['path'] for r in installed)
        if item['repo'].lower() in known and not item['installed']:item['reason']+=' 本地已有同仓库其他资源。'
        if category.casefold() in names and not public:item['reason']+=' 符合本机创作偏好。'
    items.sort(key=lambda r:r['installed'])
    return dict(items=items,warning=data.get('warning',''),terms=terms,scene=category,liveCount=len(data['items']))

def prepare(item,root,local,records,update=None):
    item=dict(item)
    kind=item['kind']
    if kind not in TYPES or not re.fullmatch('[0-9a-f]{40}',item['sha']):raise ValueError('未核实公开版本，拒绝加入清单。')
    parse_repo(item['repo'],item['path'])
    category=update['category'] if update else categorize(item)
    item.update(id=uuid.uuid4().hex[:18],reviewed=now(),category=category,root=update['root'] if update else root)
    if update:item['updateId']=update['id']
    for key in ('risks','dependencies','samples'):
        item[key]=[clean(x,300) for x in (item.get(key) or [])[:24]]
    item.setdefault('homepage','')
    item['description']=clean(item.get('description'),800)
    item['title']=clean(item.get('title') or item['name'])
    if not update:
        dup=next((r for r in records if r['repo'].casefold()==item['repo'].casefold() and
                  r['path'].casefold()==item['path'].casefold() and (r['kind']=='link')==(kind=='link')
                  and bool(r.get('adapter'))==bool(item.get('adapter'))),None)
        if dup:item['duplicate']='本机已管理此项，请到可用更新中检查。' if dup['active'] else '此前已移除，可在安装记录中恢复。'
        elif kind=='skill' and item['name'].lower() in local:item['duplicate']='本机已存在同名技能，保留现有入口。'
    if kind=='skill' and item['name'].casefold() in ('guanli-skill','.system'):
        item['blocked']='管理器和系统技能请使用专用更新入口。'
    label='本地适配' if item.get('adapter') else TYPES[kind]
    benefit={'skill':'安装后会登记技能入口，供 Codex 在相应任务中选用。使用前先核对技能要求的输入和最终输出。',
             'media':'作为素材保存。兼容的本地图片、视频和示例网页会加入风格库，方便选型。不会创建技能入口。',
             'tool':'仅保存项目源码，不执行安装命令。可另行申请创建本地适配说明，使用前仍需核对项目文档和运行环境。',
             'link':'仅收藏公开地址，不下载仓库或添加技能。访问外部演示时，外部网站会收到浏览器请求。'}[kind]
    focus=CATEGORIES.get(category,CATEGORIES['其他'])[1]
    status='入口已核对' if kind=='skill' else '目录已核对'
    if item['risks']:status='需要复核'
    license=clean(item.get('license'),72) or '未标明'
    deps='、'.join(item['dependencies'][:3]) or '尚未确认'
    sample=f"发现 {len(item['samples'])} 条样例线索" if item['samples'] else "未发现可直接预览的样例"
    excerpt='项目自述「'+clean(item['description'],100)+'」。' if item['description'] else ''
    item.update(score=status,summary=f"来自 {item['repo']} 的{label}。{excerpt}可重点核对{focus}是否符合本次目标。{benefit}"
                f"{sample}。依赖提示为{deps}。许可信息为 {license}，请以文件所在目录的原始条款为准。"
                "检查基于公开文件和元数据，尚未运行项目。请在安装前对照来源、提交版本和风险提示判断是否采用。")
    return item


def add_args(subs):
    command=subs.add_parser('discover',help='搜索、检查、管理公开资源。检索不安装。')
    ops=command.add_subparsers(dest='action',required=True)
    ops.add_parser('state')
    search=ops.add_parser('search')
    search.add_argument('query')
    search.add_argument('--public',dest='mode',action='store_const',const='public',default='topic',help='将明确的公开关键词原样发送到 GitHub')
    search.add_argument('--after-article',dest='afterArticle',action='store_true')
    search.add_argument('--scene',default='')
    review=ops.add_parser('inspect')
    review.add_argument('repo')
    review.add_argument('--path',default='')
    review.add_argument('--kind',choices=['auto',*TYPES],default='auto')
    for name in ('enqueue','dequeue','apply'):
        op=ops.add_parser(name)
        op.add_argument('ids',nargs='+')
        if name=='apply':op.add_argument('--approve',action='store_true',help='只限用户已明确批准的本次清单')
        if name=='enqueue':op.add_argument('--category',choices=sorted(CATEGORIES))
    for name in ('remove','rollback','adapt'):
        op=ops.add_parser(name)
        op.add_argument('id')
        if name!='adapt':op.add_argument('--approve',action='store_true')
    ops.add_parser('updates')
    pref=ops.add_parser('settings')
    pref.add_argument('--root')
    for name in ['profile','weekly']:pref.add_argument('--'+name,action=__import__('argparse').BooleanOptionalAction,default=None)

def _profile(bridge):
    d=bridge.state()
    scenes=Counter(r['scene'] for group in ('history','preferences','recipes') for r in d[group]
                   if r.get('scene') in CATEGORIES)
    return [k for k,v in scenes.most_common(6)]

def _state(bridge):
    data=bridge.read(bridge.STORE/CATALOG,dict(version=1,pool=[],queue=[],updates=[],lastCheck='',profile=False,weekly=False,customRoot='',cursor=0))
    if data.get('version')!=1:raise ValueError('发现记录版本不兼容，请保留原文件并更新管家。')
    return data

def _save(bridge,d):
    bridge.atomic_save(bridge.STORE/CATALOG,d)

def _report(bridge,**more):
    data=_state(bridge)
    records=resources.records(bridge.STORE)
    last=data['lastCheck']
    enabled=bool(data['weekly'])
    due=enabled and (not last or time.time()-datetime.fromisoformat(last).timestamp()>=7*86400)
    return dict(queue=data['queue'],records=records,updates=data['updates'],root=data['customRoot'] or resources.get_root(bridge.STORE),
                customRoot=data['customRoot'],profile=data['profile'],weekly=enabled,lastCheck=last,due=due,
                nextUpdate=bool(data['cursor']),interests=_profile(bridge) if data['profile'] else [],**more)

def _choose(data,ids):
    rows={x['id']:x for x in data}
    if not ids or any(i not in rows for i in ids):raise ValueError('指定项目不存在或已变更，请刷新后重新核对。')
    return [rows[i] for i in ids]

def _active_names(bridge):
    return {r['name'].lower() for r in bridge.library(styles=False)['items'] if r['valid'] and r['source']!='archive'}

def _stamp(item):
    content=json.dumps({k:v for k,v in item.items() if k!='reviewStamp'},sort_keys=True,separators=(',',':'))
    return hashlib.sha256(content.encode()).hexdigest()

def _accept(item):
    if item.get('blocked') or item.get('duplicate'):raise ValueError(item.get('blocked') or item.get('duplicate'))
    if time.time()-datetime.fromisoformat(item['reviewed']).timestamp()>7*86400:
        raise ValueError('检查结果已超过七天，请重新核对。')

def _visit(row,key):
    if key not in ('url','homepage','sample'):raise ValueError('链接类型无效。')
    address=row.get(key) or ''
    if key=='sample':
        if not row.get('samples') or row.get('adapter'):raise ValueError('未找到示例。')
        name=row['samples'][0]
        if row.get('location') and row['path']:name=row['path']+'/'+name
        repo,name=parse_repo(row['repo'],name)
        if not re.fullmatch('[a-f0-9]{40}',row['sha']):raise ValueError('示例版本无效。')
        address=f"https://github.com/{repo}/blob/{row['sha']}/{quote(name)}"

    parsed=urlsplit(address)
    if (parsed.scheme!='https' or not parsed.hostname or not re.fullmatch(r'[a-zA-Z0-9.-]+',parsed.hostname)
            or not re.search(r'\.[a-zA-Z]{2,}$',parsed.hostname) or parsed.hostname.endswith(('.local','.localhost'))
            or parsed.username or parsed.password or parsed.port not in (None,443) or re.search(r'[\s\\"<>]',address)):
        raise ValueError('此链接未通过检查，请手动核对来源。')
    if key=='url' and parsed.hostname!='github.com':raise ValueError('请选择 GitHub 项目页。')
    return {'url':address}

def _update_list(bridge,report):
    active=[r for r in report['records'] if r['active'] and not r.get('adapter') and r['kind']!='link']
    cursor=_state(bridge)['cursor']
    if cursor>=len(active):cursor=0
    fresh=[]
    errors=[]
    checked=set()
    names=_active_names(bridge)
    start=time.monotonic()
    for r in active[cursor:cursor+8]:
        if time.monotonic()-start>140:break
        try:
            listing=github.inspect_repo(r['repo'],r['path'],r['kind'])
            item=next((x for x in listing if x['path']==r['path'] and x['name']==r['name'] and x['kind']==r['kind']),None)
            if item is None:raise ValueError('原入口已变化')
            if item['sha']!=r['sha']:
                fresh.append(prepare(item,r['root'],names,report['records'],r))
            checked.add(r['id'])
        except Exception as e:errors.append(r['name']+' '+clean(e,120))
    cursor+=len(checked)+len(errors)
    active_ids={r['id'] for r in active}
    with bridge.locked():
        data=_state(bridge)
        data['updates']=fresh+[x for x in data['updates'] if x['updateId'] in active_ids-checked]
        data.update(lastCheck=now(),cursor=cursor if cursor<len(active) else 0)
        _save(bridge,data)
    return _report(bridge,message=f'已核对 {len(checked)} 项。仓库出现新提交时需重新确认，未自动安装。',warning='；'.join(errors))

def dispatch(req,bridge):
    action=req['action']
    store=bridge.STORE
    state=_report(bridge)
    if action=='state':return state
    if action=='search':return public_search(req,state['interests'],state['records'])
    if action=='visit':
        data=_state(bridge)
        return _visit(_choose(data['pool']+state['queue']+state['updates']+state['records'],[req.get('id')])[0],req.get('field','url'))
    if action=='updates':return _update_list(bridge,state)
    if action in ('inspect','adapt'):
        if action=='inspect':
            repo,path=parse_repo(bridge.field(req,'repo',800,True),bridge.field(req,'path',500))
            items=github.inspect_repo(repo,path,req.get('kind') or 'auto')
        else:
            source=_choose(state['records'],[req.get('id')])[0]
            if not source['active'] or source['kind']!='tool':raise ValueError('只可适配在用的源码工具。')
            name='local-'+re.sub('[^a-z0-9-]+','-',source['name'].lower()).strip('-')[:38]+'-'+source['id'][:6]
            items=[dict(repo=source['repo'],path=source['path'],sha=source['sha'],name=name,title='本地适配 · '+source['title'],
                        description='为已归档工具建立本地使用说明。工具本身没有原生技能入口。',kind='skill',url=source['url'],
                        homepage='',size=None,adapter=True,toolId=source['id'],risks=['只创建文本指引，使用源码前还需核对文档、依赖和权限。'],
                        samples=[],license=source['license'],dependencies=source['dependencies'])]
        names=_active_names(bridge)
        reviewed=[prepare(x,state['root'],names,state['records']) for x in items]
        with bridge.locked():
            data=_state(bridge)
            data['pool']=(reviewed+data['pool'])[:80]
            _save(bridge,data)
        return dict(items=reviewed,warning='',root=state['root'])
    if action in ('settings','enqueue','dequeue'):
        with bridge.locked():
            data=_state(bridge)
            if action=='settings':
                for key in ('weekly','profile'):
                    if req.get(key) is not None:
                        if type(req[key])!=bool:raise ValueError('请明确开启或关闭。')
                        data[key]=req[key]
                if req.get('root') is not None:
                    root=destination(bridge.field(req,'root',320))
                    if root!=data['customRoot']:
                        if data['queue']:raise ValueError('请先处理或移出待安装清单，再切换目录。')
                        data.update(customRoot=root,pool=[])
            else:
                ids=bridge.ids(req,'ids')
                if action=='enqueue':
                    pending=_choose(data['pool']+data['updates'],ids)
                    for x in pending:
                        _accept(x)
                        if req.get('category') and not x.get('updateId'):
                            if req['category'] not in CATEGORIES:raise ValueError('请指定有效分类。')
                            if x.get('queuedCategory',req['category'])!=req['category']:
                                raise ValueError('更改分类前请重新检查项目，以免沿用旧确认。')
                            x['category']=req['category']
                        x['queuedCategory']=x['category']
                    def key(x):return (x['repo'].lower(),x['path'],x['kind'],bool(x.get('adapter')))
                    queue={key(x):x for x in data['queue']}
                    for x in pending:
                        queue[key(x)]=dict(x,reviewStamp=_stamp(x))
                    if len(queue)>60:raise ValueError('请先处理已有条目，清单最多 60 项。')
                    data['queue']=list(queue.values())
                else:data['queue']=[x for x in data['queue'] if x['id'] not in ids]
            _save(bridge,data)
        return _report(bridge,message={'settings':'发现偏好已保存在本机。','enqueue':'已加入待安装清单，尚未安装。','dequeue':'已从清单移除。'}[action])
    if action not in ('apply','remove','rollback'):raise ValueError('未知操作。')
    if req.get('approve') is not True:raise ValueError('请先查看来源、版本、依赖和风险，取得用户对本次具体操作的明确同意。')
    if action!='apply':
        record=_choose(state['records'],[req.get('id')])[0]
        fn=resources.remove if action=='remove' else resources.rollback
        fn(store,record['id'])
        with bridge.locked():
            data=_state(bridge)
            for k in ('updates','queue'):data[k]=[x for x in data[k] if x.get('updateId')!=record['id']]
            _save(bridge,data)
        return _report(bridge,message='已按要求移除，保留本地文件。' if action=='remove' else '已恢复资源。')
    ids=bridge.ids(req,'ids')
    if not 1<=len(ids)<=6:raise ValueError('每次请选择 1 至 6 项。')
    results=[]
    started=time.monotonic()
    # Resolve IDs exclusively from the reviewed queue. Never accept a URL or payload supplied by an apply request.
    for item in _choose(state['queue'],ids):
        key=item['id']
        try:
            if time.monotonic()-started>145:raise ValueError('本批处理时间较长，请重新确认余下条目。')
            _accept(item)
            current=_choose(_state(bridge)['queue'],[key])[0]
            if item!=current or item.get('reviewStamp')!=_stamp(item):raise ValueError('清单已变化，请重新核对。')
            if item['kind']=='skill' and not item.get('updateId') and item['name'].lower() in _active_names(bridge):
                raise ValueError('已有同名技能，保留原入口。')
            result=resources.install(store,item,root=item['root'],category=item['category'])
            with bridge.locked():
                data=_state(bridge)
                for k in ('queue','pool','updates'):data[k]=[r for r in data[k] if r['id']!=key]
                _save(bridge,data)
            results.append(dict(id=key,ok=True,recordId=result['id'],message=item['title']+' · '+('已注册本地适配' if item.get('adapter') else
                            {'skill':'已验证技能入口，尚未执行','media':'素材已归档','link':'已保存链接','tool':'源码已归档，未执行'}[item['kind']])))
        except Exception as e:results.append(dict(id=key,ok=False,message=clean(e,500)))
    n=sum(x['ok'] for x in results)
    return _report(bridge,results=results,message=f'完成 {n} / {len(results)} 项。已登记的资源将在技能库刷新。',warning='请核对未完成的项目。' if n<len(results) else '')


def gaps(result,query):
    candidates=[x for x in result['candidates'] if not x['id'].startswith(('plugin/','archive/'))]
    missing=[]
    if not candidates or not result['plans']:missing.append('本机缺少可组合的技能')
    if result.get('visual') and not result.get('styles') and not result.get('pages'):missing.append('缺少匹配的本机样例')
    return missing

def suggest(result,query,after,bridge):
    """Local-first proactive lookup. No request text, tags or article sent to GitHub."""
    category=result['scene']
    req=dict(query=query,scene=category,afterArticle=after)
    report=_report(bridge)
    data=public_search(req,report['interests'],report['records'])
    if data.get('articleRequired'):return data
    if '缺少匹配的本机样例' in result['gaps'] and category in ('视频动效','界面设计') and not any(r['repo']=='tobiasahlin/SpinKit' for r in data['items']):
        data['items'].append(dict(repo='tobiasahlin/SpinKit',path='',kind='media',title='SpinKit',hint=True,
                                  description='CSS 加载动画示例。适合网页或运动节奏参考，需要单独核对。',
                                  url='https://github.com/tobiasahlin/SpinKit'))
    data['reviewed']=[]
    errors=[]
    # Check a specific entry, a sample source when needed and a distinct live hit.
    choices=[x for x in data['items'] if not x.get('installed')]
    def priority(x):
        text=(x['repo']+' '+(x.get('description') or '')).casefold()
        return (bool(re.search('skill|example|animation|demo',text)),bool(x.get('updated')),
                x.get('license') not in ('待核对','',None),min(100,x.get('stars') or 0))
    live=sorted((x for x in choices if not x.get('hint')),key=priority,reverse=True)
    hints=[x for x in choices if x.get('hint')]
    refs=[x for x in hints if x.get('kind')=='media']
    order=hints[:1]+refs[:1]+live+hints[1:]
    seen=set()
    for row in order:
        if len(seen)>=3:break
        key=(row['repo'],row.get('path',''))
        if key[0].lower() in seen:continue
        seen.add(key[0].lower())
        try:
            reviewed=dispatch(dict(action='inspect',repo=key[0],path=key[1],kind=row.get('kind') or 'auto'),bridge)['items']
            reviewed.sort(key=lambda x:(bool(x.get('blocked') or x.get('duplicate')),x['category']!=category,x['kind']!='skill',len(x['risks'])))
            data['reviewed'].extend(reviewed[:2])
        except Exception as e:errors.append(row['repo']+' '+clean(e,140))
    data['warning']='；'.join(filter(None,[data.get('warning'),*errors]))
    return data

def enrich(rows,records):
    byname={x['name'].casefold():x for x in records if x['active'] and x['kind']=='skill'}
    for row in rows:
        record=byname.get(row['name'].casefold())
        if not record or row['source']!='personal' or not row['valid']:continue
        if Path(record['location'])!=Path(row['target']).parent:continue
        row['resourceId']=record['id']
        if row.get('card'):continue
        label='本地适配' if record.get('adapter') else '已登记'
        category=record['category']
        row['card']=[row['name'],category,clean(row['desc'],100),clean(row['desc'],500)+'\n'+label+' · '+record['repo']+' @ '+record['sha'][:10],
                     '请先核对用途、依赖与输入要求。',category+' '+record['repo']+' '+row['name']]

def media(styles,records):
    from styles import _path,_item,PICTURES,MOVIES,PAGES
    used={s[k] for s in styles for k in ('entry','image','video') if s.get(k)}
    for r in records:
        if not r['active'] or r['kind'] not in ('skill','media') or not r['location']:continue
        folder=Path(r['location'])
        if not folder.is_absolute() or folder.drive.startswith('\\') or any(p.is_symlink() or p.is_junction() for p in (folder,*folder.parents)):continue
        for name in r.get('samples',[])[:60]:
            path=_path(folder,name,PICTURES|MOVIES|PAGES)
            if not path or path in used:continue
            if re.search('(?:^|/)(?:logo|icon|favicon|sprite)[._-]',name,re.I):continue
            used.add(path)
            ext=Path(name).suffix.lower()
            key='entry' if ext in PAGES else 'image' if ext in PICTURES else 'video'
            ident='GH-'+hashlib.blake2s((r['id']+'/'+name).encode(),digest_size=7).hexdigest()
            title=r['title']+' · '+Path(name).stem
            styles.append(_item(ident,title,r['description'],[r['category'],r['repo']],r['name'],
                                series='GitHub 素材',**{key:path}))
