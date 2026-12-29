"""Read-only, offline index of local style libraries. Never evaluate a package's JS."""
import json
import re
from hashlib import blake2s
from pathlib import Path

CODE = 'code-animation-prompts'
MG = 'mg-styles-15'
ART = 'huashu-art-motion'
VIBE = 'vibe-knowledge'
PICTURES = {'.jpg', '.jpeg', '.webp', '.gif', '.png'}
MOVIES = {'.mp4', '.webm'}
PAGES = {'.html', '.htm'}


def _path(root, relative, extensions):
    """Resolve only regular local files inside the package. Ignore links escaping it."""
    if not isinstance(relative, (str, Path)) or not relative:
        return ''
    p = Path(relative)
    if p.anchor or ':' in str(p) or '..' in p.parts or p.suffix.lower() not in extensions:
        return ''
    try:
        p = (root/p).resolve(strict=True)
        if p.is_relative_to(root) and p.suffix.lower() in extensions and p.is_file() and p.stat().st_size:
            return str(p)
    except (ValueError, RuntimeError, OSError):
        pass
    return ''


def _read(root, name):
    path = _path(root, name, {'.json', '.js', '.md'})
    if path:
        with open(path, encoding='utf-8-sig') as f:
            return f.read(5_000_000)
    return ''


def _item(key, title, info, tags, source, image='', video='', entry='', prompt='',
          series='本地样例', **kwargs):
    return dict(id=key, title=title.strip(), description=info.strip()[:280],
                tags=list(dict.fromkeys(t.strip() for t in tags if isinstance(t, str) and t.strip())),
                sources=[source], image=image, video=video, entry=entry, prompt=prompt,
                series=series, available=True, **kwargs)


def _code(home, out):
    data = json.loads(_read(home, 'references/catalog.json'))
    categories = {s['id']: s['name'] for s in data['series']}
    entry = _path(home, 'assets/library/风格挑选.html', PAGES)
    for r in data['entries']:
        key = r['id']
        if not re.fullmatch('[A-Z]+[0-9]+', key):
            continue
        title = r.get('name') or ''
        fit, description = r.get('fit') or '', r.get('description') or ''
        tags = [r['category'], *r.get('tags', []), *re.split(r'[ ，、·/]+', fit)]
        info = ' '.join(filter(None, [description, ('适合 ' + fit) if fit else '']))
        prompt = _path(home, r.get('file'), {'.md'})
        picture = _path(home, r.get('image'), PICTURES)
        video = ''
        if key == 'X7':
            video = _path(home, 'assets/library/示例/X7_英雄漫画_只给一句话/ink-and-thunder.mp4', MOVIES)
        # A few M-series slots in this catalogue contain headings but no actual prompt.
        if not title:
            body = _read(home, r.get('file')).partition('## 风格提示词')[2].strip()
            title = body[:24]
            info = body[:120] or '原始目录只有空白条目，暂不参与推荐。'
        obj = _item(key, title or '暂无内容', info, tags, CODE, picture, video, entry, prompt,
                    categories.get(r['series'], r['series']))
        obj['available'] = bool(title and (prompt or picture or video))
        out[key] = obj


def _motion(home, out):
    # The installed adapter lives next to the original web gallery. V numbers are page
    # positions, not filenames. V1 points to 05-cel-boil, not 01-flat-vector.
    lib = home if (home/'site/data.js').is_file() else home.with_name(MG)
    entry = _path(lib, 'index.html', PAGES)
    source = _read(lib, 'site/data.js')
    head = re.search(r'window\.FILMS\s*=\s*', source)
    if not head:
        return
    films = json.JSONDecoder().raw_decode(source[head.end():])[0]
    for film in films:
        key = 'V' + str(int(film['n']))
        slug = film['slug']
        if not re.fullmatch(r'[a-z0-9-]+', slug):
            continue
        aliases = [*film['name'], film['name_en'], film['work'], 'MG', slug]
        prompt = _path(lib, 'prompts/' + slug + '.md', {'.md'})
        item = out.get(key)
        if item:
            item['sources'].append(MG)
            item['tags'] = list(dict.fromkeys([*item['tags'], *aliases]))
            item['prompt'] = item['prompt'] or prompt
        else:
            item = _item(key, ' '.join(film['name']), '', aliases, MG, prompt=prompt)
        item.update(series='MG 动效', entry=entry or item['entry'], mgSlug=slug,
                    description=film['about'][:220], aliases=aliases, mgPrompt=prompt,
                    image=_path(lib, film['poster'], PICTURES) or item['image'],
                    video=_path(lib, film['video'], MOVIES))
        item['available'] = bool(item['video'] or item['prompt'] or item['image'])
        out[key] = item


