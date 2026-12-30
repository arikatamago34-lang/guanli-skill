'use strict';
// Drafts stay in this window. The shared library is written only by Save / Restore.
const directorUI = (()=>{
 let projects=null, loadingList=null, listError='', pendingSave=false;
 let board=null, historical=null, dirty=false, position=0, tab='article', materialPage=0, filter='', suggested=null, finding=false, serial=0;
 const current=()=>historical||board;
 const shot=()=>current()?.shots[position];
 const pad=n=>String(n).padStart(2,'0');
 const stamp=n=>{
   const ms=Math.round(n*1000), sec=Math.floor(ms/1000);
   return (sec>=3600?pad(Math.floor(sec/3600))+':':'')+pad(Math.floor(sec/60)%60)+':'+pad(sec%60)+(ms%1000?'.'+String(ms%1000).padStart(3,'0').replace(/0+$/,''):'');
 };
 const uid=()=>crypto.randomUUID().replaceAll('-','').slice(0,16);
 const freshShot=()=>({id:uid(),title:'',duration:5,styles:[],purpose:'',source:'',visual:'',camera:'',voice:'',subtitle:'',sound:'',transition:'',materials:'',skill:'',notes:''});
 const freshBoard=()=>({id:'',version:0,title:'',article:'',thesis:'',discussion:'',brief:'',script:'',dialogue:'',captions:'',art:'',sound:'',review:'',notes:'',skills:[],shots:[]});
 const hasArticle=p=>[p?.article,p?.thesis,p?.discussion].some(value=>value?.trim());
 const initialTab=p=>!p||hasArticle(p)||!p.shots.length?'article':'shots';
 const articleCount=text=>[...(text||'').replace(/\s/g,'')].length.toLocaleString('zh-CN')+' 字';
 const btn=(a,label,symbol='',cls='',v='',disabled=false,hint='')=>`<button type="button" data-d-act="${a}" data-d-val="${esc(v)}" class="${cls}" title="${esc(hint||label)}" aria-label="${esc(hint||label)}" ${disabled?'disabled':''}>${symbol?icon(symbol,16):''}${esc(label)}</button>`;
 const chips=(row)=>row.styles.map(id=>styleAt(id)?.title||id).join('、');
 function timings(arr){
   let total=0;
   const times=arr.map(x=>{
     const start=stamp(total);
     total+=Number(x.duration)||0;
     return start+' – '+stamp(total);
   });
   return {total:stamp(total),times};
 }
 function resetGallery(){serial++;suggested=null;filter='';finding=false;materialPage=0}
 function resetDraft(project){
   board=project;historical=null;position=0;dirty=false;tab=initialTab(project);resetGallery();
 }
 function status(){
   if(pendingSave)return '正在保存…';
   if(historical)return '正在查看第 '+historical.version+' 版 · 只读';
   return (board.version?'第 '+board.version+' 版':'新项目')+' · '+(dirty||!board.id?'尚未保存':'已保存在本机');
 }
 function mark(){
   dirty=true;
   if($('dStatus'))$('dStatus').textContent=status();
 }
 function list(force=false){
   if(loadingList)return loadingList;
   if(!force&&projects)return Promise.resolve();
   listError='';
   loadingList=requestStudio('boardList').then(result=>{projects=result.projects})
    .catch(e=>{listError=e.message;projects=[]})
    .finally(()=>{loadingList=null;if(page==='director'&&(!board||q.value.trim()))render()});
   return loadingList;
 }
 function library(query){
   const hits=(projects||[]).filter(x=>(x.title+' '+x.id).toLowerCase().includes(query.toLowerCase()));
   return `<div class="toolbar"><div><h1>导演工作台</h1><p>先在当前对话里和 GPT 讨论全文。文章定稿后，再安排文案、分镜和风格。</p></div><div class="flex wrap">
     ${btn('refresh','','refresh','', '',false,'刷新项目')+btn('new','新建项目','plus','solid')}</div></div>
     ${board?`<div class="dNotice">${esc(board.title||'未命名项目')} · ${status()} ${btn('back','返回编辑','','line')}</div>`:''}
     ${listError?`<p class="dNotice">${esc(listError)} ${btn('refresh','重试','','line')}</p>`:
       !projects?'<p class="glSub">正在读取本机项目…</p>':
       hits.length?`<h2 class="dHeading">${query?'搜索结果':'我的项目'} <small>${hits.length}</small></h2><div class="dLibrary">${hits.map(x=>`<button type="button" class="dProject" data-d-act="load" data-d-val="${esc(x.id)}">
         <span class="dGlyph">${icon(x.shotCount?'director':'doc',23)}</span><span><strong class="ell">${esc(x.title)}</strong><small>${x.shotCount?x.shotCount+' 镜 · '+stamp(x.duration):'文字稿'} · 第 ${x.version} 版</small></span><small>${esc(x.updated.slice(0,16).replace('T',' '))}</small>
       </button>`).join('')}</div>`:
       query?'<div class="empty">没有匹配的项目</div>':
       `<section class="dIntro"><span class="dGlyph">${icon('doc',34)}</span>
       <h2>先把故事讲明白</h2><p>写下你想说的事，或者带一篇现成的文章来讨论。</p>
       ${btn('new','新建文章','plus','solid')}
       <small>也可以在 Codex 对话中请管家把讨论过的文章保存到这里。</small></section>`}`;
 }
 function field(kind,name,label,placeholder='',height=1,wide=false){
   const record=kind==='shot'?shot():current(), num=name==='duration';
   const value=esc(name==='skills'?record.skills.join('、'):(record[name]??''));
   const attr=`data-d-${kind}="${name}" aria-label="${label}" placeholder="${esc(placeholder)}" ${num?'type="number" step="any" min="0" max="86400"':'maxlength="'+(name==='title'&&kind==='project'?200:kind==='shot'?12000:120000)+'"'} ${historical?'readonly':''}`;
   return `<label class="dField ${wide?'dFull':''}"><span>${label}</span>${height===1?`<input class="field" ${attr} value="${value}">`:`<textarea rows="${height}" ${attr}>${value}</textarea>`}</label>`;
 }
 function articlePage(){
   const p=current();
   return `<div class="dArticleLayout">
     <div class="dPanel dPaper">
       <div class="flex dArticleHeader"><label for="dArticle">完整文章</label><small id="dLength" class="push">${articleCount(p.article)}</small></div>
       <textarea id="dArticle" rows="14" maxlength="120000" data-d-project="article" placeholder="从一个具体的问题或故事开始。读者为什么会关心？什么让他们改变看法？最后，他们能带走什么？" ${historical?'readonly':''}>${esc(p.article||'')}</textarea>
     </div>
     <div class="dPanel dArticleNotes">
       <div class="flex dArticleHeader">${icon('pen',17)}<strong>讨论笔记</strong></div>
       ${field('project','thesis','核心观点','只记得一句话，你希望读者记住什么？',3)}
       ${field('project','discussion','讨论记录','哪些地方读不懂？哪一步缺了依据？还有什么需要和 GPT 商量？',5)}
       <p class="dArticleHint">${historical?'这是历史版本，恢复后可继续编辑。':'保存后点「带到 Codex」，把指令粘贴到当前对话。与 GPT 确认全文后，再讨论导演稿和风格。'}</p>
     </div>
   </div>`;
 }
 function overview(){
   const pf=(...args)=>field('project',...args);
   const content=tab==='script'?
     pf('brief','创作简报','受众、目标、开场、转折、结尾与交付规格',3,true)+
     pf('script','完整文案与旁白','写下完整旁白。无旁白时填写视觉叙事稿。',8,true)+
     pf('dialogue','人物对白','角色、台词与停顿',5)+pf('captions','字幕稿','屏幕文字与时间点',5):
    tab==='art'?
     pf('art','美术指导','人物、色彩、构图、字体与动效节奏',7)+pf('sound','声音设计','音色、环境、停顿与音乐方向',7)+
     pf('skills','候选技能','使用顿号分隔技能或套件名称',1,true):
     pf('review','审片记录','文案、连贯性、声音、可读性与待改镜头',7,true)+pf('notes','创意复审与备忘','基础优化、艺术提升、创意突破与版本说明',5,true);
   return '<div class="dPanel dFields">'+content+'</div>';
 }
 function timeline(){
   const arr=current().shots, t=timings(arr);
   return `<div class="dRailTitle"><b>分镜表</b><small>${arr.length} 镜</small>${historical?'':btn('add','','plus','dAdd push','',arr.length>=500,'添加镜头')}</div>
     <div class="dShots">${arr.map((s,i)=>{
       const thumb=s.styles.map(styleAt).find(x=>x?.image&&x.available);
       return `<button type="button" data-d-act="focus" data-d-val="${i}" aria-pressed="${position===i}" class="dShot ${position===i?'dActive':''}">
         <span class="dThumb">${thumb?artwork(thumb):icon('film',20)}</span>
         <span><strong class="ell" id="dName${i}">${pad(i+1)}　${esc(s.title||'未命名镜头')}</strong>
         <small class="ell" id="dTime${i}">${t.times[i]}</small><small class="ell">${esc(chips(s)||'待选风格')}</small></span></button>`;
     }).join('')}</div>${historical?'':btn('add','添加镜头','plus','line dAppend','',arr.length>=500)}`;
 }
 function selected(){
   const s=shot();
   return s.styles.length?`<div class="dChoices">${s.styles.map((id,i)=>{
     const ref=styleAt(id),valid=ref?.available;
     return `<div class="dChoice"><button type="button" class="dChosen" data-d-act="preview" data-d-val="${esc(id)}" ${valid?'':'disabled'}>
        <span class="dThumb">${valid?artwork(ref):icon('image')}</span><span><small class="ell">${i?'辅助':'主选'} · ${esc(id)}</small><strong class="ell">${esc(valid?ref.title:'本机未找到')}</strong></span></button>
        ${historical?'':(i?btn('primary','设为主选','','tiny',id):'')+btn('toggle','','close','',id,false,'移除 '+id)}</div>`;
    }).join('')}</div>`:'<p class="dHint">还没有指定风格。可为每一镜单独选主风格和辅助参考。</p>';
 }
 function editor(){
   const s=shot(), arr=current().shots;
   if(!s)return '<section class="dPanel dIntro"><p>这份稿件还没有镜头。</p>'+(historical?'':btn('add','添加第一个镜头','plus','solid'))+'</section>';
   const sf=(...args)=>field('shot',...args);
   return `<section class="dPanel"><div class="dRailTitle"><h2>镜头 ${pad(position+1)}</h2><small id="dRange">${timings(arr).times[position]}</small>
     ${historical?'':'<span class="push"></span>'+btn('earlier','前移','','tiny','',!position)+btn('later','后移','','tiny','',position===arr.length-1)+btn('remove','删除','','tiny dRed')}
     </div><div class="dShotHead">${sf('title','镜头名称','例如，开场悬念')+sf('duration','时长（秒）')}</div>
     <div class="dFields">${sf('source','对应原文','摘录支撑这个镜头的句子，或写下段落位置。',2)+sf('purpose','镜头目的','这段原文在讲什么？画面如何帮助理解？',2)+sf('visual','画面与动作','人物表情、动作及构图',3)+sf('camera','运镜与动效','机位、景别与运动方向',3)}</div>
     <section class="dStyle"><div class="flex wrap"><h3>本镜头风格</h3>${historical?'':'<span class="push"></span>'+btn('browse','挑选样片','image','line')+btn('suggest','推荐样片','spark','line')}</div>
     ${selected()}${historical||!studio.selection.length?'':btn('reuse','从风格库已选的 '+studio.selection.length+' 项中挑选','','tiny')}</section>
     <div class="dFields">${sf('voice','旁白与台词','口吻、重音、停顿',3)+sf('subtitle','屏幕字幕','镜头内文字',3)+sf('sound','声音','音效与环境声',2)+sf('transition','转场','如何衔接下一镜',2)+sf('materials','所需素材','来源、文件或生成方式',2)+sf('skill','使用技能','建议的 Skill 与分工',2)+sf('notes','导演备注','连续性、修改意见、备选方案',2,true)}</div>
   </section>`;
 }
 function workspace(){
   const p=current(), t=timings(p.shots);
   const versions=board.version?`<select id="dVersions" aria-label="查看历史稿">${Array.from({length:board.version},(_,i)=>board.version-i).map(i=>`<option value="${i}" ${p.version===i?'selected':''}>第 ${i} 版${i===board.version?' · 最新':''}</option>`).join('')}</select>`:'';
   return `<div class="dTop flex wrap">${btn('index','我的项目','folder','tiny')}<small id="dStatus">${status()}</small><span class="push"></span>
      ${versions}${historical?btn('latest','返回编辑','','line')+btn('restore','恢复为新版本','refresh','solid'):
      btn('copy','带到 Codex','copy','line')+btn('save','保存版本','ok','solid')}</div>
      <div class="dHeadline"><input aria-label="项目标题" data-d-project="title" maxlength="200" value="${esc(p.title)}" placeholder="输入项目标题" ${historical?'readonly':''}>
      <span id="dTotal" ${p.shots.length?'':'hidden'}>${p.shots.length} 镜　${t.total}</span></div>
      <div class="glSegments dTabs">${[['article','文章'],['script','文案'],['shots','分镜'],['art','美术与声音'],['review','审片']].map(([id,title])=>btn('tab',title,'',tab===id?'current':'',id)).join('')}</div>
      ${historical?'<p class="dNotice">这是只读历史稿。恢复后保留所有旧版本。</p>':''}
      ${tab==='article'?articlePage():tab==='shots'?`<div class="dLayout"><section class="dRail dPanel">${timeline()}</section>${editor()}</div>`:overview()}`;
 }
 function render(){
   if(page!=='director')return;
   const query=q.value.trim();
   const oldRail=document.querySelector('.dShots'), left=oldRail?.scrollLeft, top=oldRail?.scrollTop;
   $('results').innerHTML='<div class="dRoot glStudio" '+(pendingSave?'inert':'')+'>'+(!board||query?library(query):workspace())+'</div>';
   const rail=document.querySelector('.dShots');
   if(oldRail&&rail)rail.scrollTo(left,top);
   if(!projects&&!loadingList)list();
 }

 function showStyles(){
   const s=shot(), term=filter.trim().toLowerCase();
   const pool=suggested?suggested.map(styleAt):catalogue();
   const choices=pool.filter(x=>x?.available&&(x.image||x.video)&&(!term||[x.id,x.title,x.series,x.description,...x.tags].join(' ').toLowerCase().includes(term)));
   const size=12, start=materialPage*size;
   $('dOptions').innerHTML=finding?'<p class="dHint">正在匹配本机样片…</p>':
     !choices.length?'<p class="dHint">没有可预览的匹配项。换个关键词或查看全部样片。</p>':
     `<div class="dTiles">${choices.slice(start,start+size).map(x=>{
       const on=s.styles.includes(x.id);
       return `<div class="dTile ${on?'dActive':''}"><button type="button" class="glThumb" data-d-act="sample" data-d-val="${esc(x.id)}" aria-label="查看 ${esc(x.title)}">${artwork(x)}${x.video?'<span class="glPlay">'+icon('play',19)+'</span>':''}</button>
       <div class="flex"><span><small class="ell">${esc(x.id)}</small><strong class="ell">${esc(x.title)}</strong></span>${btn('pick','',on?'ok':'plus','glCheck '+(on?'on':''),x.id,false,(on?'移除 ':'选入 ')+x.title)}</div></div>`;
     }).join('')}</div><div class="flex wrap dPages">${btn('prev','上一页','','line','',!start)}<small>${materialPage+1} / ${Math.ceil(choices.length/size)} 页</small>${btn('next','下一页','','line','',start+size>=choices.length)}</div>`;
   $('dPicked').textContent='当前镜头已选 '+s.styles.length+' 项';
 }
 function picker(){
   modal('镜头 '+pad(position+1)+' · 挑选样片',`<div class="flex wrap"><input id="dSearch" class="field" aria-label="搜索样片" placeholder="搜索编号、风格或用途" value="${esc(filter)}">
     ${btn('browse','全部','','line')+btn('suggest','推荐','spark','line')+btn('reuse','已选库','','line','',!studio.selection.length)}</div>
     <div id="dOptions"></div><div class="dFoot flex wrap"><small id="dPicked"></small><span class="push"></span>${btn('done','返回分镜','','solid')}</div>`);
   pop.classList.add('glDetail');showStyles();
 }
 function sample(id,back){
   const x=styleAt(id);
   if(!x?.available)throw Error('样片已不可用，请刷新本机技能库');
   const on=shot().styles.includes(id);
   modal(x.title,`<div class="glViewer">${artwork(x,true)}</div><small>${esc(x.id+' · '+x.series)}</small><p>${esc(x.description)}</p>
      <div class="end">${btn(back?'picker':'done',back?'返回列表':'返回分镜','','line')+
       (historical?'':(!on&&shot().styles.length?btn('replace','替换主风格','','line',id):'')+btn('toggle',on?'移出本镜':'选入本镜',on?'close':'plus','solid',id))}</div>`);
   pop.classList.add('glDetail');
 }
 function handoff(){
   if(dirty||!board.id)throw Error('请先保存版本，避免 Codex 读取旧稿');
   const reading=tab==='article', s=shot();
   const focus=reading?
    '请由当前对话的 GPT 直接和我讨论文章、核心观点与讨论记录。先核对本次讨论目标，停下来等我回答。再从读者视角检查文章能否独立读懂，指出最影响理解的跳跃和改法，与我逐轮修改并回看全文。':
    (s?'当前查看镜头 '+pad(position+1)+'（镜头编号 '+s.id+'）。':'')+
    '请先核对本次要调整的范围，停下来等我回答。新创作先问需求。请由当前对话的 GPT 和我讨论文章。';
   const msg='请用 $guanli-skill，从本机导演工作台读取项目 '+board.id+' 的第 '+board.version+' 版。'+focus+
    '\n只有我在当前对话明确确认全文后，才讨论导演稿、分镜和风格或打开样片。写导演稿和制片分别确认。保存、选中或带回项目均不代表同意。本条不授权制作或覆盖旧稿。';
   modal('带到 Codex 对话','<textarea rows="8" id="advice" aria-label="复制给 Codex">'+esc(msg)+'</textarea><small>复制项目编号、版本和讨论请求，粘贴到当前 Codex 对话即可继续。</small><div class="end">'+button('close','返回')+button('copyAdvice','复制到剪贴板','copy','solid')+'</div>');
 }
 function leaveDraft(){
   return !dirty||confirm('未保存的编辑将被丢弃。仍要离开这个项目吗？');
 }
 let sequence=0;
 async function load(id){
   const ticket=++sequence;
   const loaded=await requestStudio('boardGet',{id});
   if(ticket!==sequence||page!=='director')return;
   if(dirty&&!leaveDraft())return;
   q.value='';$('erase').textContent='/';resetDraft(loaded);render();$('scroll').scrollTop=0;
 }
 async function open(id=''){
   if(pendingSave)throw Error('请稍候，正在保存版本');
   if(id&&dirty)throw Error('请先保存当前编辑，再打开指定项目');
   go('director');
   if(id)await load(id);
   await list(true);
 }
 async function persist(restoring){
   const source=restoring?historical:board;
   if(!source?.title?.trim()){$('results').querySelector('[data-d-project="title"]')?.focus();throw Error('请先输入项目标题')}
   if(restoring&&dirty)throw Error('请先返回编辑并保存修改，再恢复历史版本');
   pendingSave=true;render();
   try{
     const saved=await requestStudio('boardSave',{project:{...source,version:board.version}});
     board=saved;historical=null;dirty=false;position=Math.min(position,Math.max(0,board.shots.length-1));resetGallery();
     toast('已保存第 '+board.version+' 版');
     await list(true);
   }finally{pendingSave=false;render()}
 }
 async function action(a,v=''){
   if(pendingSave)return;
   const s=shot();
   if(historical&&!['index','latest','history','restore','focus','tab','preview','done','back','new','load','refresh'].includes(a))return;
   switch(a){
     case 'back':q.value='';$('erase').textContent='/';break;
     case 'refresh':await list(true);break;
     case 'index':
       if(!leaveDraft())return;
       sequence++;resetDraft(null);render();await list(true);break;
     case 'load':return load(v);
     case 'new':
       if(!leaveDraft())return;
       sequence++;q.value='';$('erase').textContent='/';resetDraft(freshBoard());render();
       $('results').querySelector('[data-d-project="title"]')?.focus();return;
     case 'tab':tab=v;break;
     case 'focus':position=Number(v);tab='shots';resetGallery();break;
     case 'add':
       if(board.shots.length>=500)throw Error('每份导演稿最多可有 500 个镜头');
       position=board.shots.push(freshShot())-1;tab='shots';resetGallery();mark();break;
     case 'remove':
       if(!confirm('从当前草稿删除这一镜？历史版本仍会保留。'))return;
       board.shots.splice(position,1);position=Math.max(0,Math.min(position,board.shots.length-1));resetGallery();mark();break;
     case 'earlier':case 'later':{
       const i=position+(a==='earlier'?-1:1);if(!board.shots[i])return;
       [board.shots[position],board.shots[i]]=[board.shots[i],s];position=i;mark();break;
     }
     case 'save':return persist(false);
     case 'copy':return handoff();
     case 'history':{
       const version=Number(v);
       if(version===board.version)return action('latest');
       const ticket=++sequence, old=await requestStudio('boardGet',{id:board.id,version});
       if(ticket!==sequence||old.id!==board?.id)return;
       historical=old;position=0;if(!old.shots.length&&tab==='shots')tab='article';resetGallery();break;
     }
     case 'latest':sequence++;historical=null;position=0;if(!board.shots.length&&tab==='shots')tab='article';resetGallery();break;
     case 'restore':if(historical)return persist(true);return;
     case 'reuse':case 'browse':case 'suggest':{
       resetGallery();
       if(a==='reuse')suggested=studio.selection.slice();
       if(a==='suggest'){
         const ticket=serial;finding=true;picker();
         const query=[s.title,s.source?.slice(0,600),board.thesis?.slice(0,300),s.purpose,s.visual,s.camera,s.voice,s.subtitle,s.transition,board.title,board.brief,board.art].filter(Boolean).join(' ').slice(0,2950)||'视频动效';
         try{
           const result=await requestStudio('shortlist',{query,scene:'视频动效'});
           if(ticket===serial)suggested=result.items.map(x=>x.id);
         }catch(e){if(ticket===serial)toast('推荐暂不可用，已显示全部样片。'+e.message)}
         finally{
           if(ticket===serial){finding=false;if(pop.open&&$('dOptions'))showStyles()}
         }
         return;
       }
       return picker();
     }
     case 'picker':return picker();
     case 'prev':case 'next':materialPage+=a==='prev'?-1:1;showStyles();pop.scrollTop=0;return;
     case 'preview':case 'sample':return sample(v,a==='sample');
     case 'done':pop.close();return;
     case 'pick':case 'toggle':case 'replace':case 'primary':
       if(a==='replace'||a==='primary'){
         s.styles=[v,...s.styles.slice(a==='replace'?1:0).filter(x=>x!==v)];
       }else if(s.styles.includes(v))s.styles=s.styles.filter(x=>x!==v);
       else if(styleAt(v)?.available)s.styles.push(v);
       else throw Error('风格不可用，请刷新本机技能库');
       mark();
       if(a==='pick'){render();showStyles();return}
       if(pop.open)pop.close();
       break;
     default:return;
   }
   render();
   if(['focus','add','earlier','later','remove'].includes(a)){
     document.querySelector('.dShot.dActive')?.scrollIntoView({block:'nearest',inline:'nearest'});
   }
 }
 function edit(e){
   if(page!=='director'||pendingSave||historical)return;
   const el=e.target;
   if(el.id==='dSearch'){filter=el.value;materialPage=0;showStyles();return}
   const project=el.dataset.dProject,local=el.dataset.dShot;
   if(!project&&!local)return;
   let val=el.value;
   if(local==='duration'){
     val=Number(val);
     if(!Number.isFinite(val)||val<0||val>86400){el.value=shot().duration;toast('请填写 0 至 86400 秒');return}
   }
   if(project==='skills')val=val.split(/[、,，\n]/).map(x=>x.trim()).filter(Boolean);
   (project?board:shot())[project||local]=val;mark();
   if(project==='article')$('dLength').textContent=articleCount(val);
   if(local==='title')$('dName'+position).textContent=pad(position+1)+'　'+(val||'未命名镜头');
   if(local==='duration'){
     const t=timings(board.shots);
     $('dTotal').textContent=board.shots.length+' 镜　'+t.total;
     t.times.forEach((text,i)=>$('dTime'+i).textContent=text);
     $('dRange').textContent=t.times[position];
   }
 }
 document.addEventListener('input',edit);
 document.addEventListener('click',e=>{
   const el=e.target.closest('[data-d-act]');
   if(el&&page==='director')action(el.dataset.dAct,el.dataset.dVal).catch(err=>toast(err.message));
 });
 document.addEventListener('change',e=>{
   if(e.target.id==='dVersions')action('history',e.target.value).catch(err=>{render();toast(err.message)});
 });
 window.addEventListener('focus',()=>{if(page==='director'&&!pop.open&&!pendingSave)list(true)});
 return {render,open,action,snapshot:()=>structuredClone(current()),hasUnsaved:()=>dirty||pendingSave};
})();
function renderDirector(reset=false){directorUI.render(reset)}
function openDirector(id=''){return directorUI.open(id)}
function directorAction(a,v=''){return directorUI.action(a,v)}
function directorSnapshot(){return directorUI.snapshot()}
