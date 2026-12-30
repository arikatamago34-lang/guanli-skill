"""Offline candidate retrieval. No skill code is imported or executed."""
import re
from collections import Counter, defaultdict
from pathlib import PurePosixPath


def suite_id(row):
    """Keep Hub's annotation keys in sync with ui/families.js."""
    if row.get('plugin'):
        return 'suite/plugin/' + row['plugin']
    if row.get('source') == 'shared' and row['slug'] in ('review', 'review-security', 'review-bugbot'):
        return 'suite/shared/review'
    parent = PurePosixPath(row.get('target', '').replace('\\', '/').lower()).parent.parent
    if parent.name in ('skills', 'bundled-skills', 'skill'):
        parent = parent.parent
        if not parent.name or parent.name.startswith('.'):
            return ''
    elif parent.name != 'silhouette-group-collage':
        return ''
    return 'suite/repo/' + str(parent)


def _intent(text):
    """Identify the deliverable before interpreting subject matter."""
    text = re.sub(r'(?:不需要|不要|不用|别|不|先别|请)?(?:自动|主动)?(?:弹出|打开|唤起|启动|弹|跳转到|开)(?:任何|对应的?|这个|本地|原版|预览|挑选|风格|样片|管理|相关|的|\s)*(?:网页|网站|浏览器|窗口|界面|页面|风格库|软件)', ' ', text)
    # Remove a negated output without removing a request like “先别制作视频，先讨论视频选题”.
    film=r'(?:短视频|视频|动画片|动画|短片|宣传片|纪录片|预告片|微电影|短剧|口播|vlog|video)'
    text=re.sub(r'(?:不做|无需|不需要|不拍|不要做|不要)(?:任何|制作|拍摄)?'+film, ' ', text)
    has = lambda pattern: re.search(pattern, text)
    game = r'游戏|互动闯关|互动解谜|互动答题|互动故事|互动小说|闯关挑战'
    app = r'软件|插件|浏览器扩展|桌面工具|客户端|(?:桌面|移动|手机|ios|安卓|android|macos|windows)\s*应用|应用程序|(?<![a-z])app(?![a-z])'
    # Distinguish an interactive deliverable from a presentation about one.
    # For example, 网页小游戏 and 视频剪辑软件 should win over 网页 and 视频.
    head = re.split('[，。！？,!?]', text, 1)[0]
    boundary = r'(?=\s*(?:$|用来|来|可以|能|支持|保存|管理|整理|用于|实现))'
    subject = re.search('介绍|讲解|主题是|主题为|关于|围绕|评测', head)
    if not subject and re.search('(?:' + game + r')(?:玩法|关卡|原型|交互|开发)?' + boundary, head):
        return '游戏互动'
    if not subject and not has('gsap') and re.search('(?:' + app + r')(?:开发|原型)?' + boundary, head):
        return '软件插件'
    # A video may be the source, an embedded asset, or a separate deliverable.
    if has(film+r'.{0,14}(?:改写成|写成|转成|整理成|改成|转为|提炼成|总结成|改写为).{0,10}(?:公众号|文章|推文|图文|文字稿)'):
        return '写作表达'
    if has(r'(?:ppt|幻灯片|演示文稿).{0,12}(?:动画|动效|转场|嵌入视频)') and not has(r'做成|录成|导出为|转成|宣传片|短片|短视频|制作视频'):
        return '文档办公'
    embedded=has(r'(?:带|含|嵌入|播放|插入|展示|管理|上传|支持|放入)(?:有|现有|已有|一段)?(?:短视频|视频|动画)')
    if not embedded and has(film+r'(?=$|[，。、！,!? /+和与及]|还有|以及|并|再做|来讲|讲述|介绍|讲解)'):
        if not has(r'(?:网页|网站|页面|滚动|按钮|交互|gsap|界面|游戏).{0,8}(?:动效|动画)(?:$|[，。、！,!?])') or has(r'讲网页|讲解|介绍|讲述|做成|动画片|短视频|宣传片'):
            return '视频动效'
    if has(r'网页|网站|前端|落地页|滚动视差|交互页面|界面|gsap|webpage|website|\bui\b|作品集|小程序'):
        return '界面设计'
    if has(r'视频封面|海报|封面图|拼贴画|配图|插画集|照片墙|抠图|剪影|人像|明信片|壁纸|图片编辑|摄影集|插图|画一[张幅个]|poster'):
        return '影像设计'
    if has(film+r'|推广片|动效|分镜|片头|拍片|motion|风格库|样片|字雨|光标打字|大字冲击|code-animation-prompts|mg-styles-15'):
        return '视频动效'
    if has(r'答辩|组会|学术报告|开题汇报') or (has('论文|科研|学术|研究') and has('ppt|幻灯片|演示|汇报')):
        return '科研答辩'
    if has('论文|文献|科研|学术|审稿|投稿|期刊|开题|综述|引文|引用格式|研究计划|统计报告|zotero|sci-skill'):
        return '学术科研'
    if has(r'(?<![a-z])(?:pptx?|docx?|xlsx?)|excel|word|officecli|幻灯片|演示文稿|汇报|表格|文档|报表|财务|数据看板|数据分析|路演|数据清洗'):
        return '文档办公'
    if has('文案|公众号|推文|文章|写作|改写|改稿|润色|精简|冗余|修改措辞|演讲稿|新闻稿|发言稿'):
        return '写作表达'
    if has('海报|照片|绘画|水墨|平面设计|图像|插画|插图|图片|合照|头像|封面|实景|相片|绘图|拼贴'):
        return '影像设计'
    if has('审查|代码检查|检查代码|review'):
        return '开发工具'
    if has('学习|复习|自学|备考|考研|错题|背单词|练习题|系列课|课程|教我|想学|学英语|学高数'):
        return '学习提升'
    if has(game):
        return '游戏互动'
    if has(app):
        return '软件插件'
    if has('编程|脚本开发|代码|调试|github|合并请求|bug|pull request'):
        return '开发工具'
    return '通用'


