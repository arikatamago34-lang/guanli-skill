'use strict';
// Desktop integration test. --verify uses its own WebView profile and data store.
async function verifyRelease(){
 const assert=(ok,why)=>{if(!ok)throw Error(why)};
 const set=(sel,text)=>{
   const field=document.querySelector(sel);
   assert(field,sel);field.value=text;field.dispatchEvent(new Event('input',{bubbles:true}));
 };
 try{
   // Exercise onboarding with the isolated WebView profile on every run.
   if(!pop.open)showWelcome();
   assert($('guide')&&pop.open&&$('guide').textContent.includes('Skill Hub'),'guide');
   assert($('guide').scrollWidth<=$('guide').clientWidth,'guide width');
   action('start','studio');
   assert(page==='studio'&&!pop.open,'guide opens creative workspace');
   action('settings');
   pop.querySelector('[data-act="welcome"]').click();
   assert($('guide')&&pop.open,'reopen guide');
   action('start','all');
   const initialUpkeep={...upkeep};
   action('maintenance');
   assert($('upkeep').textContent.includes('3.1.1'),'maintenance version');
   // Simulate responses only. Never start a real maintenance job in a test.
   upkeep.current='check';
   maintenanceReply({action:'check',ok:true,latest:'3.2.0',available:true,message:'有更新'});
   assert(!!$('upkeep').querySelector('[data-val="update"]'),'update offered');
   upkeep.current='list';
   maintenanceReply({action:'list',ok:true,backups:['测试备份.zip']});
   assert($('backupName').value==='测试备份.zip','restore choices');
   Object.assign(upkeep,initialUpkeep);
   pop.close();
   await refreshStudio();
   const before=JSON.stringify(studio.selection);
   go('all');assert($('results').textContent.trim().length,'empty state');
   go('styles');assert($('results').textContent.trim().length,'gallery');
   go('studio');
   const topic='直接做一段短视频';
   for(const name of modes){
     const msg=guanliPrompt({topic,preference:name});
     assert(msg.includes('$guanli-skill')&&msg.includes('停下来等我回答')&&
       (msg.includes('先获准写稿')||msg.includes('先不制作')),name);
   }
   await openDirector();await directorAction('new');
   set('[data-d-project="title"]','雨停之前');
   set('[data-d-shot="title"]','窗边的雨');
   set('[data-d-shot="duration"]','4');
   set('[data-d-shot="visual"]','雨落在玻璃上，窗外撑起一把小黄伞。');
   await directorAction('add');
   set('[data-d-shot="title"]','第一次撑伞');
   set('[data-d-shot="duration"]','5');
   set('[data-d-shot="purpose"]','让观众看到孩子的第一次独立尝试。');
   set('[data-d-shot="visual"]','孩子踮起脚尖，自己撑开了黄色的伞。');
   set('[data-d-shot="camera"]','低机位中景，跟随伞面向上抬升。');
   await directorAction('add');
   set('[data-d-shot="title"]','并肩向前');
   set('[data-d-shot="duration"]','3');
   await directorAction('tab','script');
   set('[data-d-project="script"]','无旁白。孩子自己撑起雨伞，和家长并肩走进雨里。');
   await directorAction('tab','shots');
   await directorAction('save');
   const one=directorSnapshot();
   assert(one.id&&one.version===1&&one.shots.reduce((t,s)=>t+s.duration,0)===12,'board v1');
   await directorAction('focus','1');
   set('[data-d-shot="visual"]','仅改第二镜');
   await directorAction('save');
   assert(directorSnapshot().version===2&&directorSnapshot().shots[1].visual==='仅改第二镜','shot revision');
   await directorAction('history','1');await directorAction('restore');
   await openDirector(one.id);await directorAction('focus','1');
   const last=directorSnapshot();
   assert(last.version===3&&JSON.stringify(last.shots)===JSON.stringify(one.shots),'version history');
   await directorAction('copy');
   assert($('advice').value.includes(one.id)&&$('advice').value.includes('不授权'),'handoff');
   pop.close();$('toast').textContent='';
   assert(before===JSON.stringify(studio.selection),'global selection');
   return {passed:true,guide:true,maintenanceUI:true,skills:rows.length,modes:modes.length,shots:last.shots.length,version:last.version};
 }catch(e){return {passed:false,error:e.stack}}
}
