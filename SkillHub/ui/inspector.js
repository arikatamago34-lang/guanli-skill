'use strict';
let inspectedId='',lastFocus=null;
const inspected=()=>byId(inspectedId);
function suiteSetup(f){
 f.id='suite/'+f.key;
 f.source=f.all[0].source;
 f.valid=f.all.some(r=>r.valid);
 f.rank=Math.min(...f.all.map(r=>r.rank));
 f.modified=Math.max(...f.all.map(r=>r.modified));
 const guide=Object.hasOwn(suiteGuides,f.title)?suiteGuides[f.title]:null;
 f.detail=guide?.intro||f.summary+'。可以一起选择这个套件，由 Codex 根据实际任务挑选相关技能。';
 f.example=guide?.example||'请从套件中推荐适合当前任务的技能，说明分工。';
 f.brief=f.summary;
 f.terms=[f.title,f.summary].map(normalize);
}
function selectionText(f){
 const active=f.all.filter(r=>r.valid);
 const main={'SCI-Skills':'sci-skills','OfficeCLI':'officecli','代码审查':'review','剪影合影':'silhouette-group-collage'}[f.title];
 if(main&&active.some(r=>r.slug===main)){
   if(main==='review')return '代码审查套件（请使用 review，先让我选择缺陷审查或安全审查）';
   if(main==='silhouette-group-collage')return '剪影合影套件（请使用 silhouette-group-collage，按流程先调用 human-cutout-engine 抠图再合成）';
   return f.title+' 套件（请使用 '+main+' 总入口，根据任务按需选择专项技能）';
 }
 const names=active.map(r=>r.plugin?r.plugin+':'+r.name:r.name);
 return f.title+' 套件（请按任务选用合适的技能，候选有 '+names.join('、')+'）';
}
function suitePick(f){
 const on=picked.includes(f.id);
 if(!f.valid)return '<small>需核对</small>';
 return `<button class="suitePick ${on?'on':''}" data-act="pickSuite" data-val="${esc(f.key)}" aria-pressed="${on}" aria-label="${on?'取消选择':'选中套件'} ${esc(f.title)}">${on?icon('ok',15):''}${on?'已选':'选中套件'}</button>`;
}
function peekButton(f){
 return button('peek','简介','','peek',f.key,'查看 '+f.title+' 简介、标签和备注');
}
function tagList(id){return prefs.tags[id]||[]}
function annotated(r,query){
 const key=s=>normalize(s)||lower(s.trim());
 const t=key(query);
 if(!t)return 0;
 const match=item=>tagList(item.id).some(s=>key(s)===t)?900:
   tagList(item.id).some(s=>key(s).includes(t))?500:
   key(prefs.notes[item.id]||'').includes(t)?420:0;
 return Math.max(match(r),r.family&&page==='all'?match(r.family):0);
}
function badges(id){
 const tags=tagList(id);
 return '<span class="badges" data-badges="'+esc(id)+'">'+tags.slice(0,2).map(t=>'<span class="ell">'+esc(t)+'</span>').join('')+
 (tags.length>2?'<small>+'+(tags.length-2)+'</small>':'')+'</span>';
}
function annotationPreview(){
 const target=$('memoPreview'),item=inspected();
 if(!target||!item)return;
 const note=(prefs.notes[item.id]||'').trim();
 target.hidden=!note&&!tagList(item.id).length;
 target.innerHTML=badges(item.id)+(note?'<span class="noteLine">'+esc(note)+'</span>':'');
}
function updateTags(){
 const item=inspected();
 save();labelChips();annotationPreview();
 // Keep the rest of the page and the copy button intact when focus leaves the tag field.
 for(const slot of $('results').querySelectorAll('[data-badges]')){
   if(slot.dataset.badges===item.id)slot.outerHTML=badges(item.id);
 }
}
function labelChips(){
 const r=inspected();
 if(!r||!$('chips'))return;
 $('chips').innerHTML=tagList(r.id).map((t,i)=>`<span class="chip">${button('tagSearch',t,'','',t,'搜索标签 '+t)}${button('untag','','close','',i,'移除标签 '+t)}</span>`).join('');
 $('allTags').innerHTML=[...new Set(Object.values(prefs.tags).flat())].filter(t=>!tagList(r.id).includes(t)).map(t=>'<option value="'+esc(t)+'"></option>').join('');
}
function commitTag(){
 const el=$('tagEntry'),item=inspected();
 if(!el||!item)return;
 const input=el.value.split(/[,，、;；\n]+/).map(x=>x.trim().replace(/^#+/,'').trim()).filter(Boolean);
 if(!input.length)return;
 if(input.some(x=>x.length>32)){toast('标签最多 32 个字符');return}
 const tags=tagList(item.id).slice();
 for(const t of input)if(!tags.some(x=>lower(x)===lower(t)))tags.push(t);
 prefs.tags[item.id]=tags;
 el.value='';updateTags();
}
function editorMarkup(item){
 return `<div class="editSection">
 <h3>我的标签</h3><div id="chips"></div>
 <div class="tagEdit"><input aria-label="新增标签" id="tagEntry" list="allTags" autocomplete="off" placeholder="输入标签，按回车添加"><datalist id="allTags"></datalist>${button('tag','','plus','','','添加标签')}</div>
 <h3><span>个人备注</span><small id="saveState">自动保存</small></h3>
 <textarea id="notes" aria-label="个人备注" rows="3" maxlength="4000" placeholder="什么时候用、使用效果、注意事项…">${esc(prefs.notes[item.id])}</textarea>
 </div>`;
}
function pathInfo(r){
 const path=t=>`<div class="panel"><code>${esc(t)}</code></div>`;
 return `<details><summary>入口与原始描述 · ${r.copies.length?'另有 '+r.copies.length+' 个同名文件':'查看路径'}</summary>
 <p>${r.source==='plugin'?'检测到插件缓存，请在对话中确认插件已启用。':r.source==='archive'?'仅发现文件，尚未确认安装。':'已读取入口，未测试技能执行及外部依赖。'}</p>${path(r.entry)}
 ${r.entry!==r.target?'实际文件'+path(r.target):''}
 ${r.copies.length?'同名文件，仅归并显示，内容可能不同。'+r.copies.map(path).join(''):''}
 <p>${esc(r.desc)}</p></details>`;
}
function inspectorActions(){
 const item=inspected();
 if(!item||!$('inspectorEnd'))return;
 const isSuite=!!item.all;
 const on=picked.includes(item.id);
 const quick=isSuite?suitePick(item):pick(item);
 $('inspectorEnd').innerHTML=quick+(item.valid?button('quickCopy','复制调用指令','copy','solid','','复制当前'+(isSuite?'套件':'技能')+'的调用指令'):'');
 $('inspectorEnd').classList.toggle('chosen',on);
 $('inspectStar').innerHTML=button('toggleStar','', 'star',prefs.fav.includes(item.id)?'star yes':'star','',prefs.fav.includes(item.id)?'取消收藏':'收藏');
}
function inspectorGroups(){
 const item=inspected();
 if(!item||!$('groupChecks'))return;
 $('groupChecks').innerHTML=prefs.groups.map((g,j)=>`<label><input type="checkbox" data-group="${j}" ${g.ids.includes(item.id)?'checked':''}>${esc(g.name)}</label>`).join('')+button('groupDetail','新建','plus','line');
}
function showInspector(item){
 if(!item)return;
 if(pop.open)pop.close();
 if(inspectedId!==item.id)commitTag();
 const pane=$('inspector');
 const scroll=inspectedId===item.id?$('inspectBody')?.scrollTop||0:0;
 if(!pane.contains(document.activeElement))lastFocus=document.activeElement;
 inspectedId=item.id;
 const isSuite=!!item.all;
 const category=isSuite?'套件简介':'技能详情';
 const info=isSuite?item.all.length+' 项技能 · '+sources[item.source]:item.c+' · '+sources[item.source];
 const suiteHint=item.family?button('peek',item.family.title,'layers','tiny',item.family.key):'';
 pane.innerHTML=`<div class="inspectHead"><strong>${category}</strong>${button('jumpNotes','标签与备注','pen','tiny push')}<span id="inspectStar"></span>${button('dismiss','','close','','','关闭右侧面板')}</div>
 <div id="inspectBody">
 <div class="portrait">${isSuite?emblem(item):glyph(item)}<div><h2>${esc(item.title)}</h2><small>${esc(info)}</small></div></div>
 ${isSuite?button('suiteMembers','查看全部 '+item.all.length+' 项技能','layers','browse',item.key):'<div class="meta"><code>'+esc(item.name)+'</code>'+suiteHint+'</div>'}
 <button id="memoPreview" data-act="jumpNotes" title="查看或编辑标签与备注" hidden></button>
 <div class="intro">${(item.detail||item.brief).split(/\n\n+/).map(s=>'<p>'+esc(s)+'</p>').join('')}</div>
 ${relatedLibrary(item)}
 <div id="exampleArea"></div>
 ${editorMarkup(item)}
 ${item.example?`<div class="try"><h3>示例指令${button('tryItem','用此示例','','tiny')}</h3><p>${esc(item.example)}</p></div>`:''}
 <h3>我的分类</h3><div id="groupChecks" class="flex wrap"></div>
 ${isSuite?'':'<div class="extra">'+button('edit','编辑说明','pen','line',item.i)+pathInfo(item)+'</div>'}
 </div><div id="inspectorEnd"></div>`;
 pane.hidden=false;$('shade').hidden=false;
 labelChips();annotationPreview();inspectorGroups();inspectorActions();showMedia(item);
 $('inspectBody').scrollTop=scroll;
 if(matchMedia('(max-width:999px)').matches)pane.querySelector('[data-act=dismiss]').focus({preventScroll:true});
}
function dismissInspector(restore=false){
 if(!inspectedId)return;
 if(inspected())commitTag();
 releaseMedia();inspectedId='';
 $('inspector').hidden=true;$('shade').hidden=true;$('inspector').replaceChildren();
 if(restore&&lastFocus?.isConnected)lastFocus.focus({preventScroll:true});
}

function inspectorAction(a,v){
 const item=inspected();
 switch(a){
 case 'pickSuite':{
   const f=families.get(v);
   if(!f?.valid)return;
   toggle(picked,f.id);
   render();
   if(picked.includes(f.id))showInspector(f);
   break;
 }
 case 'peek':showInspector(families.get(v));break;
 case 'dismiss':dismissInspector(true);break;
 case 'suiteMembers':
   dismissInspector();
   if(opened!==v||q.value||cat||src!=='all'){
     if(page!=='all'||opened||q.value||cat||src!=='all')go('all');
     openFamily(v);
   }
   break;
 case 'toggleStar':toggle(prefs.fav,item.id);save();render();break;
 case 'jumpNotes':
   $('tagEntry').focus({preventScroll:true});
   document.querySelector('.editSection').scrollIntoView({block:'start'});
   break;
 case 'tag':commitTag();$('tagEntry').focus();break;
 case 'untag':tagList(item.id).splice(Number(v),1);updateTags();break;
 case 'tagSearch':dismissInspector();action('suggest',v);break;
 case 'attach':$('attachExample').click();break;
 case 'removeExample':removeExample();break;
 case 'zoom':showFullImage();break;
 case 'tryItem':select(item);draft=item.example;render();basket();break;
 case 'quickCopy':copying=[item.id];send('copy',instructions(copying,''));break;
 }
}
document.addEventListener('keydown',e=>{
 if(e.target.id==='tagEntry'&&e.key==='Enter'&&!e.isComposing){
   e.preventDefault();commitTag();
 }
});
document.addEventListener('change',e=>{
 if(e.target.id==='attachExample')attachFile(e.target.files[0]);
 if(e.target.id==='tagEntry')commitTag();
});
