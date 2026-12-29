using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

// These are the two known local pages with selection adapters. No page receives
// a host object, the main app's message channel, or a path supplied in a prompt.
static class OriginalView {
    public static async Task<string[]> Pick(Form owner, string kind, string file, string[] current,
            Dictionary<string,string> allowed, string profile, bool test, Action<bool,string> report) {
        if(kind!="code" && kind!="mg")throw new ArgumentException("未接入这个原版页面");
        if(!File.Exists(file))throw new FileNotFoundException("找不到风格库原版页面，请检查安装目录。",file);
        if(allowed.Count==0)throw new InvalidOperationException("此页面没有可用的风格编号。");

        // Do not start a modal message loop in a WebView2 callback.
        await Task.Yield();
        using(var win=new Picker(owner, kind, file, current, allowed, profile, test, report)){
            var done=new TaskCompletionSource<bool>();
            win.FormClosed+=(s,e)=>done.TrySetResult(true);
            bool enabled=owner.Enabled;
            try {
                win.Show(owner);
                if(!test && !owner.IsDisposed)owner.Enabled=false;
                await done.Task;
                await Task.Yield();
            } finally {
                if(!owner.IsDisposed){
                    owner.Enabled=enabled;
                    if(!test && enabled)owner.Activate();
                }
            }
            if(win.Failure!=null)throw win.Failure;
            return win.Result;
        }
    }

    sealed class Picker:Form {
        readonly WebView2 browser=new WebView2();
        readonly JavaScriptSerializer json=new JavaScriptSerializer();
        readonly Timer timer=new Timer{Interval=350};
        readonly Label count=new Label{Dock=DockStyle.Fill,TextAlign=ContentAlignment.MiddleLeft,Text="正在读取本地风格…"};
        readonly Button accept=new Button{Text="同步到 Skill Hub",Enabled=false,Dock=DockStyle.Right,Width=146,
            FlatStyle=FlatStyle.Flat,BackColor=Color.FromArgb(0,105,220),ForeColor=Color.White};
        readonly string kind, file, profile, origin;
        readonly Dictionary<string,string> allowed;
        readonly string[] initial;
        readonly bool test;
        bool ready, reading, closing, media;
        public string[] Result;
        public Exception Failure;

        public Picker(Form owner, string kind, string file, string[] current,
                Dictionary<string,string> allowed, string profile, bool test, Action<bool,string> report) {
            this.kind=kind; this.file=file; this.test=test;
            this.allowed=allowed; this.profile=profile+"-gallery";
            origin="https://"+kind+".skill-gallery.local/";
            initial=(current??new string[0]).Where(allowed.ContainsKey).Distinct().ToArray();
            Text=(kind=="code"?"代码动画 · 风格挑选":"MG 动效 · 风格挑选")+"  ·  Skill Hub";
            Icon=owner.Icon;
            StartPosition=FormStartPosition.CenterParent;
            AutoScaleMode=AutoScaleMode.Dpi;
            AutoScaleDimensions=new SizeF(96,96);
            ClientSize=new Size(1200,800);
            MinimumSize=new Size(500,360);
            Font=new Font("Microsoft YaHei UI",10);
            BackColor=Color.FromArgb(245,245,247);
            ForeColor=Color.FromArgb(29,29,31);
            if(test){Opacity=0;ShowInTaskbar=false;}
            var bar=new Panel{Dock=DockStyle.Top,Height=58,Padding=new Padding(12,10,12,10)};
            var back=new Button{Text="‹  返回",Dock=DockStyle.Left,Width=85,FlatStyle=FlatStyle.Flat,
                ForeColor=Color.FromArgb(0,92,190)};
            back.FlatAppearance.BorderSize=0;
            accept.FlatAppearance.BorderSize=0;
            back.Click+=(s,e)=>Close();
            accept.Click+=async (s,e)=>await Confirm();
            count.Padding=new Padding(12,0,0,0);
            count.AutoEllipsis=true;
            bar.Controls.Add(count);bar.Controls.Add(back);bar.Controls.Add(accept);
            browser.Dock=DockStyle.Fill;
            Controls.Add(browser);Controls.Add(bar);
            timer.Tick+=async (s,e)=>{
                if(!ready||reading||closing)return;
                reading=true;
                try{
                    var ids=await Read();
                    if(!closing)count.Text="已选 "+ids.Length+" 项"+(kind=="mg"?"   ·   点击影片标题旁的按钮选择风格":"");
                }catch(Exception ex){Fail(ex);}
                finally{reading=false;}
            };
            FormClosing+=(s,e)=>{closing=true;timer.Stop();};
            FormClosed+=(s,e)=>timer.Dispose();
            Shown+=async (s,e)=>{
                try{
                    var load=LoadPage();
                    if(await Task.WhenAny(load,Task.Delay(test?20000:35000))!=load)
                        throw new TimeoutException("风格页面打开超时。");
                    await load;
                    if(closing)return;
                    ready=true;accept.Enabled=true;
                    report(media,kind=="code"?
                        (media?"代码动画原版页可勾选，已抽查参考静帧可读。":"代码动画原版页可勾选，未确认参考图正常显示。"):
                        (media?"MG 原版页可勾选，首个样片已有可解码画面。未测试整段播放或声音。":"MG 原版页可勾选，未确认首个视频画面可解码。"));
                    count.Text="已选 "+initial.Length+" 项";
                    if(test)await Confirm();
                    else timer.Start();
                }catch(Exception ex){Fail(ex);}
            };
        }

