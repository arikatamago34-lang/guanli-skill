'use strict';

// Group by the installed plugin or resolved repository, never by a partial skill name.
const repoLabels = new Map([
  ['sci-skills', ['SCI-Skills', '从研究选题到论文发表的全程协作', 'book']],
  ['paper-workbench', ['论文工作台', '组织长篇科研稿件的写作与修订', 'pen']],
  ['officecli', ['OfficeCLI', '制作与编辑 Office 文档、表格和演示', 'doc']],
  ['gsap-skills', ['GSAP', '为网页设计流畅的动画与交互', 'play']],
  ['taste-skill', ['Taste Skill', '规划品牌视觉与网站界面的设计风格', 'web']],
  ['style-shelf', ['Style Shelf', '用不同艺术风格创作海报与插画', 'image']],
  ['silhouette-group-collage', ['剪影合影', '用同一张合照制作剪影与实景拼贴', 'image']],
  ['vibe-knowledge', ['Vibe Knowledge', '把知识与教程制作成讲解视频', 'film']]
]);
const pluginLabels = new Map([
  ['remotion', ['Remotion', '用 React 制作、预览与渲染视频', 'film']],
  ['scispace', ['SciSpace', '查阅学术文献并梳理研究证据', 'book']],
  ['github', ['GitHub', '管理代码仓库和协作开发流程', 'code']],
  ['ngs-analysis', ['NGS Analysis', '浏览测序数据分析的专业工具', 'book']],
  ['google-calendar', ['Google 日历', '协调会议时间与个人日程安排', 'bolt']],
  ['slack', ['Slack', '梳理团队消息并准备沟通内容', 'bolt']],
  ['canva', ['Canva', '设计品牌素材与社交媒体内容', 'image']],
  ['google-drive', ['Google 云端硬盘', '整理云端文件与协作编辑资料', 'doc']],
  ['openai-developers', ['OpenAI 开发工具', '构建和维护基于 OpenAI 的应用', 'code']],
  ['openai-templates', ['办公模板', '套用现有版式制作各类办公材料', 'layers']],
  ['pages', ['Pages', '在共享空间编写和维护团队资料', 'doc']],
  ['sites', ['Sites', '搭建网站或基于现有站点再创作', 'web']],
  ['work-pets', ['桌面宠物', '创建与管理个性化桌面伙伴', 'spark']],
  ['zoom', ['Zoom', '管理线上会议与团队协作事务', 'film']],
  ['spreadsheets', ['电子表格', '处理表格文件和已打开的工作簿', 'grid']]
]);

function familyCandidate(row) {
  const plugin = row.plugin;
  if (plugin) {
    const label = /^app-[a-f0-9]+$/i.test(plugin)&&/\bscispace\b/i.test(row.desc||'')?'scispace':plugin;
    const [title, summary, icon] = pluginLabels.get(label) ||
      [plugin, '查看此插件提供的技能', 'layers'];
    return {key: 'plugin/' + plugin, title, summary, icon};
  }
  // The shared folder also contains unrelated tools. Only the review dispatcher
  // explicitly references these two child skills.
  if (row.source === 'shared' && ['review', 'review-bugbot', 'review-security'].includes(row.slug)) {
    return {key: 'shared/review', title: '代码审查', summary: '检查代码修改中的缺陷与安全问题', icon: 'code'};
  }
  // A custom CODEX_HOME can have any name. Its own /skills is not a suite.
  if (row.source==='personal'&&row.target&&row.entry&&
      row.target.toLowerCase()===row.entry.toLowerCase())return null;
  const path = (row.target || '').replaceAll('\\', '/').split('/');
  if (path.length < 4 || path.pop().toLowerCase() !== 'skill.md') return null;
  path.pop(); // The skill's own directory, which may differ from the junction name.
  const container = path.at(-1).toLowerCase();
  if (['skills', 'bundled-skills', 'skill'].includes(container)) {
    path.pop();
    if (!path.length || path.at(-1).startsWith('.')) return null;
  } else if (container !== 'silhouette-group-collage') {
    return null;
  }
  const repo = path.at(-1);
  const [title, summary, icon] = repoLabels.get(repo.toLowerCase()) ||
    [repo, '浏览同一项目中的技能', 'layers'];
  return {key: 'repo/' + path.join('/').toLowerCase(), title, summary, icon};
}

// Build on the unfiltered snapshot. A one-hit search should still open its parent.
let familyIndex = new Map();
function indexFamilies(items) {
  const counts = new Map();
  const pairs = items.map(row => [row.id, familyCandidate(row)]);
  for (const [, family] of pairs) {
    if (family) counts.set(family.key, (counts.get(family.key) || 0) + 1);
  }
  familyIndex = new Map(pairs.filter(([, family]) => family && counts.get(family.key) > 1));
}
function familyOf(row) {
  return familyIndex.get(row.id) || null;
}

// Presentation order for the navigator and its specialists. New skills fall
// through to the final section until their purpose is known.
const scienceStages = [
  ['项目导航', ['sci-skills']],
  ['文献与研究数据', ['literature-search','paper-deep-reading','web-data-acquisition','statistical-reporting']],
  ['写作与图表', ['manuscript-writing','scientific-figures','academic-polishing','aigc-authorial-rewriting','data-availability']],
  ['投稿与汇报', ['journal-recommendation','presubmission-review','reviewer-response','paper-presentation']]
].map(([label, names])=>[label,names.map(n=>n==='sci-skills'?n:'sci-skills-'+n)]);
