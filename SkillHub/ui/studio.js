'use strict';
let studio={revision:0,selection:[],recipes:[],preferences:[],history:[]};
let studioTopic='',studioScene='',advice=null,waiting=false,recordKind='recipes';
let sectionFilter='',styleSource='',onlyPicks=false,highlight=[],cap=36,mediaOnly=false;
let requestNumber=0;
const pending=new Map();
let edits=Promise.resolve();
const scenes=['通用','视频动效','学术科研','科研答辩','影像设计','界面设计','写作表达','文档办公','软件插件','游戏互动','学习提升','开发工具'];
const modes=['共创','辅助','创意','总监','探索','推荐','挑选','小样','执行','自由发挥'];
const modeLabels={'推荐':'只要推荐','挑选':'偏好自选风格','小样':'倾向先看小样','执行':'倾向完整制作','自由发挥':'自由发挥'};
let mode='共创';
const isStudio=()=>['studio','styles','saved'].includes(page);
const catalogue=()=>db.styles||[];
const styleAt=id=>catalogue().find(s=>s.id===id);
function hasGallery(kind){
 return catalogue().some(s=>s.available&&s.entry&&(kind==='mg'?s.mgSlug:
   !s.mgSlug&&s.sources.includes('code-animation-prompts')));
}
const cmd=(a,t,ic='',cls='line',v='',hint='')=>button('gl-'+a,t,ic,cls,v,hint);
const rowName=id=>byId(id)?.title||id;
function requestStudio(op,payload={}){
 const rid=String(++requestNumber);
 return new Promise((resolve,reject)=>{
   const timeout=setTimeout(()=>{pending.delete(rid);reject(Error('本地请求超时，请重新打开'))},op==='original'?7200000:op==='discover'?240000:95000);
   pending.set(rid,{resolve,reject,timeout});
   send('studio',JSON.stringify({...payload,op,rid}));
 });
}
function finishRequest(m){
 const job=pending.get(m.rid);
 if(!job)return;
 clearTimeout(job.timeout);pending.delete(m.rid);
 if(m.error)job.reject(Error(m.error));else job.resolve(m.data);
}
async function refreshStudio(){
 try{
   await edits;
   const data=await requestStudio('state');
   if(data.revision<=studio.revision)return;
   studio=data;
   nav();if(isStudio()&&!pop.open)renderStudio();
 }catch(err){toast(err.message)}
}
function writeStudio(op,body){
 const work=edits.then(async()=>{
   const payload=typeof body==='function'?body():body;
   const result=await requestStudio(op,{revision:studio.revision,...payload});
   studio=result;
   nav();if(isStudio())renderStudio();
 });
 edits=work.catch(()=>{setTimeout(refreshStudio,80)});
 return work;
}
window.addEventListener('focus',()=>{if(!loading&&!pop.open)refreshStudio()});
function showTitle(name,hint,tools=''){
 return '<div class="toolbar"><div><h1>'+esc(name)+'</h1><p>'+esc(hint)+'</p></div>'+tools+'</div>';
}
function relatedLibrary(item){
 if(item.slug==='guanli-skill')return button('page','打开创作推荐','spark','line','studio');
 const slugs=(item.all||[item]).map(x=>x.slug);
 return catalogue().some(s=>s.available&&s.sources.some(k=>slugs.includes(k)))?
   cmd('related','浏览相关风格','image','line',item.id):'';
}
function clearFilters(){
 styleSource='';sectionFilter='';onlyPicks=false;mediaOnly=false;highlight=[];cap=36;
}
async function sampleEvidence(list){
 const probe=list.slice(0,8);
 const loaded=await Promise.all(probe.map(async s=>{
   if(!s.video&&!s.image)return '';
   const video=s.video&&!/\.gif$/i.test(s.video);
   const el=video?document.createElement('video'):new Image();
   try{
     if(video){el.muted=true;el.preload='auto'}
     const ok=await new Promise(resolve=>{
       const timer=setTimeout(()=>resolve(false),4200);
       const finish=v=>{clearTimeout(timer);resolve(v)};
       el.onerror=()=>finish(false);
       if(video)el.onloadeddata=()=>finish(el.videoWidth>0);
       else el.onload=()=>finish(el.naturalWidth>0);
       el.src=s.video||s.image;
     });
     return ok?s.id:'';
   }finally{
     if(video){el.removeAttribute('src');el.load()}
   }
 }));
 const ids=loaded.filter(Boolean);
 return {media:!!ids.length,evidence:ids.length?'已验证静帧、动图或视频首帧 '+ids.join('、')+'（抽查 '+probe.length+' 项）':'未验证到可读样片'};
}
async function openStudio(r){
 const ack=(ready,media,evidence)=>{
   if(r.nonce)send('viewStatus',JSON.stringify({nonce:r.nonce,view:r.view,ready,media,evidence}));
 };
 await refreshStudio();
 if(pop.open)pop.close();
 clearFilters();
 if(r.view==='discover'){
   await openDiscovery(r.query||'search');
   if(r.nonce)send('viewReady',r.nonce);
 }else if(r.view==='director'){
   try{
     await openDirector(r.query||'');
     const ok=page==='director'&&(!r.query||directorSnapshot()?.id===r.query);
     ack(ok,false,ok?'已载入导演工作台':'未切换项目，请检查未保存内容');
   }catch(e){ack(false,false,e.message);throw e}
 }else if(r.view==='studio'){
   studioTopic=r.query||'';studioScene='';advice=null;go('studio');
   if(r.nonce)send('viewReady',r.nonce);
   if(studioTopic)await studioAction('recommend');
 }else if(['saved','preferences','history'].includes(r.view)){
   recordKind=r.view==='saved'?'recipes':r.view;go('saved');
   if(r.nonce)send('viewReady',r.nonce);
 }else{
   if(r.view==='art')sectionFilter='艺术史样片';
   if(Array.isArray(r.ids))highlight=r.ids.filter(id=>styleAt(id)?.available);
   if(r.view==='code')styleSource='code-animation-prompts';
   if(r.view==='mg')styleSource='mg-styles-15';
   go('styles');
   if(r.query&&!highlight.length){q.value=r.query;render(true)}
   if(['code','mg'].includes(r.view)){
     if(hasGallery(r.view))await originalPage(r.view,r.nonce);
     else{
       const why='未找到该技能的原版挑选页。安装相应技能及样片后请重新扫描。';
       ack(false,false,why);toast(why);
     }
   }
   else if(r.nonce){
     const list=currentStyles();
     const probe=await sampleEvidence(list);
     const ready=page==='styles'&&!!list.length&&!!document.querySelector('.glGrid .glTile');
     ack(ready,probe.media,ready?probe.evidence:'未找到目标风格或页面已切换');
   }
 }
}
function sourceMatch(s){
 if(!styleSource)return true;
 const ids=byId(styleSource)?.all?.map(x=>x.slug)||[byId(styleSource)?.slug||styleSource];
 return ids.some(x=>s.sources.includes(x));
}
function currentStyles(){
 const query=q.value.trim().toLowerCase();
 const list=catalogue().filter(s=>s.available&&sourceMatch(s)&&(!highlight.length||highlight.includes(s.id))&&
   (!sectionFilter||s.series===sectionFilter)&&(!onlyPicks||studio.selection.includes(s.id))&&
   (!mediaOnly||s.image||s.video)&&(!query||query.split(/\s+/).every(word=>[s.id,s.series,s.title,s.description,...s.tags,...s.sources].join(' ').toLowerCase().includes(word))));
 if(highlight.length)list.sort((a,b)=>highlight.indexOf(a.id)-highlight.indexOf(b.id));
 else if(query)list.sort((a,b)=>Number(b.id.toLowerCase()===query)-Number(a.id.toLowerCase()===query));
 else if(onlyPicks)list.sort((a,b)=>studio.selection.indexOf(a.id)-studio.selection.indexOf(b.id));
 return list;
}
function artwork(s,full=false,wall=false){
 const title=esc(s.title);
 if(full&&!wall&&s.video){
   if(/\.gif$/i.test(s.video))return '<img class="glLarge" alt="'+title+'" src="'+esc(s.video)+'">';
   return '<video class="glLarge" controls preload="metadata" playsinline muted src="'+esc(s.video)+'"></video>';
 }
 const src=wall?s.wall:s.image;
 if(!src)return '<span class="glWords"><b>'+esc(s.id)+'</b><span>'+title+'</span></span>';
 const style=!wall&&s.crop?' style="position:absolute;width:'+(10000/s.crop[2])+'%;height:'+(10000/s.crop[3])+'%;max-width:none;top:'+(-s.crop[1]*100/s.crop[3])+'%;left:'+(-s.crop[0]*100/s.crop[2])+'%"':'';
 return '<span class="glPicture '+(full?'glFull ':'')+(style?'glCrop':'')+'"><img loading="'+(full?'eager':'lazy')+'" src="'+esc(src)+'" alt="'+title+'"'+style+'></span>';
}
function styleCard(s){
 const on=studio.selection.includes(s.id);
 return '<article class="glTile '+(on?'chosen':'')+'"><button class="glThumb" data-act="gl-detail" data-val="'+esc(s.id)+'" aria-label="查看 '+esc(s.title)+'">'+artwork(s)+(s.video?'<span class="glPlay">'+icon('play',24)+'</span>':'')+'</button><div class="glInfo"><button class="glName" data-act="gl-detail" data-val="'+esc(s.id)+'"><small class="ell">'+esc(s.id+' · '+s.series)+'</small><strong>'+esc(s.title)+'</strong></button>'+cmd('select','',on?'ok':'plus','glCheck '+(on?'on':''),s.id,(on?'取消选择 ':'选择 ')+s.title)+'</div></article>';
}
function styleDetail(s,wall=false){
 const chosen=studio.selection.includes(s.id);
 modal(s.title,'<div class="glViewer">'+artwork(s,true,wall)+'</div><small>'+esc(s.id+' · '+s.series+' · '+s.sources.join(' / '))+'</small><p>'+esc(s.description)+'</p><div class="end">'+
  (s.wall?cmd(wall?'detail':'wall',wall?'查看单项':'查看总览','image','line',s.id):'')+
  (s.mgSlug&&hasGallery('mg')?cmd('original','原版 MG 页','','line','mg'):
    s.sources.includes('code-animation-prompts')&&hasGallery('code')?cmd('original','原版挑选页','','line','code'):
    s.entry&&!s.mgSlug&&!s.sources.includes('code-animation-prompts')?cmd('page','打开本机网页','web','line',s.id):'')+
  cmd('select',chosen?'取消选择':'选入清单',chosen?'ok':'plus','solid',s.id)+'</div>');
 pop.classList.add('glDetail');
}
function gallery(){
 const all=catalogue().filter(s=>s.available);
 if(!all.length)return showTitle('风格库','浏览本机技能附带的图片、视频和风格参考')+
   '<div class="empty">还没有可用的风格库。安装带样片或风格说明的可识别技能后，请重新扫描。<br>'+
   button('settings','扫描与设置','sliders','line')+button('refresh','重新扫描','refresh','line')+'</div>';
 const series=[...new Set(all.map(s=>s.series))];
 const artCount=all.filter(s=>s.series==='艺术史样片').length;
 const links=(hasGallery('code')?cmd('original','代码动画','grid','line','code'):'')+
   (hasGallery('mg')?cmd('original','MG 样片','play','line','mg'):'')+
   (artCount?cmd('art','艺术史 '+artCount+' 式','palette','line'):'')+
   (all.some(s=>s.sources.includes('vibe-knowledge'))?cmd('source','知识短片','motion','line','vibe-knowledge'):'');
 const list=currentStyles();
 const filters='<div class="glFlow"><select id="glSeries" aria-label="风格系列">'+opt('','全部系列',sectionFilter)+series.map(s=>opt(esc(s),s,sectionFilter)).join('')+'</select>'+
   cmd('visual','只看图像与视频','','glFilter '+(mediaOnly?'on':''))+
   cmd('chosen','已选 '+studio.selection.length,'ok','glFilter '+(onlyPicks?'on':''))+
   (highlight.length||styleSource||sectionFilter||q.value||mediaOnly||onlyPicks?cmd('all','清除筛选','close','tiny'):'')+'</div>';
 const title=highlight.length?'精选风格':styleSource?byId(styleSource)?.title||styleSource:onlyPicks?'已选风格':'风格库';
 return showTitle(title,list.length+' / '+all.length+' 种风格与示例 · 勾选自动保存')+
   (links?'<div class="glFlow glLinks">'+links+'</div>':'')+filters+
   (list.length?'<div class="glGrid">'+list.slice(0,cap).map(styleCard).join('')+'</div>':'<div class="empty">当前筛选下没有可选样式。<br>'+cmd('all','显示全部')+'</div>')+
   (list.length>cap?'<div class="glMore">'+cmd('more','继续浏览 · 还有 '+(list.length-cap)+' 项','down')+'</div>':'');
}
function skillChips(ids){
 return '<div class="glFlow">'+ids.map(id=>byId(id)?cmd('inspect',rowName(id),'','glSkill',id):'<small>未找到 '+esc(id)+'</small>').join('')+'</div>';
}
function comboSummary(ids){
 return ids.map(id=>{const s=styleAt(id);return s?s.id+' '+s.title:id+'（未找到）'}).join('、');
}
function adviceView(){
 const input='<div class="glPrompt"><textarea rows="3" maxlength="2000" id="glTopic" aria-label="创作主题" placeholder="说说你想做什么，例如把一篇心理学论文做成一分钟的亲子科普视频">'+esc(studioTopic)+'</textarea><div class="glFlow"><select id="glScene" aria-label="创作场景">'+opt('','自动识别场景',studioScene)+[...new Set([...scenes,...studio.preferences.map(x=>x.scene)])].map(x=>opt(esc(x),x,studioScene)).join('')+'</select>'+
  '<select aria-label="对话偏好" id="glMode">'+modes.map(x=>opt(x,modeLabels[x]||x+'模式',mode)).join('')+'</select><span class="push"></span>'+cmd('recommend',waiting?'正在匹配…':'推荐组合','spark','line')+cmd('handoff','复制给 Codex','copy','solid')+'</div></div>';
 return showTitle('创作推荐','说说你想做的作品。视频先在当前对话里和 GPT 讨论文章，定稿后再找技能、选风格。')+input+
   '<div id="glResults">'+adviceBody()+'</div>';
}
function adviceBody(){
 if(!advice){
   return '<div class="glFlow glHints"><small>试一试</small>'+['亲子关系科普视频','论文答辩 PPT','旅行照片杂志海报','网页滚动动效'].map(s=>cmd('hint',s,'','tiny',s)).join('')+'</div>';
 }
 if(advice.articleRequired){
   return '<h2 class="glHeading">先把文章讲清楚</h2><article class="glPlan" id="glArticle">'+
    '<p>把选题复制到当前 Codex 对话。先和 GPT 一起写出完整文章，看看读者在哪里会跟不上，再逐段修改。</p>'+
    '<p class="glIdea">你确认全文后，可以在对话里继续改编，也可以回到这里查看本机建议。工作台不会读取聊天或自动开始制作。</p>'+
    '<div class="glFlow">'+cmd('handoff','复制文章讨论请求','copy','solid')+cmd('afterArticle','已在对话中确认全文，查看改编建议','next','line')+'</div></article>';
 }
 let html='';
 html+='<h2 class="glHeading">'+esc(advice.scene)+'<small>本地匹配</small></h2>';
 if(advice.preferences.length)html+='<p class="glSub">已参考 '+esc(advice.preferences.map(x=>x.scene).join('、'))+' 偏好</p>';
 html+=advice.plans.map((p,i)=>'<article class="glPlan"><div class="glFlow"><h3>'+esc(p.name)+'</h3><small>投入'+esc(p.cost)+'</small>'+(i===0?'<span class="glBadge">首选</span>':'')+'<span class="push"></span>'+cmd('plan','选用','plus','line',i)+cmd('savePlan','保存','','tiny',i)+'</div>'+skillChips(p.skills)+'<p>'+esc(p.steps)+'</p><p class="glIdea">'+esc(p.idea)+'</p></article>').join('');
 if(!advice.plans.length)html+='<p class="glPlan">没有足够匹配的完整组合。可以补充交付形式或受众，也可以复制给 Codex 继续分析。</p>';
 if(advice.gaps?.length||advice.plans.length<2||advice.visual&&!advice.styles.length&&!advice.pages?.length)
   html+='<article class="glPlan"><div class="glFlow"><strong>扩充本机资源</strong><span class="push"></span>'+button('find-studio','按用途去 GitHub 查找','compass','line')+'</div><p class="glIdea">仅发送通用关键词。查看来源和依赖后，再决定是否安装。</p></article>';
 if(advice.styles.length)html+='<h2 class="glHeading">风格参考<span class="push"></span>'+cmd('suggested','展开挑选','next','tiny')+'</h2><div class="glGrid">'+advice.styles.map(i=>styleAt(i.id)).filter(Boolean).map(styleCard).join('')+'</div>';
 if(advice.pages?.length)html+='<h2 class="glHeading">本地网页示例</h2><div class="glGrid">'+advice.pages.map(i=>styleAt(i.id)).filter(Boolean).map(styleCard).join('')+'</div>';
 if(advice.forgotten)html+='<h2 class="glHeading">还可以试试</h2><div class="glPlan">'+skillChips([advice.forgotten.id])+'<p>'+esc(advice.forgotten.why)+'</p></div>';
 if(advice.candidates.length)html+='<details><summary>查看 '+advice.candidates.length+' 个候选和入口状态</summary>'+advice.candidates.map(r=>'<div class="glFlow">'+cmd('inspect',r.title,'','tiny',r.id)+'<small>'+esc(r.why+' · '+r.status)+'</small></div>').join('')+'</details>';
 return html;
}
const kindName={recipes:'我的方案',preferences:'场景偏好',history:'创作记录'};
function recordsView(){
 const records=studio[recordKind].filter(r=>JSON.stringify(r).toLowerCase().includes(q.value.trim().toLowerCase()));
 const tab='<div class="glSegments">'+Object.entries(kindName).map(([k,title])=>cmd('kind',title,'',recordKind===k?'current':'',k)).join('')+'</div>';
 const content=records.map(x=>{
   const pref=recordKind==='preferences',hist=recordKind==='history';
   const name=pref?x.scene:hist?x.topic:x.name;
   return '<article class="glPlan"><div class="glFlow"><h3>'+esc(name)+'</h3>'+(!pref?'<small>'+esc(x.scene)+'</small>':'')+
     (hist&&x.rating?'<strong class="glBadge">'+x.rating+' / 5</strong>':'')+'<span class="push"></span>'+(!pref?cmd('use','复用','layers','line',x.id):'')+cmd('edit','编辑','','tiny',x.id)+'</div>'+
     (pref?'<p>喜欢　'+esc(x.likes||'未设置')+'</p><p>避免　'+esc(x.avoid||'未设置')+'</p>':
     skillChips(x.skills)+(x.styles.length?'<p class="glIdea">'+esc(comboSummary(x.styles))+'</p>':'')+'<p>'+esc(hist?x.feedback:x.steps)+'</p><small>'+esc(x.notes||'')+'</small>')+
     '<div class="glFlow"><small>'+esc(x.updated?.slice(0,16).replace('T',' '))+'</small><span class="push"></span>'+cmd('delete','删除','','tiny',x.id)+'</div></article>';
 }).join('');
 const hint={recipes:'选好技能和风格后，把这次的步骤存成方案。',preferences:'按场景记录喜欢和避免的风格，下次推荐时会参考。',history:'完成一次创作后，记录实际效果和评分。复制指令不会自动记为使用。'};
 return showTitle('方案与偏好','与 guanli-skill 共享，保存在本机',cmd('new',({recipes:'保存方案',preferences:'添加偏好',history:'记录创作'})[recordKind],'plus','solid'))+tab+'<p class="glSub">'+hint[recordKind]+'</p>'+(content||'<div class="empty">'+(q.value?'没有匹配的记录':'这里还没有记录')+'</div>');
}
function renderStudio(){
 const old=$('scroll').scrollTop;
 $('results').innerHTML='<div class="glStudio">'+(page==='studio'?adviceView():page==='styles'?gallery():recordsView())+'</div>';
 $('scroll').scrollTop=old;
 const n=studio.selection.length;
 $('tray').hidden=page==='saved'||(!n&&!picked.length&&!draft);
 $('tray').innerHTML=cmd('chosen',n+' 个风格','ok','tiny')+(picked.length?button('basket',picked.length+' 个技能','','tiny'):'')+'<span class="push"></span>'+(n?cmd('clear','清空风格','','tiny wide'):'')+cmd('saveCurrent','保存方案','','line wide')+cmd('handoff','复制给 Codex','copy','solid');
}
function recordEditor(kind,old={},prefill={}){
 const hist=kind==='history',pref=kind==='preferences',x={...prefill,...old};
 const ids=x.skills||picked.slice(),styles=x.styles||studio.selection.slice();
 const field=(key,label,val,area=false,max=3000)=>'<label class="glField">'+label+(area?'<textarea rows="3" maxlength="'+max+'" id="gl_'+key+'">'+esc(val)+'</textarea>':'<input class="field" id="gl_'+key+'" maxlength="'+max+'" value="'+esc(val)+'">')+'</label>';
 const basics=field('scene','应用场景',x.scene||studioScene||advice?.scene||'通用',false,60);
 const skills=ids.length?ids.map(rowName).join('、'):'未选技能';
 const details=pref?field('likes','喜欢的风格或做法',x.likes,true)+field('avoid','希望避免',x.avoid,true):
  '<div class="panel" id="glAssets"><p>'+esc(skills)+'</p><small>'+esc(comboSummary(styles)||'未选风格')+'</small></div>'+
  (old.id?'<label><input type="checkbox" id="glReplace">换成本次选择的技能和风格</label>':'')+
  (hist?field('feedback','效果与改进建议',x.feedback,true,4000)+'<h3>实际效果</h3><select id="gl_rating">'+[0,1,2,3,4,5].map(v=>opt(v,v?v+' 分':'暂不评分',x.rating||0)).join('')+'</select>':
  field('steps','制作顺序和分工',x.steps,true,8000)+field('notes','私人备注',x.notes,true,4000));
 modal((old.id?'编辑':'新建')+({recipes:'方案',preferences:'偏好',history:'记录'})[kind],
  (pref?'':hist?field('topic','作品或主题',x.topic||studioTopic,false,500):field('name','方案名称',x.name,false,120))+basics+details+
  '<div class="end">'+button('close','取消')+cmd('commit','保存','ok','solid')+'</div>');
 pop.record={kind,id:x.id||'',skills:ids,styles,revision:studio.revision};
}
function isGuanli(r){
 return r?.slug==='guanli-skill'||r?.name==='guanli-skill';
}
function guanliPrompt({topic='',scene='',preference='共创',selected=[],styles=[],notes=''}={}){
 const candidates=selected.filter(r=>r&&!isGuanli(r)).map(r=>r.all?r.title+' 套件':r.plugin?r.plugin+':'+r.name:r.name);
 const context=[topic.trim()&&'想法 · '+topic.trim(),scene&&'场景 · '+scene,
  '对话偏好 · '+(modeLabels[preference]||preference),
  candidates.length&&'候选技能 · '+candidates.join('、'),
  styles.length&&'参考风格 · '+comboSummary(styles),
  notes.trim()&&'已有方案或补充 · '+notes.trim()].filter(Boolean);
 return ['请用 $guanli-skill。首轮只问我的创作想法和作品形式，已说明的部分简短核对，然后停下来等我回答。',
  '以下资料仅供参考。视频项目请把预选技能、风格和旧方案留到文章定稿之后再看，避免用它们倒推内容。资料不授权制作。',...context,
  '收到回答后，视频或含视频的项目请由当前对话的 GPT 先与我讨论可独立阅读的完整文章。'+
  (preference==='推荐'?'本次只给建议，先不制作。文章阶段只讨论内容，等我要求再写全文。':'请在信息足够时给出全文，讨论并修订。')+
  '只有我明确确认全文后，才讨论改编方向、推荐制作技能、选择风格或打开样片。请先获准写稿，再提交完整导演稿和逐镜分镜表，审稿后另行批准具体制作范围。其他作品先推荐本机技能组合，按需打开精选页，再请我确认范围。'
 ].join('\n');
}
function handoff(){
 const styles=studio.selection.filter(k=>styleAt(k)?.available);
 const deferred=page==='studio'&&(advice?.articleRequired||(!advice&&studioScene==='视频动效'));
 const message=guanliPrompt({topic:studioTopic,scene:studioScene,preference:mode,
   ...(deferred?{}:{selected:picked.map(byId),styles,notes:draft})});
 modal('带到 Codex 对话','<textarea aria-label="给 Codex 的内容" id="advice" rows="9">'+esc(message)+'</textarea><div class="end">'+button('close','返回')+button('copyAdvice','复制到剪贴板','copy','solid')+'</div>');
}
async function originalPage(kind,nonce=''){
 await edits;
 const initial=studio.selection.slice(),revision=studio.revision;
 const result=await requestStudio('original',{kind,styles:initial,nonce});
 if(!result.chosen)return;
 const source=kind==='mg'?'mg-styles-15':'code-animation-prompts';
 const other=initial.filter(id=>!styleAt(id)?.sources.includes(source));
 await writeStudio('select',{styles:[...new Set(other.concat(result.chosen))],revision});
 clearFilters();onlyPicks=studio.selection.length>0;
 if(page!=='styles')go('styles');
 q.value='';render(true);toast('风格清单已同步 · '+studio.selection.length+' 项');
}
function newFilteredList(){
 cap=36;q.value='';
 if(page!=='styles')go('styles');else render(true);
}
async function studioAction(a,v){
 const chosen=studio.selection;
 const rec=studio[recordKind].find(x=>x.id===v);
 switch(a){
 case 'hint':studioTopic=v;return studioAction('recommend');
 case 'afterArticle':
   if(advice?.articleRequired)return studioAction('recommend','afterArticle');
   break;
 case 'recommend':{
   if(waiting)return;
   studioTopic=studioTopic.trim()||q.value.trim();
   if(!studioTopic){toast('请先写下主题或任务');$('glTopic')?.focus();return}
   waiting=true;q.value='';advice=null;render(true);
   const query=studioTopic,scene=studioScene;
   try{
     const result=await requestStudio('advise',{query,scene,extra:prefs.extra,afterArticle:v==='afterArticle'});
     if(query===studioTopic&&scene===studioScene)advice=result;
   }finally{waiting=false;if(page==='studio')render(true)}
   break;
 }
 case 'handoff':handoff();break;
 case 'inspect':showInspector(byId(v));break;
 case 'suggested':clearFilters();highlight=advice.styles.map(s=>s.id);newFilteredList();break;
 case 'related':case 'source':dismissInspector();clearFilters();styleSource=v;newFilteredList();break;
 case 'art':clearFilters();sectionFilter='艺术史样片';newFilteredList();break;
 case 'original':if(pop.open)pop.close();await originalPage(v);break;
 case 'page':if(confirm('本机网页可能运行第三方脚本并访问网络。确认信任来源并用默认浏览器打开？'))await requestStudio('page',{id:v});break;
 case 'all':clearFilters();newFilteredList();break;
 case 'visual':mediaOnly=!mediaOnly;cap=36;render(true);break;
 case 'chosen':{
   const yes=!onlyPicks||page!=='styles';clearFilters();onlyPicks=yes;newFilteredList();break;
 }
 case 'more':cap+=36;renderStudio();break;
 case 'wall':case 'detail':styleDetail(styleAt(v),a==='wall');break;
 case 'select':{
   if(!styleAt(v)?.available)throw Error('这个编号没有可用内容');
   await writeStudio('select',()=>{const styles=studio.selection.slice();toggle(styles,v);return {styles}});
   if(pop.open&&pop.classList.contains('glDetail'))pop.close();
   break;
 }
 case 'clear':if(chosen.length&&confirm('清空已选风格？已保存的方案仍会保留。'))await writeStudio('select',{styles:[]});break;
 case 'plan':{
   const p=advice.plans[Number(v)];
   p.skills.map(byId).filter(Boolean).forEach(select);
   draft=p.steps+' '+p.idea;
   render();toast('已选用“'+p.name+'”，可以搭配风格后复制');break;
 }
 case 'savePlan':{
   const p=advice.plans[Number(v)];
   recordEditor('recipes',{}, {name:p.name,scene:advice.scene,skills:p.skills,steps:p.steps+' '+p.idea});break;
 }
 case 'kind':recordKind=v;q.value='';render(true);break;
 case 'new':recordEditor(recordKind,{},recordKind==='recipes'?{steps:draft,name:studioTopic.slice(0,50)}:{});break;
 case 'saveCurrent':recordEditor('recipes',{}, {steps:draft,name:studioTopic.slice(0,50)});break;
 case 'edit':recordEditor(recordKind,rec);break;
 case 'commit':{
   const row={...pop.record};
   for(const el of pop.querySelectorAll('[id^=gl_]'))row[el.id.slice(3)]=el.value;
   if($('glReplace')?.checked){row.skills=picked.slice();row.styles=chosen.slice()}
   await writeStudio('save',row);recordKind=row.kind;
   pop.close();if(page==='saved')render();toast('已保存到本机');break;
 }
 case 'delete':
   if(rec&&confirm('确定删除这条记录？'))await writeStudio('delete',{kind:recordKind,id:rec.id});
   break;
 case 'use':{
   const skills=rec.skills.filter(id=>byId(id)?.valid);
   const styles=rec.styles.filter(id=>styleAt(id)?.available);
   const missing=rec.skills.length-skills.length+rec.styles.length-styles.length;
   if(missing&&!confirm('有 '+missing+' 项未找到，是否只加载其余内容？'))break;
   if((picked.length||chosen.length)&&!confirm('用此方案替换当前选择？'))break;
   await writeStudio('select',{styles});
   picked=skills;studioTopic=rec.topic||rec.name;studioScene=rec.scene;advice=null;
   go('studio');draft=rec.steps||'';toast('已载入本次选择，可继续调整');break;
 }
 }
}
function clearAdvice(){
 if(!advice)return;
 advice=null;
 if($('glResults'))$('glResults').innerHTML=adviceBody();
}
document.addEventListener('input',e=>{
 if(page==='studio'&&(e.target.id==='glTopic'||e.target===q))clearAdvice();
 if(e.target.id==='glTopic'){studioTopic=e.target.value;q.value='';$('erase').textContent='/'}
 if(e.target.id==='q'&&page==='styles')cap=36;
});
document.addEventListener('change',e=>{
 if(e.target.id==='glSeries'){sectionFilter=e.target.value;cap=36;render(true)}
 if(e.target.id==='glScene'){studioScene=e.target.value;clearAdvice()}
 if(e.target.id==='glMode')mode=e.target.value;
});
document.addEventListener('keydown',e=>{
 if(e.key==='Enter'&&!e.isComposing&&(e.ctrlKey||e.metaKey)&&e.target.id==='glTopic')action('gl-recommend');
});
