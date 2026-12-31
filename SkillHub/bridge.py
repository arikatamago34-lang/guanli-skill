"""Shared, file-based interface to Skill Hub. All reads and queries work with the app closed."""
import argparse
import copy
import json
import os
import re
import subprocess
import sys
import time
import uuid
import tempfile
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from collections import Counter

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE))
from scan import scan
from styles import build_styles, rank_styles
from recommend import recommend, suite_id, _intent
import director
import discovery

STORE = BASE/'data'/'guanli'
GROUPS = ('recipes', 'preferences', 'history')
EMPTY = dict(version=1, revision=0, selection=[], selectedAt='', recipes=[], preferences=[], history=[])
def read(file, default):
    try:
        return json.loads(file.read_text(encoding='utf-8-sig'))
    except FileNotFoundError:
        return copy.deepcopy(default)

def state():
    data=read(STORE/'studio.json', EMPTY)
    if data.get('version') != 1 or not all(isinstance(data.get(k),list) for k in (*GROUPS,'selection')):
        raise ValueError('创作库格式不正确，保留原文件，请从备份恢复。')
    return data

def atomic_save(path, data):
    with tempfile.NamedTemporaryFile(mode='w', dir=path.parent, encoding='utf-8', delete=False) as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.flush()
        os.fsync(f.fileno())
    try:
        for i in range(10):
            try:
                os.replace(f.name,path)
                return
            except PermissionError:
                if i==9: raise
                time.sleep(.05)
    finally:
        Path(f.name).unlink(missing_ok=True)

@contextmanager
def locked():
    import msvcrt
    STORE.mkdir(parents=True,exist_ok=True)
    with (STORE/'studio.lock').open('a+b') as f:
        msvcrt.locking(f.fileno(),msvcrt.LK_LOCK,1)
        try: yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)

def field(obj,key,maxlen=3000,required=False):
    value=obj.get(key,'')
    if not isinstance(value,str) or len(value)>maxlen or (required and not value.strip()):
        raise ValueError('请检查 '+key+' 的内容和长度')
    return value.strip()

def ids(obj,k):
    seq=obj.get(k,[])
    if not isinstance(seq,list) or len(seq)>1500 or not all(isinstance(s,str) and s and len(s)<=1200 for s in seq):
        raise ValueError('无效清单 '+k)
    return list(dict.fromkeys(seq))

def modify(req):
    op=req['op']
    with locked():
        s=state()
        if req.get('revision',s['revision'])!=s['revision']:
            raise ValueError('另一端刚更新了创作库，请刷新后再保存')
        stamp=datetime.now().astimezone().isoformat(timespec='seconds')
        if op=='select':
            selection=ids(req,'styles')
            if req.get('append'): selection=list(dict.fromkeys(s['selection']+selection))
            s.update(selection=selection,selectedAt=stamp)
        elif op in ('save','delete'):
            kind=req['kind']
            if kind not in GROUPS: raise ValueError('未知记录类型')
            previous=field(req,'id',64)
            entries=s[kind]
            old=next((x for x in entries if x['id']==previous),None)
            if previous and not old: raise ValueError('记录不存在，已保留现有数据')
            if op=='delete':
                if not old: raise ValueError('需要指定删除记录的编号')
                entries.remove(old)
            else:
                row=dict(id=previous or uuid.uuid4().hex[:12],updated=stamp,scene=field(req,'scene',60) or '通用')
                if kind=='preferences':
                    row.update(likes=field(req,'likes'),avoid=field(req,'avoid'))
                    if not row['likes'] and not row['avoid']: raise ValueError('请填写喜欢或避免的风格')
                    if any(x['scene']==row['scene'] and x is not old for x in entries): raise ValueError('已有同场景偏好，请编辑原记录')
                else:
                    row.update(skills=ids(req,'skills'),styles=ids(req,'styles'))
                    if kind=='recipes':
                        row.update(name=field(req,'name',120,True),steps=field(req,'steps',8000),notes=field(req,'notes',4000))
                        if not (row['skills'] or row['styles'] or row['steps']): raise ValueError('请先选技能、风格或填写步骤')
                        if any(x['name']==row['name'] and x is not old for x in entries): raise ValueError('方案已存在，请编辑原方案或更名')
                    else:
                        rating=int(req.get('rating',0))
                        if not 0<=rating<=5: raise ValueError('评分范围为 0 到 5')
                        row.update(topic=field(req,'topic',500,True),rating=rating,feedback=field(req,'feedback',4000))
                if old: entries.remove(old)
                entries.insert(0,row)
        else: raise ValueError('无效写入请求')
        s['revision']+=1
        atomic_save(STORE/'studio.json',s)
    return s

