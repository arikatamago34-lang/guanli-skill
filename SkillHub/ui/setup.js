'use strict';

const hubVersion='4.0.0';
let welcomePending=false, profileReceived=false, profileSyncBlocked=false;

function startupPrefs(){
 const raw=localStorage.getItem(prefsKey);
 welcomePending=!raw;
 if(raw){
   try{
     const saved=JSON.parse(raw);
     if(validPrefs(saved))return saved;
   }catch{}
   profileSyncBlocked=true;
 }
 return {fav:[],groups:[],recent:[],notes:{},extra:[],custom:{}};
}

// hub.json travels with a backup. WebView storage may still contain the
// pre-restore state, so read the file before the first automatic write.
function restoreStartupPrefs(raw){
 if(profileReceived)return false;
 profileReceived=true;
 if(!raw)return false;
 welcomePending=false;
 try{
   const restored=JSON.parse(raw);
   if(!validPrefs(restored))throw Error();
   const rescan=JSON.stringify(restored.extra)!==JSON.stringify(prefs.extra);
   prefs=restored;
   prefs.tags??={};
   profileSyncBlocked=false;
   if(rescan){
     localStorage.setItem(prefsKey,JSON.stringify(prefs));
     send('scan',JSON.stringify(prefs.extra));
     return true;
   }
 }catch{profileSyncBlocked=true}
 return false;
}

function showWelcome(){
 const guide=(route,ic,tone,title,hint)=>`
   <button type="button" class="guideRow" data-act="start" data-val="${route}">
     <span class="emblem ${tone}">${icon(ic,22)}</span>
     <span class="caption"><strong>${esc(title)}</strong><span>${esc(hint)}</span></span>
     ${icon('next',16)}
   </button>`;
 const found=rows.some(r=>isGuanli(r)&&r.valid&&r.source!=='archive');
 const count=new Set(rows.map(x=>x.c)).size;
 const summary=rows.length?
   '本机已扫描 '+rows.length+' 项技能 · '+count+' 类用途'+(families.size?' · '+families.size+' 个套件':''):
   '还没找到技能。可以添加含有 SKILL.md 的文件夹。';
 modal('欢迎使用 Skill Hub',`
   <div id="guide">
     <span class="mark">${icon('layers',42)}</span>
     <h2 tabindex="-1">欢迎使用 Skill Hub</h2>
     <p>${esc(summary)}</p>
     <div class="guideList">
       ${guide('studio','spark','tone0','聊聊你的想法','输入主题，挑选合适的技能组合')}
       ${guide('director','director','tone2','文章与分镜','保存全文和讨论笔记，再编排分镜')}
       ${found?guide('copy','copy','tone1','复制管家口令','在 Codex 新对话粘贴「用 $guanli-skill」'):
          guide('install','folder','tone1','连接 Codex','尚未找到管家，查看完整安装步骤')}
     </div>
     ${button('start',rows.length?'浏览技能库':'添加技能目录',rows.length?'':'plus','solid',rows.length?'all':'settings')}
     ${rows.length?button('start','管理扫描目录','','guideLink','settings'):button('start','进入技能库','','guideLink','all')}
   </div>`);
 pop.classList.add('welcome');
 pop.querySelector('#guide h2').focus({preventScroll:true});
}

function startUsing(route){
 if(route==='copy'){copying=[];send('copy','用 $guanli-skill');return}
 if(route==='install'){
   modal('连接 Codex',`<p>请在本机的 Codex 对话里发送下面这句话。安装完成后重新扫描，在新对话里输入「用 $guanli-skill」。</p>
   <textarea id="advice" readonly rows="3">帮我安装 https://github.com/arikatamago34-lang/guanli-skill</textarea>
   <div class="end">${button('welcome','返回','','line')}${button('copyAdvice','复制安装请求','copy','solid')}</div>`);
   return;
 }
 if(route==='settings'){settings();return}
 pop.close();go(route);
 if(route==='studio')$('glTopic')?.focus();
}

