'use strict';
// Discovery has its own search and approval state. Never interpret remote markup as UI.
const discoveryUI=(()=>{
 const tabs={search:'GitHub 搜索',topic:'为我推荐',queue:'待安装清单',media:'素材与动效库',history:'安装记录',updates:'可用更新'};
 const kinds={auto:'自动识别',skill:'原生技能',media:'素材库',tool:'工具源码',link:'网站收藏'};
 const symbols={skill:'layers',media:'image',tool:'code',link:'web'};
 let state={queue:[],records:[],updates:[],interests:[]}, tab='search', busy='',notice='',warning='',report=[];
 const search={search:{query:''},topic:{query:''}};
 let address='',folder='',kind='auto',detail=null,marked=new Set(),approval=null;
 let rescanPending=false,refreshTimer=0,queueTimer=0,started=false,externalScan=false,serial=0;
 const b=(act,text,ic='',cls='line',val='')=>button('find-'+act,text,ic,cls,val);
 const call=(action,data={})=>requestStudio('discover',{action,...data});
 const unit=n=>typeof n!=='number'||!Number.isFinite(n)?'大小未知':n<1024?n+' B':n<1048576?Math.ceil(n/1024)+' KB':(n/1048576).toFixed(1)+' MB';
 const joined=(values,alt='')=>esc((values||[]).join('、')||alt);
 const stamp=s=>esc((s||'').slice(0,10));
 const matches=x=>[x.repo,x.name,x.title,x.category,x.path,x.description,x.summary].join(' ').toLowerCase().includes(q.value.trim().toLowerCase());
 const empty=(ic,txt,hint,buttons='')=>`<div class="findBlank">${icon(ic,33)}<h3>${esc(txt)}</h3><p>${esc(hint)}</p>${buttons}</div>`;
 const badge=(ic,style='skill')=>`<span class="findBadge find-${esc(style)}">${icon(ic,22)}</span>`;
 const tag=t=>`<span class="findTag">${esc(t)}</span>`;
 const meta=x=>[x.license||'许可待核实',x.stars==null?'':Number(x.stars).toLocaleString()+' 星',x.updated?'更新于 '+x.updated.slice(0,10):''].filter(Boolean).map(esc).join(' · ');
 function navigation(){
   return '<nav class="findTabs" aria-label="技能发现">'+Object.entries(tabs).map(([id,t])=>{
     const n=id==='queue'?state.queue.length:id==='updates'?state.updates.length:0;
     return `<button data-act="find-tab" data-val="${id}" aria-pressed="${tab===id}">${t}${n?'<b>'+n+'</b>':''}</button>`;
   }).join('')+'</nav>';
 }
 function searchBox(){
   const topic=tab==='topic',model=search[tab];
   const heading=topic?'想创作什么？':'搜索公开仓库';
   const hint=topic?'在本机提取通用关键词，再向 GitHub 搜索。请在当前对话中确认视频文章后再选型。':'关键词将直接发送给 GitHub。请使用公开的技术名，避免粘贴文章、密钥或私人信息。';
   const placeholder=topic?'例如，给第一次参加组会的同学做一份论文讲解 PPT':'例如 frontend design skill';
   const form=topic?`<textarea rows="3" id="findQuery" aria-label="创作想法" maxlength="1800" placeholder="${placeholder}">${esc(model.query)}</textarea>`:
     `<input id="findQuery" aria-label="GitHub 公开关键词" maxlength="72" autocomplete="off" placeholder="${placeholder}" value="${esc(model.query)}">`;
   const picks=topic?[...new Set([...(state.profile?state.interests:[]),'论文答辩 PPT','网页设计','科普视频'])].slice(0,5):['frontend design skill','remotion skills','data visualization','presentation skills'];
   return `<div class="findPanel findSearch">
      <div class="findTop">${badge(topic?'spark':'lens',topic?'topic':'skill')}<div><h2>${heading}</h2><small>${hint}</small></div></div>
      <div class="findInput">${form}${b('search',topic?'查找匹配项':'搜索','lens','solid')}</div>
      <div class="findPicks"><small>${topic&&state.profile&&state.interests.length?'常用与示例':'试一试'}</small>${picks.map(v=>b('fill',v,'','tiny',v)).join('')}</div>
    </div>`+(topic?'':`<div class="findPanel">
      <h2>检查指定仓库</h2>
      <div class="findInput"><input id="findRepo" autocomplete="off" maxlength="320" value="${esc(address)}" placeholder="作者/仓库名 或 GitHub 仓库链接" aria-label="GitHub 仓库">
        <input id="findPath" autocomplete="off" maxlength="200" value="${esc(folder)}" placeholder="子目录（可选）" aria-label="子目录">
        <select aria-label="资源类型" id="findKind">${Object.entries(kinds).map(([k,v])=>opt(k,v,kind)).join('')}</select>
        ${b('inspect','检查来源','next','line')}</div>
      <small>先读取公开说明和文件清单。只有在待安装清单中确认后才获取资源。</small>
    </div>`);
 }
 function hits(){
   const result=search[tab]?.result;
   if(!result)return '';
   if(result.articleRequired)return `<div class="findPanel"><h2>先讨论文章</h2><p>${esc(result.message)}</p><div class="glFlow">${b('handoff','复制文章讨论请求','copy','line')}${b('after','已在对话中确认全文，继续查找','next','solid')}</div></div>`;
   const list=result.items||[];
   if(!list.length)return empty('lens','暂时没有匹配的项目','可以减少关键词，或通过 GitHub 仓库链接检查来源。');
   return `<h2 class="findHeader">${esc(result.terms||'公开搜索结果')}<small>${list.length} 个仓库</small></h2><div class="findList">`+
    list.map((x,i)=>matches(x)?`<article class="findRow">
      ${badge('code','tool')}<div class="findMain"><h3>${esc(x.repo)} ${x.hint?tag('项目线索'):tag('在线搜索')} ${x.installed?tag('本机已有'):''}</h3>
      <small>${meta(x)}</small><p>${esc((x.path?x.path+' · ':'')+(x.description||'未提供项目说明'))}</p>${x.reason?'<p class="findWhy">'+esc(x.reason)+'</p>':''}</div>
      ${b('inspect','查看详情','next','line',i)}</article>`:'').join('')+'</div>';
 }
 function origin(x){
   return `<div class="findOrigin"><bdi>${esc(x.repo)}${x.path?'/'+esc(x.path):''}</bdi><code>${esc(x.sha)}</code></div>`;
 }
 function facts(x){
   return `<dl class="findFacts"><dt>类型与目录估算</dt><dd>${esc(x.adapter?'本地适配':kinds[x.kind])} · ${unit(x.size)}</dd>
    <dt>开源许可</dt><dd>${esc(x.license||'待核实')}</dd>
    <dt>依赖</dt><dd>${joined(x.dependencies,'未识别，使用前请核实')}</dd>
    <dt>风险提示</dt><dd>${joined(x.risks,'检查范围有限，仍需核实来源和内容')}</dd></dl>`;
 }
 function links(x){
   return b('source','GitHub','web','tiny',x.id)+(x.samples?.length&&!x.adapter?b('sample','查看示例文件','image','tiny',x.id):'')+(x.homepage?b('demo','项目主页','next','tiny',x.id):'');
 }
 function candidate(x,inQueue=false){
   const queued=state.queue.some(r=>r.id===x.id);
   const block=x.blocked||x.duplicate;
   const selectable=inQueue&&!block;
   let action=inQueue?b('drop','移出清单','close','tiny',x.id):
     queued?b('tab','查看清单','ok','line','queue'):block?'':b('add','加入清单','plus','line',x.id);
   return `<article class="findRow">${selectable?`<input type="checkbox" aria-label="选择 ${esc(x.name)}" data-find-pick="${esc(x.id)}" ${marked.has(x.id)?'checked':''}>`:badge(symbols[x.kind],x.kind)}
    <div class="findMain"><h3><bdi>${esc(x.title||x.name)}</bdi> ${tag(x.updateId?'更新':x.adapter?'本地适配':kinds[x.kind])} ${x.score?tag(x.score):''}</h3>
     ${origin(x)}
     <small>${meta(x)} · ${unit(x.size)} · ${esc(x.category||'其他')}</small>
     <p>${esc(x.summary||x.description)}</p>
     ${block?'<p class="findCaution">'+esc(block)+'</p>':''}
     ${x.risks?.length?'<p class="findCaution">'+joined(x.risks)+'</p>':''}
     <details><summary>依赖、许可和样例</summary>${facts(x)}
       ${x.samples?.length?'<p>样例文件</p><ul>'+x.samples.map(v=>'<li><bdi>'+esc(v)+'</bdi></li>').join('')+'</ul>':''}
       ${x.description?'<p>'+esc(x.description)+'</p>':''}</details>
     <div class="findLinks">${links(x)}</div>
    </div>${action}</article>`;
 }
 function record(x){
   return `<article class="findRow">${badge(symbols[x.kind],x.kind)}<div class="findMain">
    <h3>${esc(x.title||x.name)} ${tag(!x.active?'已移除':x.kind==='skill'?'已安装':x.kind==='link'?'已收藏':'已归档')}</h3>
    <small>${stamp(x.installed)} · ${esc(x.category)} · ${esc(x.adapter?'本地适配':kinds[x.kind])} · ${Number(x.files)||0} 个文件</small>
    ${origin(x)}<p>${esc(x.location||x.homepage||x.url)}</p>
    ${x.kind==='tool'?'<small>仅保存源码。创建本地适配说明需单独确认。</small>':''}
    <div class="findLinks">${links(x)}${x.active&&x.kind==='tool'?b('adapt','创建本地适配','plus','tiny',x.id):''}${x.active&&x.kind==='media'?button('page','浏览风格','image','tiny','styles'):''}
    ${x.canRollback?b('rollback',x.active?'回到前版':'恢复','time','tiny',x.id):''}
    ${x.active?b('remove','移除','','tiny findDanger',x.id):''}</div>
   </div></article>`;
 }

 function batchSelector(){
   return `<div class="findBatch"><strong>待安装清单</strong><small>已选 ${marked.size} / ${state.queue.length}</small>
     ${b('all','全选','','tiny')}${b('none','取消全选','','tiny')}
     <span class="push"></span>${b('review','核对并安装','next','solid')}</div>`;
 }
 function content(){
   if(tab==='topic'||tab==='search'){
     if(detail){
       const items=detail.items.filter(matches);
       return `<div class="glFlow">${b('back','返回搜索','back','line')}<strong>检查结果</strong><small>${items.length} 项</small><span class="push"></span>${b('tab','待安装清单','layers','line','queue')}</div>`+
          (items.length?'<div class="findList">'+items.map(x=>candidate(x)).join('')+'</div>':empty('lens','未找到可选资源','请检查子目录或资源类型，或清除顶部筛选。'));
     }
     return searchBox()+'<div id="findResults">'+hits()+'</div>';
   }
   if(tab==='queue'){
     if(!state.queue.length)return empty('layers','清单还是空的','先查找项目，查看来源和风险，再把需要的资源加入清单。',b('tab','去搜索','lens','line','search'));
     return batchSelector()+`<p class="findHint">安装根目录 · ${esc(state.root)}。更新沿用原位置。请核对清单，勾选后再确认。</p>`+
       '<div class="findList">'+state.queue.filter(matches).map(x=>candidate(x,true)).join('')+'</div>';
   }
   if(tab==='updates'){
     return `<div class="findPanel"><div class="findTop">${badge('refresh')}<div><h3>检查已管理资源</h3>
        <small>${state.lastCheck?'上次检查于 '+stamp(state.lastCheck):'暂未检查'} · ${state.weekly?'已开启每周检查':'手动检查'}</small></div>
        <span class="push"></span>${b('updates',state.nextUpdate?'检查下一批':'检查更新','refresh','line')}</div>
        <p>只检查版本信息。把更新加入清单，确认版本和来源后才会下载。</p></div>`+
        (state.updates.length?'<div class="findList">'+state.updates.filter(matches).map(x=>candidate(x)).join('')+'</div>':empty('ok','没有待处理的更新','检查版本后，可用更新会显示在这里。'));
   }
   const media=tab==='media',rowsHere=state.records.filter(x=>matches(x)&&(!media||x.active&&['media','link','tool'].includes(x.kind)));
   const head=media?`<div class="findPanel"><div class="findTop">${badge('play','media')}<div><h3>浏览本机风格库</h3>
       <small>${catalogue().filter(x=>x.available).length} 项可用参考，包含本地技能自带的示例。</small></div>
       <span class="push"></span>${button('page','打开风格库','next','line','styles')}</div></div>`:
       '<p class="findHint">这里只列出通过「技能发现」管理的资源。移除会保留本地文件。</p>';
   return head+(rowsHere.length?'<div class="findList">'+rowsHere.map(record).join('')+'</div>':empty(media?'image':'time',q.value?'没有匹配的记录':media?'暂无独立素材与工具':'暂无安装记录',media?'你可以通过指定仓库归档素材、工具或收藏项目主页。':'通过清单完成安装后，可以在这里查看来源和版本。',b('tab','查找资源','lens','line','search')));
 }
 function render(){
   if(page!=='discover')return;
   const status=busy?`<p class="findProgress" role="status">${esc(busy)}</p>`:
     (notice?'<p class="findMessage">'+esc(notice)+'</p>':'')+
     (warning?'<p class="findMessage findCaution" role="alert">'+esc(warning)+'</p>':'')+
     (report.length?'<div class="findPanel">'+report.map(x=>`<p class="${x.ok?'':'findCaution'}">${esc(x.message)}</p>`).join('')+'</div>':'');
   $('results').innerHTML=`<div class="glStudio" id="discovery">${showTitle('技能发现','从 GitHub 查找技能和素材，确认后安装到本机。',b('settings','发现设置','sliders','line'))}
      ${navigation()}${status}<div ${busy?'inert':''}>${content()}</div></div>`;
 }
 function settings(){
   modal('发现设置',`<div id="findSettings">
     <h3>资源根目录</h3><input class="field" id="findRoot" maxlength="320" aria-label="资源根目录" placeholder="留空使用默认位置" value="${esc(state.customRoot||'')}">
     <small>当前目录 · ${esc(state.root)}。填写本机绝对路径，只影响后续新增资源。</small>
     <label><input id="findProfile" type="checkbox" ${state.profile?'checked':''}>启用个人创作能力档案</label>
     <p>在本机按创作偏好和记录推荐用途。不会将文章、备注或路径发给 GitHub。</p>
     <label><input id="findWeekly" type="checkbox" ${state.weekly?'checked':''}>每周检查资源更新</label>
     <p>打开技能发现时，若已到检查时间，会通过 GitHub 查询已管理项目的版本。下载仍需另行确认。</p>
     <div class="end">${button('close','取消')}${b('save','保存设置','','solid')}</div>
   </div>`);
 }
 function confirmAction(action,items){
   const label=action==='apply'?'安装所选资源':action==='remove'?'移除资源':items[0].active?'回到前版':'恢复资源';
   const explanation=action==='apply'?'仅处理下列资源和版本。技能会注册到 Codex，素材和工具只归档，网站只保存链接。不会运行第三方脚本、安装依赖或开始制作。':
     action==='remove'?'停用以下资源，保留本地文件。':'切换资源的启用版本。请核对当前记录。';
   const download=action==='apply'&&items.some(x=>x.kind!=='link'&&!x.adapter);
   const html=items.map(x=>`<div class="findConfirm">
    <h3>${esc(x.title||x.name)} · ${esc(x.adapter?'本地适配':kinds[x.kind])}</h3>${origin(x)}
    <p>${esc(x.kind==='link'?x.homepage||x.url:x.root||x.location||state.root)} · ${esc(x.category)}</p>
    ${action==='apply'?facts(x):''}</div>`).join('');
   approval={action,ids:items.map(x=>x.id)};
   modal(label+'？',`<div id="findConfirm"><p>${explanation}</p>${html}
      ${download?'<p>大小为所选目录的估算值。下载时可能获取完整仓库压缩包，每个压缩包限 96 MiB，只解压所选目录。</p>':''}
      <p class="findCaution">第三方内容可能包含不安全的指令。请确认来源可信，使用前检查脚本和许可。</p>
      <div class="end">${button('close','取消','','line')}${b('approve','同意并'+label,'ok','solid')}</div></div>`);
 }
 function clearMessages(){notice='';warning='';report=[]}
 function setTab(name){
   tab=Object.prototype.hasOwnProperty.call(tabs,name)?name:'search';
   q.value='';$('erase').textContent='/';detail=null;
   clearMessages();$('scroll').scrollTop=0;
 }
 async function pendingJob(text,job){
   if(busy)return;
   serial++;busy=text;clearMessages();render();
   try{await job()}
   catch(error){warning=error.message||'操作未完成，请稍后再试。';if(page!=='discover')toast(warning)}
   finally{busy='';render();nav()}
 }
 function update(s){
   state=s;
   notice=s.message||'';warning=s.warning||'';report=s.results||[];
   marked=new Set([...marked].filter(id=>s.queue.some(x=>x.id===id)));
 }
 function editing(){
   return pop.open||!!inspectedId||document.activeElement?.matches('#results input:not([type=checkbox]),#results textarea,#results select');
 }
 async function refreshLocal(){
   if(busy||editing())return;
   const ticket=++serial;
   try{
     const next=await call('state');
     if(ticket!==serial||busy||page!=='discover')return;
     if(editing()){queueChanged();return}
     const last={notice,warning,report};
     update(next);
     ({notice,warning,report}=last);
     render();nav();
   }catch(err){toast(err.message)}
 }
 async function sync(auto=false){
   await pendingJob('正在读取本机清单…',async()=>{
     update(await call('state'));
     if(auto&&state.weekly&&state.due&&page==='discover'){
       busy='正在检查已管理项目的版本…';render();
       update(await call('updates'));
     }
   });
 }
 async function open(name='search'){
   if(!busy)setTab(name);
   go('discover');await sync(true);
 }
 function queueChanged(){
   clearTimeout(queueTimer);
   if(page!=='discover')return;
   if(loading||busy||editing()){queueTimer=setTimeout(queueChanged,700);return}
   refreshLocal();
 }
 // An external change may arrive while a draft or confirmation is being edited.
 function deferScan(message){
   if(!externalScan||message.verify)return false;
   if(!editing()&&!busy){externalScan=false;return false}
   setTimeout(()=>receiveScan(message),700);return true;
 }
 function changed(){
   rescanPending=true;clearTimeout(refreshTimer);
   const tick=async()=>{
     if(!rescanPending)return;
     if(loading||busy||editing()){
       refreshTimer=setTimeout(tick,700);return;
     }
     rescanPending=false;
     if(page==='discover')await refreshLocal();
     if(loading||busy||editing()){changed();return}
     externalScan=true;scan();
   };
   refreshTimer=setTimeout(tick,400);
 }
 function scanned(){
   if(!started){started=true;return}
   if(page==='discover'&&!busy&&!pop.open&&!rescanPending)refreshLocal();
 }

 async function find(afterArticle=false,scene=''){
   const model=search[tab],query=model.query.trim();
   if(!query){$('findQuery')?.focus();return toast('请先填写内容')}
   model.result=null;q.value='';$('erase').textContent='/';
   await pendingJob('正在匹配用途和公开仓库…',async()=>{
     const result=await call('search',{query,mode:tab==='topic'?'topic':'public',afterArticle,scene});
     model.result=result;warning=result.warning||'';
   });
 }
 function itemFor(id){
   return [...(detail?.items||[]),...state.updates,...state.queue,...state.records].find(x=>x.id===id);
 }
 async function action(a,v=''){
   if(busy)return toast(busy);
   const x=itemFor(v);
   switch(a){
     case 'tab':
       setTab(v);render();return sync();
     case 'studio':{
       const text=studioTopic,scene=advice?.scene;
       if(!text||!advice||advice.articleRequired)return;
       await open('topic');
       if(page!=='discover'||tab!=='topic')return;
       search.topic={query:text};
       return find(scene==='视频动效',scene);
     }
     case 'settings':return settings();
     case 'save':{
       const args={profile:$('findProfile').checked,weekly:$('findWeekly').checked,root:$('findRoot').value.trim()};
       pop.close();return pendingJob('正在保存设置…',async()=>{
         const result=await call('settings',args);
         if(state.root!==result.root)detail=null;
         update(result);
       });
     }
     case 'fill':search[tab]={query:v};clearMessages();render();$('findQuery').focus();return;
     case 'search':return find();
     case 'after':if(tab==='topic'&&search.topic.result?.articleRequired)return find(true);return;
     case 'handoff':{
       const message=guanliPrompt({topic:search.topic.query,scene:'视频动效'});
       return modal('带到 Codex 对话','<textarea id="advice" rows="10" aria-label="文章讨论请求">'+esc(message)+'</textarea><div class="end">'+button('close','返回')+button('copyAdvice','复制到剪贴板','copy','solid')+'</div>');
     }
     case 'back':detail=null;clearMessages();render();return;
     case 'inspect':case 'adapt':{
       const from=v!==''?search[tab]?.result?.items[Number(v)]:null;
       if(a==='inspect'&&!from&&!address.trim()){toast('请填写仓库名或链接');$('findRepo')?.focus();return}
       return pendingJob('正在核对来源、版本和依赖…',async()=>{
         const result=a==='adapt'?await call('adapt',{id:v}):await call('inspect',from?
           {repo:from.repo,path:from.path||'',kind:from.kind||'auto'}:{repo:address.trim(),path:folder.trim(),kind});
         if(a==='adapt')setTab('search');
         detail=result;warning=result.warning||'';q.value='';$('erase').textContent='/';$('scroll').scrollTop=0;
       });
     }
     case 'add':
       if(!x||x.duplicate||x.blocked)return;
       modal('加入待安装清单',`<div id="findAdd"><h3>${esc(x.title||x.name)}</h3>${origin(x)}
         <label>归类到 <select id="findCategory" ${x.updateId?'disabled':''}>${[...new Set([...scenes.filter(t=>t!=='通用'),'效率工具','其他'])].map(t=>opt(t,t,x.category)).join('')}</select></label>
         <p>此处只保存候选信息。实际安装前还需核对版本、目录与风险。</p>
         <div class="end">${button('close','取消')}${b('enqueue','加入清单','plus','solid',x.id)}</div></div>`);
       return;
     case 'enqueue':case 'drop':{
       const add=a==='enqueue',args={ids:[v]};
       if(add){
         if(!$('findAdd')||!pop.open)return;
         if(!x.updateId)args.category=$('findCategory').value;
         pop.close();
       }
       return pendingJob('正在更新清单…',async()=>{
         update(await call(add?'enqueue':'dequeue',args));
         if(add)notice=notice||'已加入待安装清单，尚未下载。';
       });
     }
     case 'source':case 'demo':case 'sample':{
       const field=a==='source'?'url':a==='sample'?'sample':'homepage';
       if(!x||!(a==='sample'?x.samples?.length:x[field]))return;
       if(a==='demo'&&!confirm('将在默认浏览器打开第三方网页。\n'+x[field]+'\n请核对域名。确定继续吗？'))return;
       return requestStudio('visitResource',{id:v,field});
     }
     case 'all':case 'none':
       marked=new Set(a==='all'?state.queue.filter(x=>matches(x)&&!x.blocked&&!x.duplicate).map(x=>x.id):[]);render();return;
     case 'updates':
       return pendingJob('正在核对 GitHub 上的公开版本…',async()=>update(await call('updates')));
     case 'review':{
       const checked=state.queue.filter(x=>marked.has(x.id)&&!x.blocked&&!x.duplicate);
       if(!checked.length)return toast('请先勾选需要的资源');
       if(checked.length>6)return toast('每批最多选择 6 项');
       return confirmAction('apply',checked);
     }
     case 'remove':case 'rollback':
       if(x)confirmAction(a,[x]);return;
     case 'approve':{
       if(!approval||!pop.open||!$('findConfirm'))return;
       const change=approval;approval=null;pop.close();
       const data=change.action==='apply'?{ids:change.ids}:{id:change.ids[0]};
       return pendingJob('正在处理所选资源，请保持窗口打开…',async()=>{
         const result=await call(change.action,{...data,approve:true});
         update(result);
         // Discard old review cards, which can no longer reflect duplicate checks.
         detail=null;search.topic.result=null;search.search.result=null;
         changed();
       });
     }
   }
 }
 document.addEventListener('change',e=>{
   if(e.target.id==='findKind')kind=e.target.value;
   const id=e.target.dataset?.findPick;
   if(!id)return;
   if(e.target.checked)marked.add(id);else marked.delete(id);
   const label=document.querySelector('#discovery .findBatch small');
   if(label)label.textContent='已选 '+marked.size+' / '+state.queue.length;
 });
 document.addEventListener('input',e=>{
   if(e.target.id==='findQuery'){
     if(search[tab].result){
       search[tab].result=null;
       const panel=$('findResults');if(panel)panel.replaceChildren();
     }
     search[tab].query=e.target.value;
   }
   if(e.target.id==='findRepo')address=e.target.value;
   if(e.target.id==='findPath')folder=e.target.value;
 });
 document.addEventListener('keydown',e=>{
   if(e.isComposing||e.key!=='Enter'||page!=='discover'||pop.open)return;
   if(e.target.id==='findQuery'&&(tab==='search'||e.ctrlKey||e.metaKey)){e.preventDefault();action('search')}
   if(['findRepo','findPath'].includes(e.target.id)){e.preventDefault();action('inspect')}
 });
 return {open,action,render,changed,queueChanged,deferScan,scanned,count:()=>state.queue.length};
})();
function renderDiscovery(){discoveryUI.render()}
async function openDiscovery(name){return discoveryUI.open(name)}
async function discoveryAction(action,value){return discoveryUI.action(action,value)}