def prefs():
    return read(STORE/'hub.json',{})

def library(extra=None,styles=True):
    data=scan(prefs().get('extra',[]) if extra is None else extra)
    try:
        records=discovery.resources.records(STORE)
    except (OSError,ValueError,KeyError,TypeError) as e:
        records=[]
        data['issues'].append(dict(path='资源记录',message='请核对发现中心记录。'+str(e)))
    discovery.enrich(data['items'],records)
    if styles:
        data['styles']=build_styles(data['items'])
        discovery.media(data['styles'],records)
    return data

def find_ids(seq,lookup):
    result=[]
    for key in seq:
        options=lookup.get(key.casefold(),[])
        if len(options)!=1: raise ValueError('未知或有歧义的编号，请用完整 ID 核对 '+key)
        if options[0] not in result: result.append(options[0])
    return result

def skills_index(rows):
    result={}
    suites=Counter(suite_id(x) for x in rows)
    for x in rows:
        if not x['valid'] or x['slug']=='guanli-skill': continue
        for a in {x['id'].casefold(),x['name'].casefold(),x['slug'].casefold()}:
            result.setdefault(a,[]).append(x['id'])
        key=suite_id(x)
        if key and suites[key]>1: result[key.casefold()]=[key]
    return result

def style_index(styles):
    return {x['id'].casefold():[x['id']] for x in styles if x['available']}

def compact(item,paths=False):
    keys=['id','title','series','description','sources']
    if paths: keys += ['image','crop','video','prompt','entry','mgPrompt']
    data={k:item[k] for k in keys if item.get(k)}
    data['media']=media_kind(item)
    return data

def media_kind(item):
    vid=item.get('video','').lower()
    if vid.endswith(('.mp4','.webm')): return '视频'
    if vid.endswith('.gif') or item.get('image','').lower().endswith('.gif'): return '动图'
    if item.get('image'): return '静帧'
    if item.get('entry','').lower().endswith(('.html','.htm')) and 'code-animation-prompts' not in item.get('sources',[]):
        return '页面'
    return '文字'

def shortlist(data,query,scene='',limit=6,paths=False):
    """Only offer existing visual examples. Retain topic order, fill gaps by medium."""
    domain=scene or _intent(query.casefold())
    alternatives={
        '视频动效':'V1 V3 V9 V7 V6 VIDEO-remotion',
        '游戏互动':'VK-rpg V13 VK-pixel V8 V2 VK-cards',
        '界面设计':'WEB-floria WEB-impeccable VK-keynote V10 V6 VK-desktop',
        '软件插件':'WEB-impeccable WEB-floria VK-desktop V10 VK-keynote',
        '影像设计':'COVER-photo-abstract-editorial COVER-scenes-gathered-zine-v1-3 POSTER-type COVER-ink-wash-poster POSTER-doodle COVER-gc-minimal-zine-poster-v0-1',
        '科研答辩':'ART-t3_finance_chart VK-swiss VK-isotype VK-minimal PPT-horizon PPT-blackhole',
        '学习提升':'VK-chalk VK-isotype V7 V3 VK-paper VK-cards',
    }
    fallback=alternatives.get(domain,'')
    if re.search(r'ppt|幻灯|演示文稿|汇报|演讲|morph',query,re.I) and domain!='科研答辩':
        fallback='PPT-horizon PPT-saturn-sun PPT-blackhole PPT-mars PPT-cat VK-keynote'
    if re.search(r'公众号.*配图|封面设计|文章插画',query):
        fallback=alternatives['影像设计']
    limit=max(1,min(limit,8))
    active=[x for x in state()['preferences'] if x['scene'] in ('通用',domain)]
    likes=' '.join(x['likes'] for x in active)
    avoid=[w.casefold() for x in active for w in re.split(r'[，。、,；;\s]+',x['avoid']) if w and w not in query]
    pool=[x for x in data['styles'] if x.get('available') and (x.get('image') or x.get('video'))
          and not any(w in ' '.join([x['title'],*x['tags']]).casefold() for w in avoid)]
    candidates=rank_styles(pool,query+' '+likes,limit)
    ranked={x['id']:x for x in candidates}
    if fallback and len(ranked)<limit:
        for x in rank_styles(pool,fallback,8):
            ranked.setdefault(x['id'],x)
            if len(ranked)>=limit: break
    items=[dict(compact(x,paths),match='主题' if x in candidates else '同类参考') for x in ranked.values()]
    return dict(scene=domain,items=items,ids=list(ranked))