# Reading order on the original 2936 × 1940 contact sheet, arranged by era.
_TILES = [1, 2, 3, 4, 20, 34, 5, 6, 32, 17, 8, 29, 9, 19, 10, 28, 36, 18,
          11, 12, 22, 33, 23, 24, 30, 13, 21, 27, 31, 14, 25, 15, 26, 35, 16]


def _art(home, out):
    cards = Path('references/风格配方')
    sheet = _path(home, 'assets/全风格总览.jpg', PICTURES)
    for line in _read(home, cards/'INDEX.md').splitlines():
        if not line.startswith('|'):
            continue
        cols = [re.sub(r'\[([^\]]+)\]\([^)]+\)', r'\1', c.strip()) for c in line.split('|')[1:-1]]
        if len(cols) < 3 or not re.fullmatch(r'\d{2}_\w+', cols[0]):
            continue
        slug = cols[0]
        key, n = 'ART-' + slug, int(slug[:2])
        prompt = _path(home, cards/(slug + '.md'), {'.md'})
        if not prompt:
            continue
        research = '研究配方' in cols[2]
        title = cols[1].split('（')[0]
        info = '。'.join(cols[2:4]) + '。'
        if research:
            title, _, subject = title.partition('：')
            info = subject + '。研究配方，跨场景应用前宜先试做。'
        if n == 37:
            title += ' 扁平描边卡通'
        series = '艺术史样片' if n in _TILES else '研究配方' if research else '艺术动画'
        image = _path(home, 'assets/新风格v2_证据/' + slug + '.jpg', PICTURES)
        aliases = [slug, slug.split('_', 1)[1]]
        if n == 19:
            aliases += ['焦虑', '压力', '不安', '压抑']
        elif n == 17:
            aliases += ['东方', '国风', '留白', '水墨']
        item = _item(key, title, info, [series, *aliases], ART, image, prompt=prompt, series=series)
        if sheet and n in _TILES:
            row, col = divmod(_TILES.index(n), 6)
            item.update(image=sheet, entry=sheet, crop=[round(a*100/b, 7) for a, b in
                ((8+488*col, 2936), (102+312*row, 1940), (480, 2936), (270, 1940))])
        elif image:
            item['entry'] = image
        out[key] = item
    for f in sorted((home/'references/动画语法').glob('*.md')):
        if not re.fullmatch('[yt][0-9]+_[a-z0-9_]+', f.stem):
            continue
        path = f.relative_to(home)
        lines = [s.strip() for s in _read(home, path).splitlines() if s.strip()]
        if len(lines) < 2:
            continue
        title = lines[0].split('·')[-1].split('：')[0].split('（')[0].strip()
        info = re.sub(r'^[> ]*一句话(?:语法)?：', '', lines[1]).strip('* ')
        key = 'ART-' + f.stem
        img = _path(home, 'assets/动画语法/' + f.stem + '_总览.jpg', PICTURES)
        out[key] = _item(key, title, info, ['动画语法', f.stem, '科普'], ART, img, entry=img,
                         prompt=_path(home, path, {'.md'}), series='动画语法')