def _routes(scene, text, likes):
    """Skill names are roles to look up, never evidence of installation."""
    has = lambda pattern: re.search(pattern, text)
    if scene == '视频动效':
        silent = has('无旁白|无口播|不要旁白|不要人声|静音|无声|无人声')
        script = 'vibe-knowledge-film' if silent else 'vibe-knowledge'
        study = has('科普|讲解|解说|知识|心理|教学|原理|课程|论文|文献')
        emotion = has('情绪|文字|亲子|父母|压力|为你好|金句|独白|字雨|打字|心理')
        artist = has('艺术|画风|水墨|油画|艺术史|画作|莫奈|印象|古风|分镜')
        motion = 'code-animation-prompts'
        mg = 'mg-styles-15'
        art = 'huashu-art-motion'
        cut = 'remotion-motion-graphics'
        if study or silent:
            first = script
        elif artist:
            first = art
        elif emotion or has('代码|code-animation-prompts'):
            first = motion
        elif has('mg|样片|动效|风格'):
            first = mg
        else:
            first = cut
        second = motion if emotion else art if artist else mg
        if first == second:
            second = cut
        story = ('先让光标打出一句话又删掉，再让重复的字压满画面，结尾留出一句回应。'
                 if emotion else '先让观众猜结果，再逐步揭示关键变化，末尾用同一镜头验证。')
        stage = mg if second == cut else cut
        return [
            ('讲清主线', [first, second], '从定稿中找出核心问题、关键依据和结论，核对观众能否跟上每一步。', story),
            ('节奏编排', [motion, stage], '先找原文中的转折和必要铺垫，再安排表达节奏，避免省略关键原因。', '只在情绪或信息转折处改变动作强度，其余画面留白。'),
            ('视觉叙事', [art, mg, cut], '找出原文中最难理解的变化，选择能说明它的构图，保留必要的文字解释。', '用同一个物件的变化串起不同场景，减少对解释性字幕的依赖。')
        ]
    if scene == '科研答辩':
        core = 'sci-skills-paper-presentation'
        return [
            ('先理清答辩主线', [core, 'officecli-pptx'], '从论文提炼问题、方法、关键结果和边界，先做封面与两页正文。', '让每页标题直接回答一个可能被追问的问题。'),
            ('图表讲证据', ['sci-skills-scientific-figures', 'officecli-pptx'], '核对原始图表、单位与结论，再将关键图和解释排在一起。', '同一张图先展示总体趋势，再标出支持论点的局部。'),
            ('演示研究机制', [core, 'morph-ppt'], '选一个难讲的过程，拆成三个相邻状态，准备静态备用页。', '用一组固定坐标呈现变化，其他页面保留静态以减少干扰。')
        ]
    if scene == '学术科研':
        specialty = [
            ('审稿意见|回复审稿|返修|回信', 'reviewer-response'),
            ('推荐期刊|选刊|投哪|期刊推荐|投稿期刊', 'journal-recommendation'),
            ('投稿前|模拟审稿|预审', 'presubmission-review'),
            ('检索|查文献|找文献|核验|检索式|文献库|综述|查论文', 'literature-search'),
            ('润色|学术英语', 'academic-polishing'), ('改写', 'aigc-authorial-rewriting'),
            ('绘图|图表|画图|机制图', 'scientific-figures'), ('统计|显著性', 'statistical-reporting'),
            ('写论文|撰写|写作|起草', 'manuscript-writing'), ('精读|读论文|读懂|讲解', 'paper-deep-reading')
        ]
        task = next(('sci-skills-' + suffix for pattern, suffix in specialty if has(pattern)), 'sci-skills')
        return [
            ('按阶段推进', [task], '先核对现有材料与目标，再标出本轮交付物和缺失信息。', '把每项判断与可追溯的证据放在一起，单列待核实项。'),
            ('证据复核', ['sci-skills-literature-search', 'scientific-writing'], '核对与当前问题直接相关的文献，整理证据和适用范围。', '将支持与反对同一判断的证据并排，解释分歧来自哪里。'),
            ('交叉检查', ['write-scientific-manuscript', 'sci-skills-presubmission-review'], '有初稿时检查逻辑与引文，再从读者角度列出最需要补证的地方。', '选最容易被质疑的一句结论，反向定位原文或图表。')
        ]
    if scene == '影像设计':
        choices = [('水墨|国画', 'ink-wash-poster'), ('抠图|去背景', 'human-cutout-engine'),
                   ('合影|合照|剪影', 'silhouette-group-collage'), ('涂鸦', 'heytea-doodle-poster'),
                   ('抽象|双联', 'photo-abstract-editorial'), ('黑胶', 'vinyl-image-generator'),
                   ('手绘|小黑|公众号|文章配图', 'ian-xiaohei-illustrations'), ('纸感|极简', 'gc-minimal-zine-poster-v0-1'),
                   ('旅行|实景|杂志|照片|拼贴|相片', 'scenes-gathered-zine-v1-3')]
        first = next((skill for pattern, skill in choices if has(pattern)), None)
        if not first:
            first = next((skill for pattern, skill in choices if re.search(pattern, ' '.join(likes))), 'imagegen')
        if first == 'human-cutout-engine':
            return [('保留主体', [first], '标记要保留的主体，先检查发丝、边缘和道具，再导出透明底。', '在明暗两种背景上分别检查边缘。')]
        return [
            ('主题先行', [first], '先明确保留的主体、用途和比例，试两版构图再定稿。', '把文字放在视觉动线的终点，缩小到手机尺寸确认仍可读。'),
            ('实景与抽象', ['photo-abstract-editorial'], '有原片时保留一个真实场景，提取主色与轮廓制作对照画面。', '让真实景物和抽象色块共用同一条地平线。'),
            ('插画叙事', ['scene-distillation-zine-v1-3'], '从参考照片提炼三个特征，先做单幅插画，再延伸成系列。', '用同一处地标串联不同时间的记忆。')
        ]
    if scene == '界面设计':
        scroll = has('滚动|视差|scroll')
        lead = 'gsap-scrolltrigger' if scroll else 'apple-design' if has('苹果|apple|ios') else 'redesign-existing-projects' if has('改版|现有|重构') else 'design-taste-frontend'
        return [
            ('核心页面', [lead, 'impeccable'], '先搭出首屏与一个真实交互，检查窄屏、键盘和内容层级。', '让用户第一眼看见最重要的内容和下一步操作。'),
            ('滚动叙事', ['gpt-taste', 'gsap-scrolltrigger'], '将内容分成三个段落，做一个滚动片段，并提供减弱动态效果的版本。', '固定主视觉，把页面滚动距离映射到关键状态。'),
            ('品牌延展', ['brandkit', 'design-taste-frontend'], '先从现有素材提炼配色和字体，再应用到首屏与详情页。', '用一个可复用的图形元素串联导航、标题和空状态。')
        ]
    if scene == '文档办公':
        if has('excel|表格|财务|看板|仪表盘|数据|报表|xlsx'):
            main = 'officecli-data-dashboard' if has('看板|仪表盘|可视化') else 'officecli-financial-model' if has('财务建模|财务模型') else 'officecli-xlsx'
            return [
                ('可核对的表格', [main], '先检查列名、单位和缺失值，再用小样本验证公式和合计。', '为异常值保留回查原始行的线索。'),
                ('核对数据' if main == 'officecli-data-dashboard' else '动态看板',
                 ['officecli-xlsx' if main == 'officecli-data-dashboard' else 'officecli-data-dashboard'],
                 '先定义关键指标口径，再布置趋势、对比和明细。', '在同一视图呈现目标与实际偏差。'),
                ('汇报摘要', [main, 'morph-ppt'], '从核对过的表格中提取关键图，做成一组汇报页。', '按现象、原因、建议的顺序逐步呈现。')
            ]
        if has('ppt|演示|路演|幻灯片|汇报'):
            lead = 'officecli-pitch-deck' if has('融资|路演') else 'morph-ppt-3d' if has('3d|三维') else 'officecli-pptx'
            return [
                ('内容先行', [lead], '梳理每页的主张和证据，先做三页样稿。', '用结论式标题串起整场演示。'),
                ('平滑过渡', ['morph-ppt'], '找出需要解释的变化过程，在相邻页面间保留同一对象。', '把拆解步骤变成连续观察，而非整页切换。'),
                ('立体展示', ['morph-ppt-3d'], '有合适的三维模型时，选取两到三个观察角度。', '从整体转向局部，再回到总览。')
            ]
        return [('可编辑文档', ['officecli-word-form' if has('表单|填写') else 'officecli-docx' if has('word|docx|文档') else 'officecli'], '核对原文件与格式要求，先完成一页样稿，再检查全文。', '用统一标题、图注和目录降低后续修改成本。')]
    if scene == '写作表达':
        return [('清晰表达', ['anti-defensive-writing'], '梳理目标读者和关键判断，保留必要限定，删去重复解释。', '用一个具体场景开篇，末尾回应开头的问题。'),
                ('图文联动', ['anti-defensive-writing', 'ian-xiaohei-illustrations'], '先提炼段落主旨，再为最抽象的一段安排手绘配图。', '让画面解释因果关系，避免把整段文字重复一遍。')]
    if scene == '软件插件':
        ux = 'apple-design' if has('苹果|apple|ios|macos') else 'impeccable'
        return [
            ('验证核心操作', ['full-output-enforcement'], '先确认运行平台、所需权限和输入输出，再核对最小功能所需的代码与配置。', '用一条真实任务验证从启动到得到结果的全过程。'),
            ('打磨使用流程', [ux, 'full-output-enforcement'], '梳理主界面、空状态、权限不足和出错后的恢复路径，逐项检查实现。', '让用户在出错时保留已填写的内容，并能直接重试。'),
            ('交付前复核', [ux, 'review'], '准备目标平台的测试环境和代码变更，结合操作体验与代码审查检查边界情况。', '用一份全新配置验证首次使用、升级和停用流程。')
        ]
    if scene == '游戏互动':
        return [
            ('试玩核心规则', ['canvas'], '先确认玩家动作、胜负条件和一局时长，可用交互画布验证一轮玩法。', '让第一轮只出现一个新规则，结束后允许立即重试。'),
            ('打磨操作反馈', ['impeccable', 'full-output-enforcement'], '明确目标平台和开发环境，检查输入、得分、失败与重开的状态切换。', '让同一操作在不同关卡产生可以预测的新结果。'),
            ('网页互动演出', ['gsap-core', 'gsap-performance'], '选择网页实现时，给关键动作编排反馈，在低性能设备上检查流畅度。', '用节奏变化提示难度提升，同时保留减弱动效的选项。')
        ]
    if scene == '学习提升':
        planning = has('计划|进度|复习|备考|考研|错题|打卡')
        if planning:
            first = ('分阶段复习', ['officecli-xlsx'], '根据目标、基础和可用时间安排进度表，记录每次自测的结果。', '把答错和答对但不确定的内容都加入下次复习。')
        else:
            first = ('从一个例子入手', ['officecli-docx'], '根据学习目标和资料，用一个例子讲清核心概念，可整理成学习笔记。', '合上笔记，用自己的话向初学者解释这个例子。')
        if has('系列课|课程设计|做成课|开发课程'):
            extra = ('系列课程', ['ai-teardown'], '针对有来源的材料，规划每节的核心问题、演示和互动练习，先核对制作依赖。', '用一个逐渐变复杂的案例串起各章。')
        else:
            extra = ('互动练习', ['canvas'], '选一个难点设计可反复尝试的练习，按作答过程展示提示和反馈。', '先让学习者预测答案，再解释条件变化如何影响结果。')
        return [
            first,
            ('讲义与自测', ['officecli-docx', 'officecli-xlsx'], '从指定教材提炼知识点和例题，分开整理练习、解析与错题记录。', '为同一个易错点准备一道换场景的题，检验能否迁移。'),
            extra
        ]
    if scene == '开发工具' and has('审查|代码检查|检查代码|review'):
        return [('聚焦审查', ['review'], '确认审查目标，再按修改范围检查问题。', '为发现的问题保留复现条件与验证步骤。')]
    return []