def advise(data, query, scene='', limit=10, config=None):
    s=state()
    config=prefs() if config is None else config
    result=recommend(data['items'],config,s,query,scene,limit=limit)
    domain=result['scene']
    active=[x for x in s['preferences'] if x['scene'] in (domain,'通用')]
    result['preferences']=[{k:x[k] for k in ['scene','likes','avoid']} for x in active]
    result['saved']=[dict(id=x['id'],name=x['name'],scene=x['scene']) for x in s['recipes']
                     if x['scene']==domain or x['name'] in query][:5]
    result['feedback']=[dict(skills=x['skills'],styles=x['styles'],rating=x['rating'],feedback=x['feedback'][:300])
                        for x in s['history'] if x['scene']==domain and x['rating']][:3]
    result['styles']=[]
    if result['visual'] or re.search(r'演示|答辩|汇报|图解|样片|风格|配图|界面|幻灯|ppt|morph',query,re.I):
        result['styles']=shortlist(data,query,domain)['items']
    pages=[s for s in data['styles'] if s.get('available') and s['series']=='GitHub 素材' and media_kind(s)=='页面']
    matches=rank_styles(pages,query,4)
    matches.extend(s for s in pages if domain in s['tags'] and s not in matches)
    result['pages']=[compact(s) for s in matches[:4]]
    result['counts']={'skills':len(data['items']),'styles':sum(x['available'] for x in data['styles']),'issues':len(data['issues'])}
    result['hubSynced']=bool(config)
    result['gaps']=discovery.gaps(result,query)
    return result

def recommend_for_topic(query, scene='', limit=10, extra=None, after_article=False):
    """Offer the conversation first. A phase hint applies only to this lookup."""
    video=scene.strip()=='视频动效' or _intent(query.casefold().strip())=='视频动效'
    if video:
        if after_article is not True:
            return dict(articleRequired=True,scene='视频动效',visual=False,plans=[],styles=[],candidates=[],
                        preferences=[],saved=[],feedback=[],forgotten=None,
                        message='请先在当前对话中和 GPT 讨论完整文章。确认全文后，再根据文章推荐改编方向和风格。')
        scene='视频动效'
    return advise(library(extra),query,scene,limit)

def desktop(req):
    op=req['op']
    if op=='discover':return discovery.dispatch(req,sys.modules[__name__])
    if op in ('boardList','boardGet','boardSave'): return director.dispatch(req,STORE)
    if op=='shortlist': return shortlist(library(req.get('extra')),field(req,'query',3000,True),field(req,'scene',60))
    if op=='scan': return library(req.get('extra',[]))
    if op=='advise':
        return recommend_for_topic(field(req,'query',3000,True),field(req,'scene',60),
                                   extra=req.get('extra',[]),after_article=req.get('afterArticle'))
    if op=='state': return state()
    return modify(req)