def _vibe(home, out):
    lib = json.loads(_read(home, 'styles/catalog.json'))
    wall = _path(home.parent.parent, 'docs/style-wall.jpg', PICTURES) if home.parent.name == 'skills' else ''
    for style in lib['styles']:
        name = style['key']
        if not re.fullmatch(r'[a-z0-9_-]+', name):
            continue
        key = 'VK-' + name
        base = Path('styles')/name
        text = style['one'] + '。适合 ' + style['fit']
        tags = [style['fam'], style['tier'], *style['tone'], style['en'], *style['keywords']]
        out[key] = _item(key, style['name'], text, tags, VIBE, _path(home, base/'still.jpg', PICTURES),
                         entry=wall, prompt=_path(home, base/'STYLE.md', {'.md'}), series='知识短片')


def _example(out, row, root, key, title, image='', video='', entry='', info=''):
    picture = _path(root, image, PICTURES)
    movie = _path(root, video, MOVIES)
    page = _path(root, entry, PAGES | PICTURES)
    if not any((picture, movie, page)):
        return
    name = row['slug']
    card = row.get('card') or [name, '本地样例', row.get('desc', '')]
    out[key] = _item(key, title or card[0], info or card[2], card[:2], name, picture, movie, page,
                     series=card[1])


def _showcases(rows, out):
    """A few galleries in this library live in a sibling repo or at the monorepo root."""
    homes = {slug: Path(row['target']).parent for slug, row in rows.items()}
    shelf = next((p.parent.parent for p in homes.values() if p.parent.name == 'bundled-skills'
                  and p.parent.parent.name == 'style-shelf'), None)
    if shelf:
        for slug, row in rows.items():
            cover = 'public/skill-assets/'+slug+'/cover.png'
            if _path(shelf, cover, PICTURES):
                _example(out, row, shelf, 'COVER-'+slug, '', cover, entry='docs/images/style-shelf-gallery.png')
    if 'vox-director' in rows:
        slug = 'vox-director'
        for code, title in [('football', '足球'), ('money', '货币'), ('silicon-valley', '硅谷简史'), ('tang', '唐朝')]:
            _example(out, rows[slug], homes[slug], 'VOX-'+code, '拼贴解说 · '+title,
                     'assets/thumbs/'+code+'.jpg', 'assets/showcase-'+code+'.mp4')
    if 'officecli' in rows and homes['officecli'].parent.name == 'skills':
        directory = homes['officecli'].parent.parent
        for name, suffix, title in [
            ('academic-paper', 'academic-paper', '学术论文排版'), ('annual-report', 'docx', '年度报告'),
            ('budget-tracker', 'xlsx', '预算追踪表'), ('employee-handbook', 'docx', '员工手册'),
            ('gradebook', 'xlsx', '成绩册'), ('project-proposal', 'docx', '项目提案'),
            ('sales-dashboard', 'data-dashboard', '销售数据看板')]:
            row = rows.get('officecli-'+suffix, rows['officecli'])
            _example(out, row, directory, 'DOC-'+name, title, 'assets/showcase/'+name+'.png')
        for name, title in [('blackhole', '黑洞'), ('cat', '猫咪'), ('horizon', '地平线'),
                            ('mars', '火星'), ('saturn+sun', '土星和太阳')]:
            _example(out, rows.get('officecli-pptx', rows['officecli']), directory,
                     'PPT-'+name.replace('+', '-'), '幻灯片动效 · '+title, 'assets/'+name+'.gif')
    if 'vibe-knowledge-film' in rows:
        slug = 'vibe-knowledge-film'
        for name, title in [('fold_C', '夜曲 · 折叠'), ('info_C', '信息展示'), ('pigeon_B', '寓言 · 鸽子的迷信'),
                            ('stim_B', '节奏与刺激')]:
            _example(out, rows[slug], homes[slug], 'FILM-'+name, title, 'examples/look_'+name+'.jpg',
                     'examples/'+name+'.gif', 'examples/look_kit_gallery.jpg')
    for slug, parent, key, title, image, video, entry in [
        ('design-taste-frontend', 'taste-skill', 'WEB-floria', 'Floria 品牌网站', 'examples/floria-top.webp', '', 'examples/floria-full.webp'),
        ('impeccable', 'impeccable', 'WEB-impeccable', '落地页改版', 'docs/images/readme-with.webp', '', 'demos/landing-demo/index.html'),
        ('remotion-motion-graphics', 'claude-remotion-skill', 'VIDEO-remotion', '动效剪辑演示', 'demo.gif', 'demo.mp4', ''),
        ('heytea-doodle-poster', '', 'POSTER-type', '实物海报 · 手写标题', 'assets/examples/after-typography.jpg', '', ''),
        ('heytea-doodle-poster', '', 'POSTER-doodle', '实物海报 · 角色涂鸦', 'assets/examples/after-doodle.jpg', '', ''),
        ('apple-design', '', 'WEB-apple', '界面组件与明暗配色', '', '', 'assets/exemplo.html')]:
        if slug in homes:
            home = homes[slug]
            base = next((p for p in home.parents[:3] if p.name == parent), home)
            _example(out, rows[slug], base, key, title, image, video, entry)


