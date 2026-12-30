'use strict';
// The release contains no media packs. Resolve examples against the current
// scanner snapshot, so a refreshed or removed package never leaves dead URLs.
function localExample(item){
 const local=db.examples?.[item.all?item.title:item.slug];
 if(local?.filename){
   const path='examples/'+encodeURIComponent(local.filename);
   return {title:local.label,...(/\.(mp4|webm)$/i.test(local.filename)?{video:path}:{image:path})};
 }
 const slugs=new Set((item.all||[item]).map(x=>x.slug));
 const hits=catalogue().filter(x=>x.available&&(x.image||x.video)&&x.sources.some(s=>slugs.has(s)));
 return hits.find(x=>x.video)||hits.find(x=>!x.crop)||hits[0];
}
const mediaStore = new Promise((resolve,reject)=>{
 const open=indexedDB.open('skillhub-examples',1);
 open.onupgradeneeded=()=>open.result.createObjectStore('files');
 open.onsuccess=()=>resolve(open.result);
 open.onerror=()=>reject(open.error);
});
async function personalMedia(id,operation='get',value){
 const db=await mediaStore;
 return new Promise((resolve,reject)=>{
   const tx=db.transaction('files',operation==='get'?'readonly':'readwrite');
   const store=tx.objectStore('files');
   const req=operation==='put'?store.put(value,id):store[operation](id);
   tx.oncomplete=()=>resolve(req.result);
   tx.onabort=()=>reject(tx.error);
 });
}
let fileURL='',mediaRevision=0;
function releaseMedia(){
 mediaRevision++;
 if(fileURL)URL.revokeObjectURL(fileURL);
 fileURL='';
}
function showFullImage(){
 const im=$('exampleArea')?.querySelector('img');
 if(!im)return;
 modal(im.alt,'<img class="largeExample" alt="'+esc(im.alt)+'" src="'+esc(im.src)+'">');
 pop.classList.add('imageViewer');
}
async function showMedia(item){
 releaseMedia();
 const rev=mediaRevision;
 const area=$('exampleArea');
 const sample=localExample(item);
 let file;
 try{file=await personalMedia(item.id)}catch{if(rev===mediaRevision)toast('无法读取个人示例')}
 if(rev!==mediaRevision||!area)return;
 const input='<input id="attachExample" type="file" hidden accept="image/png,image/jpeg,image/webp,image/gif,video/mp4,video/webm">';
 const add=button('attach',file?'替换':sample?'更换示例':'添加图片或视频',file||sample?'':'plus','tiny');
 if(!file&&!sample){
   area.innerHTML=input+add;
   return;
 }
 const url=file?(fileURL=URL.createObjectURL(file)):(sample.video||sample.image);
 const label=file?file.name:sample.title;
 const video=file?file.type.startsWith('video/'):!!(sample.video&&!/\.gif$/i.test(sample.video));
 const visual=video?'<video src="'+esc(url)+'" controls playsinline preload="metadata" aria-label="'+esc(label)+'"></video>':
   !file&&sample.crop?'<button data-act="gl-detail" data-val="'+esc(sample.id)+'" class="zoom" title="查看样片">'+artwork(sample)+'</button>':
   '<button data-act="zoom" class="zoom" title="点击放大"><img alt="'+esc(label)+'" src="'+esc(url)+'"></button>';
 const remove=file?button('removeExample',sample?'恢复示例':'移除','','tiny'):'';
 area.innerHTML=input+'<figure>'+visual+'<figcaption><span class="ell" title="'+esc(label)+'">'+esc(label)+'</span>'+add+remove+'</figcaption></figure>';
 const el=area.querySelector('img,video');
 el.addEventListener('error',()=>{
   if(rev===mediaRevision)(el.closest('.zoom')||el).replaceWith('无法预览此文件');
 });
}
async function attachFile(file){
 const item=inspected();
 if(!item||!file)return;
 if(!['image/png','image/jpeg','image/webp','image/gif','video/mp4','video/webm'].includes(file.type))return toast('请选择 PNG、JPG、WebP、GIF、MP4 或 WebM');
 if(!file.size||file.size>100*1024*1024)return toast('请选择非空且不超过 100 MB 的文件');
 try{
   await personalMedia(item.id,'put',file);
   if(inspected()?.id===item.id)showMedia(item);
 }catch{toast('示例未能保存，请检查可用空间')}
}
async function removeExample(){
 const item=inspected();
 if(!item||!confirm('从此处移除自定义示例？原始文件会保留。'))return;
 try{
   await personalMedia(item.id,'delete');
   if(inspected()?.id===item.id)showMedia(item);
 }catch{toast('移除失败，请重试')}
}