def args_parser():
    p=argparse.ArgumentParser(description='Skill Hub 本机技能管家')
    items=p.add_subparsers(dest='op',required=True)
    director.add_args(items)
    discovery.add_args(items)
    items.add_parser('status')
    for op in ('recommend','styles','search'):
        a=items.add_parser(op)
        if op=='recommend':
            a.add_argument('--discover',action='store_true',help='缺少适用技能或样例时，仅用通用关键词搜索公开 GitHub')
            a.add_argument('--after-article',action='store_true',help='仅在当前对话确认全文后，查询本次改编建议')
        a.add_argument('query',nargs='?' if op=='styles' else None,default='')
        a.add_argument('--limit',type=int,default=6 if op=='styles' else 10)
        a.add_argument('--scene',default='')
        a.add_argument('--source',default='')
        a.add_argument('--paths',action='store_true')
    a=items.add_parser('preview',help='按主题匹配并打开本机可见的样片')
    a.add_argument('query')
    a.add_argument('--scene',default='')
    a.add_argument('--limit',type=int,default=6)
    a.add_argument('--list-only',action='store_true')
    a.add_argument('--paths',action='store_true')
    a=items.add_parser('open')
    a.add_argument('view',choices=['discover','studio','styles','code','mg','art','saved','preferences','history','director'])
    a.add_argument('query',nargs='?',default='')
    a.add_argument('--ids',nargs='+',default=[])
    a=items.add_parser('select')
    a.add_argument('styles',nargs='+')
    a.add_argument('--append',action='store_true')
    items.add_parser('clear-selection')
    a=items.add_parser('selection')
    a.add_argument('--paths',action='store_true')
    a=items.add_parser('list')
    a.add_argument('kind',choices=GROUPS)
    a.add_argument('--scene',default='')
    a.add_argument('--name',default='')
    a.add_argument('--limit',type=int,default=12)
    for op in ('recipe','preference','record'):
        a=items.add_parser(op)
        a.add_argument('--id',default='')
        a.add_argument('--scene',default='通用')
        if op=='preference':
            a.add_argument('--likes',default='')
            a.add_argument('--avoid',default='')
        else:
            a.add_argument('--skills',nargs='+',default=[])
            a.add_argument('--styles',nargs='+',default=[])
            a.add_argument('--use-selection',action='store_true')
            if op=='recipe':
                a.add_argument('name')
                a.add_argument('--steps',default='')
                a.add_argument('--notes',default='')
            else:
                a.add_argument('topic')
                a.add_argument('--rating',type=int,default=0)
                a.add_argument('--feedback',default='')
    a=items.add_parser('delete')
    a.add_argument('kind',choices=GROUPS)
    a.add_argument('id')
    return p