_SAMPLE_FOLDERS = {'gallery', 'showcase', 'examples', 'example', 'samples', 'templates',
                   'demos', 'demo', 'preview', 'previews', 'styles', 'library', 'videos',
                   '样片', '风格', '风格库', '样例', '模板', '预览', '示例'}
_LIBRARY = re.compile('gallery|showcase|pick|select|catalog|preview|styles?|sample|demo|'
                      '挑选|风格|样片|总览|选择|模板|预览|案例|图鉴|示例|^index$', re.I)


def _discover(rows, out):
    # Limit traversal to preview-like folders. Do not follow junctions/symlinks or
    # expose arbitrary files outside a package via a catalogue-supplied relative path.
    used = {obj[k] for obj in out.values() for k in ('image', 'video', 'entry') if obj[k]}
    for slug, row in rows.items():
        if slug in {CODE, ART, MG, VIBE, 'vox-director', 'vibe-knowledge-film', 'heytea-doodle-poster'}:
            continue
        base = Path(row['target']).parent
        pending = [(base, 0, False)]
        found = {}
        # Tight limits also keep accidentally huge data directories out of Hub.
        remaining = 600
        while pending and remaining > 0:
            folder, depth, sample = pending.pop()
            try:
                children = sorted(folder.iterdir())
            except OSError:
                continue
            for child in children:
                remaining -= 1
                if remaining < 0:
                    break
                name = child.name.lower()
                if name.startswith('.') or name in {'node_modules', 'tests', 'fixtures', 'build', 'vendor'}:
                    continue
                if child.is_symlink() or child.is_junction():
                    continue
                if child.is_dir():
                    if depth < 3 and (name in _SAMPLE_FOLDERS or name in {'assets', 'docs', 'public', 'web', 'site'} or sample):
                        pending.append((child, depth+1, sample or name in _SAMPLE_FOLDERS))
                    continue
                ext = child.suffix.lower()
                if ext not in (PICTURES | MOVIES | PAGES):
                    continue
                if ext in PAGES:
                    if not _LIBRARY.search(child.stem) or (name.startswith('index.') and not sample and depth > 1):
                        continue
                elif not sample and not _LIBRARY.search(child.stem):
                    continue
                if re.search('logo|icon|sprite|watermark|sponsor|qrcode|texture|banner', name):
                    continue
                if str(child) in used:
                    continue
                rel = child.relative_to(base)
                part = 'entry' if ext in PAGES else 'image' if ext in PICTURES else 'video'
                found.setdefault(rel.with_suffix(''), {})[part] = rel
        for i, (stem, files) in enumerate(list(found.items())[:24], 1):
            name = stem.name if stem.name.lower() not in {'index', 'cover', 'still', 'preview'} else stem.parent.name
            if re.fullmatch('[a-fA-F0-9-]{20,}', name or '') or not name:
                name = '样例 ' + str(i)
            card = row.get('card') or [slug]
            digest = blake2s((slug+'/'+stem.as_posix()).encode('utf8'), digest_size=6).hexdigest()
            _example(out, row, base, 'EX-'+digest, card[0]+' · '+name, **files)


