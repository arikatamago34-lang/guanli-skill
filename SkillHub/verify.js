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
   assert($('upkeep').textContent.includes('4.0.0'),'maintenance version');
   // Simulate responses only. Never start a real maintenance job in a test.
   upkeep.current='check';
   maintenanceReply({action:'check',ok:true,latest:'4.1.0',available:true,message:'有更新'});
   assert(!!$('upkeep').querySelector('[data-val="update"]'),'update offered');
   upkeep.current='list';
   maintenanceReply({action:'list',ok:true,backups:['测试备份.zip']});
   assert($('backupName').value==='测试备份.zip','restore choices');
   Object.assign(upkeep,initialUpkeep);
   pop.close();
   await refreshStudio();
   await openDiscovery('search');
   assert($('discovery')&&$('findQuery')&&$('findRepo'),'discovery');
   await discoveryAction('settings');
   assert(pop.open&&$('findProfile')&&$('findWeekly'),'privacy controls');
   pop.close();
   for(const tab of ['history','queue','media','updates','topic']){
     await discoveryAction('tab',tab);
     assert($('discovery')&&$('discovery').textContent.trim(),'discovery '+tab);
   }
   set('#findQuery','直接做一个视频');
   await discoveryAction('search');
   assert($('discovery').textContent.includes('全文')||$('discovery').textContent.includes('文章'),'video before search');
   const before=JSON.stringify(studio.selection);
   go('all');assert($('results').textContent.trim().length,'empty state');
   go('styles');assert($('results').textContent.trim().length,'gallery');
   go('studio');
   const topic='直接做一段短视频';
   set('#glTopic',topic);
   await studioAction('recommend');
   assert(advice?.articleRequired&&$('glArticle')&&!document.querySelector('.glTile'),'conversation first');
   await studioAction('handoff');
   assert($('advice').value.includes(topic)&&$('advice').value.includes('当前对话的 GPT')&&!$('advice').value.includes('参考风格 ·'),'article handoff');
   pop.close();
   await studioAction('afterArticle');
   assert(advice?.counts&&!$('glArticle'),'adaptation');
   set('#glTopic','新的短片选题');
   assert(!advice&&!document.querySelector('.glTile'),'new topic clears advice');
   await studioAction('recommend');
   assert(advice?.articleRequired,'no stored approval');
   for(const name of modes){
     const msg=guanliPrompt({topic,preference:name});
     assert(msg.includes('$guanli-skill')&&msg.includes('停下来等我回答')&&
       msg.includes('当前对话的 GPT')&&msg.includes('明确确认全文后')&&
       msg.includes('先获准写稿')&&msg.includes('审稿后另行批准'),name);
   }
   await openDirector();await directorAction('new');
   set('[data-d-project="title"]','雨停之前');
   assert(directorSnapshot().shots.length===0&&$('dArticle'),'article tab without shots');
   set('[data-d-project="article"]','雨停之前\n\n雨下起来的时候，妈妈已经把大伞撑开了。小满却站在门口，怀里紧紧抱着那把黄色的小伞。\n\n“走吧，快迟到了。”妈妈伸手去拿，小满往后退了一步。“我想自己来。”\n\n伞扣很紧。小满推了两次，伞骨刚张开又弹了回来。妈妈看了看表，把手伸到一半，停住了。她想起昨晚，小满坐在玄关，翻来覆去地练习收伞。原来他一直在等这场雨。\n\n她把大伞往门口挪了挪，替他挡住斜吹进来的雨。第三次，黄伞终于撑开了。\n\n两把伞一前一后走进雨里。到了路口，小满停下来，把小黄伞往妈妈那边斜了斜。');
   set('[data-d-project="thesis"]','给孩子一次自己尝试的机会，也给他一点失败的时间。');
   set('[data-d-project="discussion"]','妈妈为什么愿意等？补上前一晚练习收伞的细节。结尾把伞斜过去，回应妈妈替他挡雨的动作。');
   await directorAction('save');
   const textOnly=directorSnapshot();
   assert(textOnly.version===1&&textOnly.article.includes('路口')&&!textOnly.shots.length,'save article');
   await directorAction('copy');
   assert($('advice').value.includes(textOnly.id)&&$('advice').value.includes('确认全文')&&!$('advice').value.includes('镜头编号'),'article only');
   pop.close();
   await directorAction('add');
   set('[data-d-shot="source"]','开头 · 小满抱着黄伞站在门口。');
   set('[data-d-shot="title"]','门口的雨');
   set('[data-d-shot="duration"]','4');
   set('[data-d-shot="visual"]','雨落在门口，妈妈撑开大伞。小满紧抱还没打开的黄伞。');
   await directorAction('add');
   set('[data-d-shot="title"]','第一次撑伞');
   set('[data-d-shot="duration"]','5');
   set('[data-d-shot="source"]','第三至四段 · 妈妈伸手又停住。第三次，黄伞终于撑开了。');
   set('[data-d-shot="purpose"]','妈妈看见孩子的坚持，给了他再试一次的时间。');
   set('[data-d-shot="visual"]','伞扣两次弹回。妈妈看表，伸出的手停住了。她挪过大伞挡雨，小满终于撑开黄伞。');
   set('[data-d-shot="camera"]','低机位中景，跟随伞面向上抬升。');
   await directorAction('add');
   set('[data-d-shot="title"]','并肩向前');
   set('[data-d-shot="duration"]','3');
   set('[data-d-shot="source"]','末段 · 小满把伞斜向妈妈。');
   set('[data-d-shot="visual"]','两把伞停在路口。小满将小黄伞向妈妈倾斜。');
   await directorAction('tab','script');
   set('[data-d-project="script"]','无旁白。小满推了两次伞扣，都没成功。妈妈收回手，把大伞挪过去挡雨。黄伞终于撑开。走到路口，小满把伞斜向妈妈。');
   await directorAction('tab','shots');
   await directorAction('save');
   const one=directorSnapshot();
   assert(one.id&&one.version===2&&one.shots.reduce((t,s)=>t+s.duration,0)===12,'board v2');
   await directorAction('focus','1');
   set('[data-d-shot="visual"]','仅改第二镜');
   await directorAction('save');
   assert(directorSnapshot().version===3&&directorSnapshot().shots[1].visual==='仅改第二镜','shot revision');
   await directorAction('history','2');await directorAction('restore');
   await openDirector(one.id);await directorAction('focus','1');
   const last=directorSnapshot();
   assert(last.version===4&&last.article===textOnly.article&&last.thesis===textOnly.thesis&&last.discussion===textOnly.discussion&&last.shots[0].source.includes('黄伞')&&JSON.stringify(last.shots)===JSON.stringify(one.shots),'version history');
   await directorAction('copy');
   assert($('advice').value.includes(one.id)&&$('advice').value.includes('不授权'),'handoff');
   pop.close();$('toast').textContent='';
   assert(before===JSON.stringify(studio.selection),'global selection');
   return {passed:true,discovery:true,article:true,guide:true,maintenanceUI:true,skills:rows.length,modes:modes.length,shots:last.shots.length,version:last.version};
 }catch(e){return {passed:false,error:e.stack}}
}