def _words(text):
    words = set()
    for part in re.findall(r'[a-z0-9][a-z0-9_.-]*|[\u3400-\u9fff]+', text.lower()):
        if len(part) < 2:
            continue
        words.add(part)
        if len(part) > 2 and not part.isascii():
            words.update(part[i:i+2] for i in range(len(part)-1))
    return words - set('帮我 需要 我要 可以 生成 想做 做一 一个 一期 一篇 一张 一段 一份 帮助 制作 这个 我的 用于 希望 如何 怎么 选择 推荐 本地 合适 搭配 组合 相关 方案 能否 是否 技能 工具 适合 使用 形式 建议 请求 请给 什么 内容 完成 进行 skill skills guanli-skill'.split())


def _terms(value):
    if isinstance(value, list):
        value = ' '.join(str(t) for t in value)
    return [part for part in re.split(r'[，、,；;。\s]+', str(value or '').lower()) if len(part) >= 2]


def _matched(tokens, text):
    return sum(1 for word in tokens if word in text)


def _history(state, scene, query):
    likes, avoid = [], []
    for pref in state.get('preferences', []):
        if pref.get('scene') in ('', '通用', '全部', scene):
            likes.extend(_terms(pref.get('likes')))
            avoid.extend(_terms(pref.get('avoid')))
    used, reuse = set(), Counter()
    for item in state.get('history', []):
        used.update(item.get('skills', []))
        if item.get('scene') == scene and item.get('rating'):
            rating = str(item['rating'])
            if rating in ('1', '2', '3', '4', '5'):
                for key in item.get('skills', []):
                    reuse[key] += (int(rating) - 3) * 6
    for item in state.get('recipes', []):
        if item.get('scene') == scene or (item.get('name') and item['name'].lower() in query):
            for key in item.get('skills', []):
                reuse[key] += 5
    return likes, avoid, used, reuse