def build_styles(rows):
    """Snapshot from scan.scan()['items']. Entries are data, never shell commands."""
    personal = {}
    for row in rows:
        if row.get('source') in ('personal', 'shared') and row.get('target') and row.get('valid', True):
            personal.setdefault(row['slug'], row)
    out = {}
    # Treat unavailable drives and malformed optional catalogues as local failures.
    for source, index in [(CODE, _code), (MG, _motion), (ART, _art), (VIBE, _vibe),
                          (None, _showcases), (None, _discover)]:
        try:
            if source is None:
                index(personal, out)
            elif source in personal:
                index(Path(personal[source]['target']).parent, out)
        except (OSError, RuntimeError, ValueError, TypeError, KeyError, AttributeError, IndexError):
            continue
    return list(out.values())


# Associations refer to the source's own identifiers. They augment literal matches
# for topics where the phrase in the brief rarely appears in the gallery's name.
_INTENTS = [
    (r'分镜|手绘动画|绘本|儿童绘画', 'V1 VK-paper ART-16_2026 V3 V7'),
    (r'游戏|闯关|角色运动|像素风|答题反馈', 'VK-rpg V13 VK-pixel V8 V2 VK-cards'),
    (r'网页|界面动效|滚动动效|交互页面|gsap|软件界面|交互原型', 'WEB-floria WEB-impeccable VK-keynote V10 V6 VK-desktop'),
    (r'海报|配图|插画设计|照片杂志|封面设计', 'COVER-photo-abstract-editorial COVER-scenes-gathered-zine-v1-3 POSTER-type COVER-ink-wash-poster POSTER-doodle COVER-gc-minimal-zine-poster-v0-1'),
    (r'变形切换|转场演示|morph|幻灯片动效|ppt动效', 'PPT-horizon PPT-blackhole PPT-saturn-sun PPT-cat PPT-mars'),
    (r'艺术史|名画|绘画流派', 'ART-17_ink ART-20_dunhuang ART-08_impressionism ART-19_munch ART-28_monet ART-34_shadowpuppet'),
    (r'开场悬念|铺垫|欲言又止', 'A2 A1 VK-silent C1 V4'),
    (r'爆发|强烈反差|重音|金句', 'A3 V15 A1 V6 VK-titles'),
    (r'尾声|结尾升华|停顿|舒缓', 'VK-minimal C4 ART-28_monet V1 ART-17_ink'),
    (r'动画解说|知识讲解|图解|贴纸', 'V7 V3 VK-isotype ART-y1_kurzgesagt V2 VK-chalk'),
    ('为你好|被说教|催促|语言压力|情感压力|心理压力|亲子冲突', 'A1 A2 A3 ART-19_munch M9 C3'),
    ('亲子|家庭日常|儿童故事|放手|第一次独立|初次尝试', 'V1 VK-paper C4 VK-sketch ART-28_monet V3'),
    ('压抑|焦虑|不安|内心|独白|内耗|情绪', 'A2 ART-19_munch M9 C3 A1 M10'),
    ('文字动画|动态排版|动态文字|字幕|文字动效|打字机', 'A2 A3 A1 ART-y5_kinetic_type M3 VK-swiss'),
    ('科普|知识短片|知识视频|原理讲解', 'V7 M19 ART-y1_kurzgesagt M21 ART-y2_vox V3'),
    ('数学|物理|证明|函数|几何原理', 'ART-t1_3b1b VK-darkmath M18 X31 M1 F1'),
    ('研究结果|图表|统计|数据|财报|经济学|财经', 'ART-t3_finance_chart F1 VK-isotype ART-y6_presenter_explainer F3 F2'),
    ('敦煌|飞天|壁画', 'ART-20_dunhuang VK-dunhuang Z8 ART-55_dunhuang ART-02_egypt'),
    ('水墨|东方意境|写意|山水|笔墨', 'ART-17_ink VK-paper C1 Z1 Z3 ART-50_ma_yuan'),
    ('历史|朝代|国风|古风|非遗', 'VK-gufeng VK-scroll M20 ART-34_shadowpuppet M30 ART-20_dunhuang'),
    ('复古|录像带|怀旧|旧时光', 'G1 V12 ART-26_vaporwave V13 VK-desktop VK-silent'),
    ('拼贴|撕纸|剪报|手帐|手账', 'V9 ART-y2_vox X9 VK-collage X8 VK-journal'),
    ('产品发布|发布会|苹果风|科技产品', 'M6 ART-t2_keynote_ui VK-keynote V10 M24'),
    ('无旁白|无对白|默片', 'M27 VK-silent FILM-fold_C FILM-pigeon_B M28'),
    ('墨水|安静|治愈|平静|释然|温柔', 'C4 ART-28_monet D2 V1 C1 ART-08_impressionism'),
    (r'(?<!文字)(?<!滚动)(?<!界面)(?<!ppt)动效|动态图形|动态图标|动态图像|动态设计', 'V1 V6 V10 V3 V11 V14'),
    ('代码动画|视觉动效', 'A2 B3 C1 V1 V6 V11'),
    ('网页设计|界面设计|网站设计|产品首页', 'WEB-floria WEB-impeccable WEB-apple VK-keynote'),
    ('论文答辩|学术答辩|科研汇报|组会汇报', 'ART-t3_finance_chart VK-swiss VK-minimal F1 F3 DOC-academic-paper'),
]


