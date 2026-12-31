using System;
using System.IO;
using System.Diagnostics;
using System.Drawing;
using System.Linq;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using System.Runtime.InteropServices;
using System.Web.Script.Serialization;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

[assembly:System.Reflection.AssemblyVersion("4.0.0.0")]
[assembly:System.Reflection.AssemblyProduct("Skill Hub")]

partial class Hub:Form {
    static readonly string root = AppDomain.CurrentDomain.BaseDirectory;
    static bool verify, smoke, mini;
    static readonly string profile = Path.Combine(root,"data");
    readonly WebView2 web = new WebView2();
    readonly JavaScriptSerializer json = new JavaScriptSerializer {MaxJsonLength=16000000};
    bool docked, hot, busy;
    Rectangle normal;
    bool wasMax;
    NotifyIcon tray;
    const string origin = "https://skillhub.local/";
    [DllImport("user32.dll")] static extern bool RegisterHotKey(IntPtr window,int id,uint mods,uint key);
    [DllImport("user32.dll")] static extern bool UnregisterHotKey(IntPtr window,int id);
    [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr context);
    [DllImport("user32.dll",CharSet=CharSet.Unicode)] static extern IntPtr FindWindow(string cls,string title);
    [DllImport("user32.dll")] static extern bool PostMessage(IntPtr hwnd,int msg,int a,int b);
    const string title = "Skill Hub 4.0  ·  技能管理中心";
    [STAThread] static int Main(string[] args) {
        smoke=args.Contains("--smoke"); verify=smoke||args.Contains("--verify"); mini=args.Contains("--mini");
        if(!verify&&args.Length==2&&args[0]=="--studio")firstView=args[1];
        try {
            SetProcessDpiAwarenessContext(new IntPtr(-4));
            Application.EnableVisualStyles();
            bool first;
            using(var mutex=new Mutex(true,"Local\\SkillHub3Portable"+(verify?"Test":""),out first)){
                if(!first) {
                    if(verify)return 2;
                    var existing=FindWindow(null,title);
                    if(firstView!=null)Forward(existing,firstView);
                    else PostMessage(existing,0x8041,mini?1:0,0);
                    return 0;
                }
                Directory.CreateDirectory(profile);
                Application.Run(new Hub());
            }
            return Environment.ExitCode;
        } catch(Exception e){ Error(e);return 1;}
    }
    static void Error(Exception e){
        Environment.ExitCode=1;
        if(verify)File.WriteAllText(Path.Combine(root,"verify.log"),e.ToString());
        else MessageBox.Show(e.Message,"Skill Hub",MessageBoxButtons.OK,MessageBoxIcon.Error);
    }
    Hub(){
        Text=verify?title+" [test]":title;
        Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        BackColor=Color.FromArgb(245,245,247);
        StartPosition=FormStartPosition.Manual;
        var screen=Screen.PrimaryScreen.WorkingArea;
        double factor=ScaleFactor();
        MinimumSize=new Size(348,400);
        var w=Math.Min(screen.Width,(int)(1260*factor));
        var h=Math.Min(screen.Height,(int)(850*factor));
        Bounds=new Rectangle(screen.X+(screen.Width-w)/2,screen.Y+(screen.Height-h)/2,w,h);
        web.Dock=DockStyle.Fill;Controls.Add(web);
        if(verify) {Opacity=0;ShowInTaskbar=false;}
        Shown+=async (s,e)=>{
            try{
                if(!verify){
                    hot=RegisterHotKey(Handle,11,0x4003,(uint)Keys.K);
                    tray=new NotifyIcon {Icon=Icon,Visible=true,Text="Skill Hub"};
                    tray.DoubleClick+=(a,b)=>Reveal(false);
                    var menu=new ContextMenuStrip();
                    menu.Items.Add("技能中心",null,(a,b)=>Reveal(false));
                    menu.Items.Add("置顶侧栏",null,(a,b)=>Reveal(true));
                    menu.Items.Add("退出",null,(a,b)=>Close());
                    tray.ContextMenuStrip=menu;
                }
                if(mini) DockRight(true);
                var env=await CoreWebView2Environment.CreateAsync(null,Path.Combine(profile,verify?"test-view":"view"));
                await web.EnsureCoreWebView2Async(env);
                var core=web.CoreWebView2;
                core.SetVirtualHostNameToFolderMapping("skillhub.local",Path.Combine(root,"ui"),CoreWebView2HostResourceAccessKind.Deny);
                core.Settings.AreDefaultContextMenusEnabled=false;
                core.Settings.AreDevToolsEnabled=false;
                core.Settings.IsStatusBarEnabled=false;
                core.NavigationStarting+=(a,b)=>{if(b.Uri!=origin+"index.html") b.Cancel=true;};
                core.NewWindowRequested+=(a,b)=>b.Handled=true;
                core.WebMessageReceived+=Receive;
                if(!verify)WatchResources();
                core.Navigate(origin+"index.html");
            } catch(Exception ex){Error(ex);Close();}
        };
        FormClosed+=(s,e)=>{if(hot)UnregisterHotKey(Handle,11);if(tray!=null)tray.Dispose();};
    }
    // Poll for atomic changes made by the CLI, without running any downloaded code.
    void WatchResources(){
        var timer=new System.Windows.Forms.Timer{Interval=1400};
        var marker=Path.Combine(studioFolder,"resources.json");
        var queue=Path.Combine(studioFolder,"discovery.json");
        var lastQueue=File.GetLastWriteTimeUtc(queue);
        var last=File.GetLastWriteTimeUtc(marker);
        timer.Tick+=(s,e)=>{
            if(!loaded||busy)return;
            var stamp=File.GetLastWriteTimeUtc(marker);
            var changed=File.GetLastWriteTimeUtc(queue);
            if(stamp==last){
                if(changed!=lastQueue)Send(new{type="queueChanged"});
                lastQueue=changed;
                return;
            }
            lastQueue=changed;
            last=stamp;
            Send(new{type="resourceChanged"});
        };
        FormClosed+=(s,e)=>timer.Dispose();
        timer.Start();
    }
    double ScaleFactor(){using(var g=CreateGraphics())return g.DpiX/96.0;}
    void Reveal(bool side){
        Show();if(WindowState==FormWindowState.Minimized)WindowState=FormWindowState.Normal;
        DockRight(side);Activate();web.Focus();
        Send(new {type="focus"});
    }
    protected override void WndProc(ref Message m){
        if(m.Msg==0x4a && !verify){OnViewMessage(ref m);return;}
        if(m.Msg==0x0312){if(Visible && docked && WindowState!=FormWindowState.Minimized) Hide();else Reveal(true);}
        if(m.Msg==0x8041)Reveal(m.WParam.ToInt32()==1);
        base.WndProc(ref m);
    }
    void DockRight(bool side){
        if(side!=docked){
            var screen=Screen.FromControl(this).WorkingArea;
            if(side){
                wasMax=WindowState==FormWindowState.Maximized;
                WindowState=FormWindowState.Normal;normal=Bounds;
                var w=(int)(416*ScaleFactor());
                Bounds=new Rectangle(screen.Right-w,screen.Top,w,screen.Height);
            }else { Bounds=normal;if(wasMax)WindowState=FormWindowState.Maximized; }
            TopMost=docked=side;
        }
        Send(new {type="mode",side=docked,hot=hot});
    }
    void Send(object data){
        if(!IsDisposed && web.CoreWebView2!=null)web.CoreWebView2.PostWebMessageAsJson(json.Serialize(data));
    }
    string bootstrapData, bootstrapRoots;
    async void Receive(object sender, CoreWebView2WebMessageReceivedEventArgs ev){
        if(ev.Source!=origin+"index.html")return;
        try{
            var msg=json.Deserialize<System.Collections.Generic.Dictionary<string,string>>(ev.WebMessageAsJson);
            var s=msg.ContainsKey("value")?msg["value"]:"";
            switch(msg["type"]){
            case "viewStatus":ViewStatus(s);break;
            case "viewReady":
                Guid ack;
                if(!verify&&Guid.TryParseExact(s,"N",out ack)){
                    Directory.CreateDirectory(studioFolder);
                    File.WriteAllText(Path.Combine(studioFolder,"last-open.txt"),ack.ToString("N"));
                }
                break;
            case "prefs":
                try{SyncPrefs(s);}catch(Exception ex){Send(new{type="notice",message="本地同步失败，请检查文件权限。"+ex.Message});}
                break;
            case "maintenance":if(!verify)await Maintain(s);break;
            case "studio":await StudioRequest(s);break;
            case "ready":loaded=true;ShowRequested();break;
            case "scan":
                if(busy)return;
                busy=true;
                try{
                    DockRight(docked);
                    var paths=json.Deserialize<string[]>(s);
                    if(paths.Any(p=>p.Contains("\"") || !Path.IsPathRooted(p)))throw new Exception("目录路径无效");
                    if(bootstrapData!=null && bootstrapRoots==s){
                        var warm=bootstrapData;
                        bootstrapData=null;bootstrapRoots=null;
                        Send(new {type="data",data=warm,verify=verify,prefsJson=ReadPrefs()});
                        break;
                    }
                    var input=json.Serialize(new{op="scan",extra=paths});
                    var result=await Task.Run(()=>RunRequest(input));
                    var mapped=MapCatalogue(result);
                    // WebView2 applies newly mapped media hosts on the next navigation.
                    // Bind before delivering the initial catalogue or any open requests.
                    if(!loaded && bootstrapData==null && mediaFolders.Count>0){
                        bootstrapData=mapped;bootstrapRoots=s;
                        web.CoreWebView2.Reload();
                        break;
                    }
                    bootstrapData=null;bootstrapRoots=null;
                    Send(new {type="data",data=mapped,verify=verify,prefsJson=ReadPrefs()});
                }finally{busy=false;}
                break;
            case "dock":DockRight(!docked);break;
            case "hide":if(hot)Hide();else WindowState=FormWindowState.Minimized;break;
            case "copy":
                if(!verify)Clipboard.SetText(s);
                Send(new {type="copied"});break;
            case "folder":
                using(var box=new FolderBrowserDialog{Description="添加技能所在文件夹",ShowNewFolderButton=false}){
                    if(box.ShowDialog(this)==DialogResult.OK)Send(new {type="folder",path=box.SelectedPath});
                }break;
            case "export":
                using(var save=new SaveFileDialog{FileName="SkillHub.json",Filter="JSON|*.json"}){
                    if(save.ShowDialog(this)==DialogResult.OK){File.WriteAllText(save.FileName,s);Send(new {type="saved"});}
                }break;
            case "test":
                if(smoke){if(!loaded)Environment.ExitCode=1;Close();}else if(verify)await Test();break;
            }
        } catch(Exception ex){
            if(verify){Error(ex);Close();}else Send(new {type="error",message=ex.Message});
        }
    }
    async Task Preview(string name){
        await Task.Delay(350);
        using(var f=File.Create(Path.Combine(root,name+".png")))
            await web.CoreWebView2.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,f);
    }
    async Task Test(){
        var core=web.CoreWebView2;
        await core.ExecuteScriptAsync(File.ReadAllText(Path.Combine(root,"verify.js")));
        var pending=core.CallDevToolsProtocolMethodAsync("Runtime.evaluate",
            "{\"expression\":\"verifyRelease()\",\"returnByValue\":true,\"awaitPromise\":true}");
        if(await Task.WhenAny(pending,Task.Delay(90000))!=pending)
            throw new TimeoutException("Skill Hub 验收超时。");
        var report=await pending;
        File.WriteAllText(Path.Combine(root,"verify.log"),report);
        var envelope=json.Deserialize<System.Collections.Generic.Dictionary<string,object>>(report);
        var result=envelope["result"] as System.Collections.Generic.Dictionary<string,object>;
        var value=result!=null && result.ContainsKey("value") ?
            result["value"] as System.Collections.Generic.Dictionary<string,object> : null;
        if(envelope.ContainsKey("exceptionDetails") || value==null ||
            !value.ContainsKey("passed") || !Boolean.TrueString.Equals(Convert.ToString(value["passed"])))
            Environment.ExitCode=1;
        await Preview("release");
        await core.ExecuteScriptAsync("directorAction('tab','article')");
        await Preview("article");
        await core.ExecuteScriptAsync("go('all')");
        await Preview("library");
        await core.ExecuteScriptAsync("openDiscovery('search')");
        await Task.Delay(1300);
        await Preview("discover");
        await core.ExecuteScriptAsync("go('all')");
        await core.ExecuteScriptAsync("showWelcome()");
        await Preview("welcome");
        await core.ExecuteScriptAsync("pop.close();Object.assign(upkeep,{message:'',latest:'',available:false,backups:[],listed:false});showMaintenance()");
        await Preview("maintenance");
        Close();
    }
}