def recommend(rows, prefs, state, query, scene='', limit=10):
    """Return a short, explainable shortlist; private text affects scores, never output."""
    text = query.lower().strip()[:3000]
    inferred = _intent(text)
    scene = scene.strip() or inferred
    purpose = scene if scene in ('科研答辩','学术科研','视频动效','文档办公','界面设计','写作表达','影像设计','开发工具',
                                 '软件插件','游戏互动','学习提升') else inferred
    visual = purpose in ('视频动效', '界面设计', '影像设计', '游戏互动') or bool(re.search('可视化|风格库|配色|机制图|动态图|科研绘图', text))
    tokens = _words(text)
    likes, avoid, used, reuse = _history(state, scene, text)
    routes = _routes(purpose, text, likes) if text else []
    hint = {}
    for index, (_, slugs, _, _) in enumerate(routes):
        for pos, slug in enumerate(slugs):
            hint.setdefault(slug, [76, 39, 30][index] - (25 if index == 0 else 7) * pos)
    groups = defaultdict(list)
    for group in prefs.get('groups', []):
        for uid in group.get('ids', []):
            groups[uid].append(group['name'].lower())
    ranked = []
    suite_counts = Counter(map(suite_id, rows))
    for row in rows:
        uid, slug = row['id'], row['slug']
        if not row.get('valid') or 'guanli-skill' in (slug, row['name']):
            continue
        source = row['source']
        alias = prefs.get('custom', {}).get(uid) or {}
        # New skills do not yet have hand-written cards. Treat their own short
        # description as the primary search field rather than requiring an alias.
        card = row.get('card') or [row['name'], '', row.get('desc', '')[:260], '', '', '']
        title = alias.get('title') or card[0]
        suite = suite_id(row)
        keys = [uid]
        if suite and suite_counts[suite] > 1:
            keys.append(suite)
        tags = [tag.lower() for k in keys for tag in prefs.get('tags', {}).get(k, [])]
        notes = [prefs.get('notes', {}).get(k, '').strip().lower() for k in keys]
        private = tags + [g for k in keys for g in groups[k]]
        name = ' '.join([title, row['name'], slug]).lower()
        primary = ' '.join([name, card[2], card[5], alias.get('c') or card[1]]).lower()
        details = ' '.join([alias.get('detail') or card[3], row.get('desc', '')]).lower()
        # Only count an exact name inside the request at word boundaries for Latin slugs.
        explicit = bool(text and (text == title.lower() or
            re.search(r'(?<![a-z0-9_-])' + re.escape(slug.lower()) + r'(?![a-z0-9_-])', text)))
        tagged = any(len(tag) >= 2 and tag in text or tag == text for tag in private if tag)
        memo = any(text and text in note for note in notes)
        title_hits = _matched(tokens, name)
        keyword_hits = _matched(tokens, primary)
        other_hits = _matched(tokens, details)
        direct = len(text) >= 2 and (text in primary or text in details and len(text) >= 4 and not text.isascii())
        personal_hits = _matched(tokens, ' '.join(private + notes))
        if not (explicit or tagged or memo or direct or slug in hint or title_hits or keyword_hits or
                other_hits >= 2 or personal_hits >= 2):
            continue
        if source == 'plugin' and row.get('plugin') == 'ngs-analysis':
            continue  # Index-only records are not executable recommendations.
        score = (min(title_hits, 4) * 7 + min(keyword_hits, 5) * 5 + min(other_hits, 4) * 2 +
                 min(personal_hits, 3) * 4 + 12 * direct + 180 * explicit + 100 * tagged +
                 82 * memo + hint.get(slug, 0))
        category = alias.get('c') or card[1]
        if purpose == category and purpose != '通用':
            score += 6
        elif category and purpose != '通用' and slug not in hint and not explicit:
            score -= 10
        why = ['按名称匹配' if explicit else '匹配个人标记' if tagged or memo else
               '适合' + purpose if slug in hint else '匹配任务关键词']
        if text and any(k in prefs.get('fav', []) for k in keys):
            score += 6
            why.append('已收藏')
        bonus = sum(reuse[k] for k in keys)
        if bonus:
            score += min(16, max(-40, bonus))
            why.append('参考同场景记录')
        profile = primary + ' ' + ' '.join(tags)
        if any(term in profile for term in likes):
            score += 15
            why.append('符合偏好')
        avoided = any(term in profile and term not in text for term in avoid)
        if avoided and not explicit:
            score -= 60
            why.append('与偏好有冲突')
        if source in ('plugin', 'archive'):
            score -= 8 if source == 'plugin' else 14
        if score < 9 and not (direct and purpose == '通用'):
            continue
        # A common label on a whole suite should surface its main entry, not
        # twenty indistinguishable child candidates. Keep specific matches.
        if suite and slug not in hint and not explicit and not keyword_hits and not other_hits:
            direct_mark = (text in notes[0] or any(tag.lower() in text for tag in prefs.get('tags', {}).get(uid, []))
                           or any(label in text for label in groups[uid]))
            if not direct_mark and slug not in ('sci-skills', 'officecli', 'review', 'silhouette-group-collage'):
                score -= 20
        status = {'plugin': '插件缓存，需确认启用', 'archive': '仅归档，未确认安装'}.get(source, '入口可读，运行依赖待核验')
        candidate = dict(id=uid, title=title, slug=slug, why=' · '.join(why),
                         status=status, entry=row['entry'])
        ranked.append((score, candidate, suite, source, bool(used.intersection(keys)), avoided, explicit))

    ranked.sort(key=lambda r: -r[0])
    candidates, pool = [], {}
    seen = Counter()
    for score, candidate, suite, source, _, avoided, explicit in ranked:
        slug = candidate['slug']
        if source not in ('plugin', 'archive') and (not avoided or explicit):
            pool.setdefault(slug, candidate)
        # Avoid filling the shortlist with siblings; allow named selections.
        if suite and seen[suite] >= (1 if purpose == '通用' and slug not in hint else 2) and not explicit:
            continue
        seen[suite] += 1
        if len(candidates) < max(1, min(int(limit), 50)):
            candidates.append(candidate)

    plans = []
    for index, (name, slugs, steps, idea) in enumerate(routes):
        if any(slug not in pool for slug in slugs):
            continue
        ids = list(dict.fromkeys(pool[slug]['id'] for slug in slugs))
        if any(set(p['skills']) == set(ids) for p in plans):
            continue
        plans.append(dict(name=name, skills=ids, steps=steps, idea=idea, cost=['较低','中等','较高'][index]))
    leader = next(iter(pool.values()), None)
    if leader:
        best = next(rec for rec in ranked if rec[1] == leader)
        if best[0] >= 19 and (not plans or best[-1] and leader['id'] not in plans[0]['skills']):
            if purpose=='视频动效':
                plans.insert(0, dict(name='对照原文选用技能', skills=[leader['id']],
                                     steps='核对定稿中最难讲清的一段，确认这项技能能帮助观众理解哪一步。',
                                     idea='如果画面会分散注意力，就保留原文中的解释。', cost='较低'))
            else:
                plans.insert(0, dict(name='按指定技能试做' if best[-1] else '先验证匹配度', skills=[leader['id']], steps='先核对技能的输入要求与交付格式，再用代表性材料小范围验证。', idea='先保留原始素材，比较修改前后的效果。', cost='较低'))
            plans = plans[:3]
    forgotten = None
    lead = set(plans[0]['skills']) if plans else set()
    visible = {item['id'] for item in candidates}
    for score, item, suite, source, used_before, avoided, explicit in ranked:
        if source not in ('personal', 'shared') or score < 20 or avoided or explicit or used_before:
            continue
        if item['id'] not in visible or item['id'] in lead or item['id'] in prefs.get('recent', []) or suite in prefs.get('recent', []):
            continue
        forgotten = dict(item, why='未见使用记录 · ' + item['why'])
        break
    return dict(scene=scene, visual=visual, candidates=candidates, plans=plans, forgotten=forgotten)