const upkeep={
 current:'',latest:'',available:false,backups:[],selected:'',listed:false,
 message:'',failed:false,timer:0
};
const waitingLabels={
 check:'正在向 GitHub 查询最新正式版…',list:'正在查找备份…',
 backup:'正在准备备份…',restore:'正在准备恢复…',
 update:'正在准备更新…',uninstall:'正在准备卸载…'
};
const changeLabels={backup:'立即备份',restore:'恢复备份',update:'安装更新',uninstall:'卸载'};

function showMaintenance(){
 const m=upkeep;
 const update=m.available?button('maintain','安装更新','','solid','update'):'';
 const restore=m.backups.length?
   `<select id="backupName" aria-label="选择备份">${m.backups.map(n=>opt(esc(n),n,n===m.selected?esc(n):'')).join('')}</select>
    ${button('maintain','恢复备份','','line','restore')}`:
   m.listed?'<small>未找到本机备份。</small>':'';
 modal('更新与备份',`<div id="upkeep">
   <div class="upVersion"><span class="mark">${icon('layers',25)}</span>
     <span class="caption"><strong>Skill Hub ${hubVersion}</strong>
       <span>${m.available?'新版本 '+esc(m.latest)+' 可用':m.latest?'已是最新正式版':'从 GitHub 获取正式版'}</span>
     </span>${button('maintain','检查更新','refresh','line','check')}${update}
   </div>
   <p id="upStatus" role="status" class="${m.failed?'upError':''}">${esc(m.message)}</p>
   <h3>本地备份</h3>
   <p>备份保存在安装目录的 <code>backups</code> 文件夹。恢复会替换当前数据。</p>
   <div class="row wrap">${button('maintain','立即备份','archive','line','backup')}${button('maintain',m.listed?'刷新列表':'查看备份','time','line','list')}</div>
   <div class="row wrap">${restore}</div>
   <div class="upRemove"><span class="caption"><strong>卸载 Skill Hub 与管家</strong><span>保留个人数据、备份和其他技能</span></span>
     ${button('maintain','卸载','','line upDanger','uninstall')}</div>
 </div>`);
 for(const el of $('upkeep').querySelectorAll('button,select'))el.disabled=!!m.current;
}

function maintenanceAction(action){
 const m=upkeep;
 if(m.current||!Object.hasOwn(waitingLabels,action)||!$('upkeep'))return;
 if(action==='update'&&!m.available)return;
 m.selected=$('backupName')?.value||'';
 const request={action};
 if(action==='restore'){
   if(!m.backups.includes(m.selected))return;
   request.name=m.selected;
 }
 if(Object.hasOwn(changeLabels,action)){
   if(directorUI.hasUnsaved()){
     toast('请先到导演工作台保存当前稿件。');
     return;
   }
   const details={
     backup:'备份当前已保存的本机数据？',
     restore:'用「'+m.selected+'」替换当前本机数据？',
     update:'下载并安装 '+m.latest+'？应用会保留个人数据。',
     uninstall:'移除管家入口、快捷方式和未修改的程序文件？已保存的数据、备份和其他技能将保留。'
   };
   const exit=action==='uninstall'?'Skill Hub 将退出。':'Skill Hub 将退出，完成后自动重开。';
   if(!confirm(details[action]+'\n'+exit+'未保存的更改会丢失。'))return;
 }
 m.current=action;m.failed=false;m.message=waitingLabels[action];
 showMaintenance();
 m.timer=setTimeout(()=>{
   maintenanceReply({action,ok:false,message:'未收到操作结果，请检查应用状态后重试。'});
 },120000);
 send('maintenance',JSON.stringify(request));
}

function maintenanceReply(reply){
 const m=upkeep;
 if(!m.current||reply.action!==m.current)return;
 clearTimeout(m.timer);m.current='';m.failed=!reply.ok;
 m.message=reply.message||(reply.ok?'操作完成。':'操作未完成，请重试。');
 if(reply.action==='check'){
   m.latest=reply.ok?String(reply.latest||''):'';
   m.available=!!(reply.ok&&m.latest&&reply.available);
 }
 if(reply.action==='list'){
   m.backups=reply.ok&&Array.isArray(reply.backups)?reply.backups.filter(n=>typeof n==='string'):[];
   m.listed=!!reply.ok;
 }
 if(pop.open&&$('upkeep'))showMaintenance();
 else toast(m.message);
}