        void Fail(Exception ex){
            if(closing)return;
            Failure=ex;Close();
        }
        async Task LoadPage(){
            var env=await CoreWebView2Environment.CreateAsync(null,profile);
            if(closing)return;
            await browser.EnsureCoreWebView2Async(env);
            if(closing)return;
            var core=browser.CoreWebView2;
            core.Settings.IsWebMessageEnabled=false;
            core.Settings.AreHostObjectsAllowed=false;
            core.Settings.AreDefaultContextMenusEnabled=false;
            core.Settings.AreDevToolsEnabled=false;
            core.Settings.IsStatusBarEnabled=false;
            core.SetVirtualHostNameToFolderMapping(new Uri(origin).Host,Path.GetDirectoryName(file),
                CoreWebView2HostResourceAccessKind.Deny);
            var address=origin+Uri.EscapeDataString(Path.GetFileName(file))+(kind=="mg"?"?lang=zh":"");
            var target=new Uri(address);
            core.NavigationStarting+=(s,e)=>{
                Uri u;
                if(!Uri.TryCreate(e.Uri,UriKind.Absolute,out u)||!target.Equals(u))e.Cancel=true;
            };
            core.FrameNavigationStarting+=(s,e)=>e.Cancel=true;
            core.NewWindowRequested+=(s,e)=>e.Handled=true;
            core.DownloadStarting+=(s,e)=>e.Cancel=true;
            core.PermissionRequested+=(s,e)=>e.State=CoreWebView2PermissionState.Deny;
            core.AddWebResourceRequestedFilter("*",CoreWebView2WebResourceContext.All);
            core.WebResourceRequested+=(s,e)=>{
                if(!e.Request.Uri.StartsWith(origin,StringComparison.OrdinalIgnoreCase))
                    e.Response=env.CreateWebResourceResponse(null,403,"Local only","Content-Length: 0");
            };
            // Native code gallery uses localStorage. Scope it to this one tab,
            // so closing without confirming leaves both libraries unchanged.
            var setup="if(location.origin+'/'==="+json.Serialize(origin)+"){"+
                "Object.defineProperty(window,'localStorage',{value:sessionStorage});"+
                "localStorage.setItem('fy-styles-picks-v1',JSON.stringify("+json.Serialize(initial)+"));}";
            await core.AddScriptToExecuteOnDocumentCreatedAsync(setup);
            if(closing)return;
            var loaded=new TaskCompletionSource<bool>();
            core.DOMContentLoaded+=(s,e)=>loaded.TrySetResult(true);
            core.NavigationCompleted+=(s,e)=>{if(!e.IsSuccess)loaded.TrySetResult(false);};
            FormClosed+=(s,e)=>loaded.TrySetResult(false);
            core.Navigate(address);
            if(!await loaded.Task)throw new IOException("原版风格页未能打开。");
            await Task.Yield();
            if(closing)return;
            var script="((kind,allowed,initial,test)=>{"+Adapter+"})("+
                json.Serialize(kind)+","+json.Serialize(allowed)+","+json.Serialize(initial)+","+(test?"true":"false")+")";
            var result=await core.ExecuteScriptAsync(script);
            if(result!="true")throw new InvalidOperationException("页面结构与选择器不匹配，请在统一风格库中选择。");
            // MG sets preload=none. Ask only the first player for data. Never
            // press play or change the user's sound, position, or selection.
            if(closing)return;
            if(kind=="mg")await core.ExecuteScriptAsync(@"(()=>{
                const player=document.querySelector('section.film video');
                if(player&&player.paused&&!player.readyState){
                    player.preload='auto';
                    player.load();
                }
            })()");
            string probe=kind=="code"?
                @"Array.from(document.querySelectorAll('#grid .card img')).slice(0,6)
                    .some(img=>img.complete&&img.naturalWidth>0&&img.naturalHeight>0)":
                @"(()=>{const v=document.querySelector('section.film video');
                    return !!v&&!v.error&&v.readyState>=2&&v.videoWidth>0&&v.videoHeight>0;})()";
            for(int i=0;i<36&&!closing;i++){
                if(await core.ExecuteScriptAsync(probe)=="true"){media=true;break;}
                await Task.Delay(100);
            }
        }
        async Task<string[]> Read(){
            var raw=await browser.CoreWebView2.ExecuteScriptAsync("window.__selectedStyles()");
            if(raw.Length>65536)throw new InvalidOperationException("页面返回的数据过长。");
            var ids=json.Deserialize<string[]>(raw);
            if(ids==null || ids.Any(id=>id==null||!allowed.ContainsKey(id)))
                throw new InvalidOperationException("风格编号无效，已保留原选择。");
            return ids.Distinct().ToArray();
        }
        async Task Confirm(){
            if(!ready||closing)return;
            ready=false;accept.Enabled=false;timer.Stop();
            try{
                var ids=await Read();
                if(closing)return;
                if(test&&(!ids.Contains(kind=="code"?"A2":"V1")||initial.Except(ids).Any()))
                    throw new InvalidOperationException("勾选未生效或原选择丢失。");
                Result=ids;Close();
            }catch(Exception ex){Fail(ex);}
        }
        const string Adapter=@"
            const inputs=new Map(), ids=Object.keys(allowed);
            if(kind==='code'){
                for(const card of document.querySelectorAll('#grid .card')){
                    const id=card.id.slice(2), box=card.querySelector('input[type=checkbox]');
                    if(!box)continue;
                    if(!Object.hasOwn(allowed,id)){
                        box.disabled=true;
                        box.closest('label').title='没有可用的提示词';
                    }else inputs.set(id,box);
                }
                window.__selectedStyles=()=>JSON.parse(localStorage.getItem('fy-styles-picks-v1')||'[]')
                    .filter(id=>inputs.get(id)?.checked);
            }else{
                const chosen=new Set(initial);
                for(const id of ids){
                    const section=document.getElementById(allowed[id]);
                    if(!section?.matches('section.film'))continue;
                    const head=section.querySelector('.head'), btn=document.createElement('button');
                    if(!head)continue;
                    btn.type='button';
                    btn.style.cssText='font-size:15px;font-weight:600;min-height:40px;min-width:118px;align-self:center';
                    const draw=()=>{
                        btn.className=chosen.has(id)?'btn ok':'btn';
                        btn.textContent=(chosen.has(id)?'✓ 已选 ':'＋ 选入 ')+id;
                        btn.setAttribute('aria-pressed',String(chosen.has(id)));
                    };
                    btn.addEventListener('click',()=>{if(!chosen.delete(id))chosen.add(id);draw()});
                    head.appendChild(btn);draw();inputs.set(id,btn);
                }
                window.__selectedStyles=()=>Array.from(chosen);
            }
            if(!inputs.size||initial.some(id=>!inputs.has(id)||!__selectedStyles().includes(id)))return false;
            if(test){
                const target=kind==='code'?'A2':'V1', box=inputs.get(target);
                if(!box)return false;
                if(__selectedStyles().includes(target))box.click();
                box.click();
                return __selectedStyles().includes(target)&&(kind==='code'?box.checked:box.getAttribute('aria-pressed')==='true');
            }
            return true;
        ";
    }
}