def open_view(view,query='',ids=()):
    import base64
    if not (BASE/'SkillHub.exe').is_file():
        return dict(requested=view,hubReady=False,media=False,evidence='尚未安装桌面程序，请下载 Windows 完整包或按 BUILD.md 构建。仍可查阅本机风格和项目。')
    if len(query)>2000 or len(ids)>80: raise ValueError('一次最多传入 2000 字和 80 个风格编号')
    nonce=uuid.uuid4().hex
    token=base64.urlsafe_b64encode(json.dumps(dict(view=view,query=query,ids=ids,nonce=nonce),ensure_ascii=False).encode()).decode()
    if len(token)>32000: raise ValueError('请缩短主题或减少编号')
    receipt=STORE/('receipt-'+nonce+'.json')
    process=subprocess.Popen([str(BASE/'SkillHub.exe'),'--studio',token],cwd=BASE,close_fds=True,
                             stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    for _ in range(450 if view in ('code','mg') else 220):
        try:
            result=read(receipt,None)
            if result and result.get('view')==view:
                receipt.unlink(missing_ok=True)
                return dict(requested=view,hubReady=bool(result['ready']),media=bool(result.get('media')),
                            evidence=result.get('evidence',''))
            if view not in ('code','mg','styles','art','director') and (STORE/'last-open.txt').read_text(encoding='utf-8-sig')==nonce:
                return dict(requested=view,hubReady=True,media=False,evidence='已收到界面确认')
        except (OSError,json.JSONDecodeError): pass
        if process.poll() not in (None,0): break
        time.sleep(.1)
    return dict(requested=view,hubReady=False,media=False,evidence='未收到目标页面确认，请检查桌面权限或从 Skill Hub 手动打开')

def command(args):
    req=vars(args).copy()
    op=req['op']
    if op=='discover':return discovery.dispatch(req,sys.modules[__name__])
    if op=='board': return director.dispatch(req,STORE)
    limit=max(1,min(req.get('limit',10),50))
    query=req.get('query','')
    if op=='recommend':
        result=recommend_for_topic(field(req,'query',3000,True),args.scene,limit,after_article=args.after_article)
        if args.discover and result.get('gaps'):
            result['discovery']=discovery.suggest(result,query,args.after_article,sys.modules[__name__])
        return result
    if op=='preview':
        result=shortlist(library(),field(req,'query',3000,True),args.scene,limit,args.paths)
        if args.list_only: return result
        if not result['ids']: return dict(result,hubReady=False,media=False,evidence='未匹配到有图像或视频的本机样片，没有打开空窗口')
        return dict(result,**open_view('styles',ids=result['ids']))
    if op=='open':
        if args.view=='director' and query:
            director.dispatch({'op':'boardGet','id':query},STORE)
        if args.ids: args.ids=find_ids(args.ids,style_index(library()['styles']))
        return open_view(args.view,query,args.ids)
    s=state()
    if op=='list':
        records=[x for x in s[args.kind] if (not args.scene or x['scene']==args.scene) and
                 (not args.name or args.name in (x['id'],x.get('name'),x.get('topic'),x['scene']))]
        return dict(total=len(records),items=records[:limit])
    if op in ('preference','delete','clear-selection'):
        if op=='clear-selection': req.update(op='select',styles=[])
        if op=='preference': req.update(op='save',kind='preferences')
        result=modify(req)
        return dict(saved=True,revision=result['revision'],id=result['preferences'][0]['id'] if op=='preference' else None)
    d=library(styles=op!='search')
    rows=d['items']
    items=d.get('styles',[])
    if op=='status':
        return dict(home=str(BASE),version='4.0',hubSynced=bool(prefs()),skills=len(rows),sources=dict(Counter(r['source'] for r in rows)),
                    links=d['stats'],issues=d['issues'][:10],styles=sum(x['available'] for x in items),
                    images=sum(bool(x['image']) for x in items),videos=sum(x['video'].lower().endswith(('.mp4','.webm')) for x in items),
                    selection=len(s['selection']),records={k:len(s[k]) for k in GROUPS},revision=s['revision'])
    if op=='search':
        result=[]
        for r in rows:
            if args.source and args.source not in (r['source'],r['plugin']): continue
            values=[r['name'],r['slug'],r['id'],r['desc'],*r.get('card',[])]
            if not all(w in ' '.join(values).casefold() for w in query.casefold().split()): continue
            result.append(dict(id=r['id'],slug=r['slug'],title=r.get('card',[r['name']])[0],source=r['source'],valid=r['valid'],entry=r['entry'],suite=suite_id(r),summary=r.get('card',['','',r['desc']])[2][:180]))
        result.sort(key=lambda r:query.lower() not in (r['id'].lower(),r['slug'].lower(),r['title'].lower()))
        return dict(total=len(result),items=result[:limit])
    if op=='styles':
        pool=[x for x in items if not args.source or args.source in [*x['sources'],x['series']]]
        available=[x for x in pool if x['available']]
        return dict(indexed=len(pool),available=len(available),items=[compact(x,args.paths) for x in rank_styles(available,query,limit)])
    if op=='selection':
        index={x['id']:x for x in items if x['available']}
        return dict(updated=s['selectedAt'],revision=s['revision'],items=[compact(index[k],args.paths) for k in s['selection'] if k in index],missing=[k for k in s['selection'] if k not in index])
    if op in ('recipe','record'):
        req.update(op='save',kind='recipes' if op=='recipe' else 'history',skills=find_ids(req['skills'],skills_index(rows)))
        if req.get('use_selection'): req['styles']+=s['selection']
    req.update(styles=find_ids(req['styles'],style_index(items)),revision=s['revision'])
    updated=modify(req)
    if op=='select': return dict(selection=updated['selection'],revision=updated['revision'])
    return dict(saved=True,record=updated[req['kind']][0])

if __name__=='__main__':
    try:
        if sys.argv[1:2]==['--test-profile']:
            STORE=BASE/'data'/'test-guanli'
            del sys.argv[1]
        if sys.argv[1:2]==['--desktop']:
            if sys.argv[2:]==['--verify']: STORE=BASE/'data'/'test-guanli'
            response=desktop(json.loads(sys.stdin.buffer.read().decode('utf-8-sig')))
        else:
            response=command(args_parser().parse_args())
        print(json.dumps(response,ensure_ascii=False,separators=(',',':')))
    except Exception as err:
        print(str(err),file=sys.stderr)
        sys.exit(1)