def rank_styles(styles, query, limit=6):
    """Return matching usable style objects, preserving exact-ID order if specified."""
    raw = query.strip().casefold()
    if limit <= 0:
        return []
    if not raw:
        return [s for s in styles if s.get('available', True)][:limit]
    ids = re.findall(r'[a-z0-9_-]+', raw)
    ids = [re.sub(r'^([a-z]+)0+([1-9])', r'\1\2', s) for s in ids]
    explicit = {s['id'].casefold() for s in styles}
    explicit.update(s['mgSlug'] for s in styles if 'mgSlug' in s)
    explicit.update(s['id'][4:].casefold() for s in styles if s['id'].startswith('ART-'))
    only_ids = bool(ids) and all(i in explicit for i in ids)
    boosts = {}
    for rule, choices in _INTENTS:
        if re.search(rule, raw):
            for pos, key in enumerate(choices.split()):
                boosts[key] = boosts.get(key, 0) + 100 - pos * 10
    words = set(re.findall('[a-z0-9_-]{2,}|[\u3400-\u9fff]+', raw))
    terms = {part for word in words for part in
             ([word] if word.isascii() or len(word) <= 2 else [word[i:i+2] for i in range(len(word)-1)])}
    terms.difference_update(('帮我', '我想', '制作', '一个', '想要', '风格', '视频', '动画', '适合', '推荐'))
    scores = []
    for item in styles:
        if not item.get('available', True):
            continue
        key = item['id']
        names = {key.casefold(), item.get('mgSlug', '').casefold()}
        if key.startswith('ART-'):
            names.add(key[4:].casefold())
        exact = next((index for index, token in enumerate(ids) if token in names), None)
        title = item['title'].casefold()
        keywords = ' '.join([*item['tags'], *item['sources'], item.get('series', '')]).casefold()
        details = item['description'].casefold()
        value = boosts.get(key, 0)
        if exact is not None:
            value = 10000 - exact
        elif only_ids:
            continue
        else:
            if title == raw or len(title) >= 2 and title in raw:
                value += 160
            value += sum(14 if w in title else 7 if w in keywords else 3 if w in details else 0 for w in terms)
        if value:
            scores.append((value, item))
    scores.sort(key=lambda pair: -pair[0])
    return [s for _, s in scores[:limit]]
