using System;
using System.IO;
using System.Diagnostics;
using System.Text;
using System.Linq;
using System.Collections.Generic;
using System.Threading.Tasks;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;

partial class Hub {
    static string firstView;
    static readonly string[] studioViews={"discover","studio","styles","code","mg","art","saved","preferences","history","director"};
    bool loaded;
    bool pickerActive;
    readonly Dictionary<string,string> code=new Dictionary<string,string>(), mg=new Dictionary<string,string>();
    readonly Dictionary<string,string> mediaFolders=new Dictionary<string,string>(StringComparer.OrdinalIgnoreCase);
    readonly Dictionary<string,string> pages=new Dictionary<string,string>();
    readonly Dictionary<string,string> pickerPages=new Dictionary<string,string>();
    static string studioFolder {get{return Path.Combine(profile,verify?"test-guanli":"guanli");}}
    [StructLayout(LayoutKind.Sequential)]
    struct Transfer {public IntPtr kind;public int length;public IntPtr text;}
    [DllImport("user32.dll",CharSet=CharSet.Unicode)]
    static extern IntPtr SendMessageTimeout(IntPtr target, int msg,IntPtr sender,ref Transfer transfer,int flags,int timeout,out IntPtr result);
    static void Forward(IntPtr handle,string token){
        if(handle==IntPtr.Zero||token.Length>32767)return;
        var data=new Transfer{kind=(IntPtr)0x5521,length=token.Length*2,text=Marshal.StringToHGlobalUni(token)};
        try{
            IntPtr status; SendMessageTimeout(handle,0x4a,IntPtr.Zero,ref data,2,4000,out status);
        }finally{Marshal.FreeHGlobal(data.text);}
    }
    void ShowRequested(){
        if(!loaded||String.IsNullOrEmpty(firstView))return;
        var s=firstView;firstView=null;
        try{
            var decoded=Encoding.UTF8.GetString(Convert.FromBase64String(s.Replace('-','+').Replace('_','/')));
            var a=json.Deserialize<Dictionary<string,object>>(decoded);
            if(!studioViews.Contains((string)a["view"]))return;
            Send(new{type="openStudio",request=a});
        }catch(Exception){Send(new{type="notice",message="无法识别打开请求，请从左侧进入技能管家。"});}
    }
    // Each launch receives its own acknowledgment. Do not conflate a loaded Hub
    // shell with a usable gallery or a correctly decoded preview.
    void ViewReceipt(string nonce,string view,bool ready,bool media,string evidence){
        Guid id;
        if(!Guid.TryParseExact(nonce,"N",out id)||!studioViews.Contains(view))return;
        string file=Path.Combine(studioFolder,"receipt-"+id.ToString("N")+".json");
        string temp=file+"."+Guid.NewGuid().ToString("N")+".tmp";
        evidence=evidence??"";
        if(evidence.Length>500)evidence=evidence.Substring(0,500);
        try{
            Directory.CreateDirectory(studioFolder);
            File.WriteAllText(temp,json.Serialize(new{view,ready,media=ready&&media,evidence}),new UTF8Encoding(false));
            if(File.Exists(file))File.Replace(temp,file,null);else File.Move(temp,file);
        }catch(Exception){
            try{File.Delete(temp);}catch(IOException){}catch(UnauthorizedAccessException){}
            Send(new{type="notice",message="无法写入本次打开结果，请检查数据目录。"});
        }
    }
    void ViewStatus(string raw){
        var status=json.Deserialize<Dictionary<string,object>>(raw);
        string view=(string)status["view"];
        bool ready=(bool)status["ready"];
        // Successful native picker loads are acknowledged by the picker itself.
        if(ready&&(view=="code"||view=="mg"))return;
        ViewReceipt((string)status["nonce"],view,ready,(bool)status["media"],(string)status["evidence"]);
    }
    void OnViewMessage(ref Message m){
        Transfer transfer=(Transfer)Marshal.PtrToStructure(m.LParam,typeof(Transfer));
        if(transfer.kind!=(IntPtr)0x5521||transfer.length<2||transfer.length>65534||transfer.length%2!=0)return;
        string token=Marshal.PtrToStringUni(transfer.text,transfer.length/2);
        BeginInvoke((Action)(()=>{firstView=token;Reveal(false);ShowRequested();}));
        m.Result=(IntPtr)1;
    }
    // Resolve once, from known absolute locations. Do not let Windows pick an
    // executable from a downloaded project directory or a relative PATH entry.
    static readonly Lazy<string> python=new Lazy<string>(FindPython);
    static bool AbsoluteFile(string file){
        return !String.IsNullOrWhiteSpace(file) && file.Length>=3 &&
            file[1]==':' && (file[2]=='\\' || file[2]=='/') && File.Exists(file);
    }
    static IEnumerable<string> CandidateInterpreters(){
        string configured=Environment.GetEnvironmentVariable("SKILLHUB_PYTHON");
        if(!String.IsNullOrWhiteSpace(configured)){
            yield return configured.Trim().Trim('"');
            yield break;
        }
        string hint=Path.Combine(root,"manager","python.txt");
        if(File.Exists(hint)){
            string known=File.ReadAllText(hint).Trim();
            if(AbsoluteFile(known) && Path.GetFileName(known).Equals("python.exe",StringComparison.OrdinalIgnoreCase))
                yield return known;
        }
        string local=Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
        string user=Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
        foreach(string prefix in new[]{Path.Combine(local,@"Programs\Python"),
            Environment.GetFolderPath(Environment.SpecialFolder.ProgramFiles)}){
            if(!Directory.Exists(prefix))continue;
            foreach(string folder in Directory.GetDirectories(prefix,"Python3*").OrderByDescending(s=>s))
                yield return Path.Combine(folder,"python.exe");
        }
        foreach(string segment in (Environment.GetEnvironmentVariable("PATH")??"").Split(';')){
            string folder=segment.Trim().Trim('"');
            if(!Directory.Exists(folder) || folder.EndsWith(@"\WindowsApps",StringComparison.OrdinalIgnoreCase))continue;
            yield return Path.Combine(folder,"python.exe");
        }
        yield return Path.Combine(user,@".cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe");
    }
    static string FindPython(){
        foreach(string candidate in CandidateInterpreters().Distinct(StringComparer.OrdinalIgnoreCase)){
            if(!AbsoluteFile(candidate))continue;
            string path=Path.GetFullPath(candidate);
            string folder=Path.GetDirectoryName(path);
            if(String.Equals(folder,root.TrimEnd('\\'),StringComparison.OrdinalIgnoreCase) ||
                String.Equals(folder,Environment.CurrentDirectory.TrimEnd('\\'),StringComparison.OrdinalIgnoreCase))continue;
            try{
                var probe=new ProcessStartInfo(path,
                    "-I -B -c \"import sqlite3,sys;sys.exit(0 if sys.version_info >= (3,12) else 1)\""){
                    WorkingDirectory=folder,CreateNoWindow=true,UseShellExecute=false};
                using(var p=Process.Start(probe)){
                    if(!p.WaitForExit(5000)){p.Kill();continue;}
                    if(p.ExitCode==0)return path;
                }
            }catch(System.ComponentModel.Win32Exception){}
        }
        throw new InvalidOperationException("未找到带 SQLite 的 Python 3.12 或更高版本。请安装 Python，或将 SKILLHUB_PYTHON 设为 python.exe 的绝对路径，再重新启动 Skill Hub。");
    }
    string RunRequest(string raw){
        var py=python.Value;
        var info=new ProcessStartInfo(py,"-I -B -X utf8 bridge.py --desktop"+(verify?" --verify":"")){
            WorkingDirectory=root,CreateNoWindow=true,UseShellExecute=false,RedirectStandardInput=true,
            RedirectStandardOutput=true,RedirectStandardError=true,StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8};
        using(var p=Process.Start(info)){
            var error=p.StandardError.ReadToEndAsync();
            var output=p.StandardOutput.ReadToEndAsync();
            var bytes=Encoding.UTF8.GetBytes(raw);
            p.StandardInput.BaseStream.Write(bytes,0,bytes.Length);
            p.StandardInput.Close();
            if(!p.WaitForExit(raw.Contains("\"discover\"")?230000:90000)){p.Kill();throw new TimeoutException("操作超时，请刷新列表并检查网络或目录。");}
            if(p.ExitCode!=0)throw new Exception(error.Result.Trim());
            return output.Result;
        }
    }
    void SyncPrefs(string raw){
        Directory.CreateDirectory(studioFolder);
        var file=Path.Combine(studioFolder,"hub.json");
        if(File.Exists(file)&&File.ReadAllText(file)==raw)return;
        var temp=file+"."+Guid.NewGuid().ToString("N")+".tmp";
        File.WriteAllText(temp,raw,new UTF8Encoding(false));
        if(File.Exists(file))File.Replace(temp,file,null);else File.Move(temp,file);
    }
    string Media(string path){
        if(String.IsNullOrEmpty(path)||!File.Exists(path))return "";
        var suffix=Path.GetExtension(path).ToLowerInvariant();
        if(!new[]{".png",".jpg",".jpeg",".webp",".gif",".mp4",".webm"}.Contains(suffix))return "";
        var folder=Path.GetDirectoryName(path);
        string host;
        if(!mediaFolders.TryGetValue(folder,out host)){
            host="media"+mediaFolders.Count+".hub-media.local";
            web.CoreWebView2.SetVirtualHostNameToFolderMapping(host,folder,CoreWebView2HostResourceAccessKind.DenyCors);
            mediaFolders[folder]=host;
        }
        return "https://"+host+"/"+Uri.EscapeDataString(Path.GetFileName(path));
    }
    string MapCatalogue(string raw){
        var data=json.Deserialize<Dictionary<string,object>>(raw);
        code.Clear();mg.Clear();pages.Clear();pickerPages.Clear();
        foreach(Dictionary<string,object> s in (System.Collections.IEnumerable)data["styles"]){
            string id=(string)s["id"],entry=(string)s["entry"];
            var sources=((System.Collections.IEnumerable)s["sources"]).Cast<string>();
            if((bool)s["available"]){
                if(sources.Contains("code-animation-prompts"))code[id]="";
                if(s.ContainsKey("mgSlug"))mg[id]=(string)s["mgSlug"];
            }
            if(!String.IsNullOrEmpty(entry)&&new[]{".html",".htm"}.Contains(Path.GetExtension(entry).ToLowerInvariant())){
                pages[id]=entry;
                if(sources.Contains("code-animation-prompts") && Path.GetFileName(entry)=="风格挑选.html")
                    pickerPages["code"]=entry;
                if(s.ContainsKey("mgSlug") && sources.Contains("mg-styles-15") && Path.GetFileName(entry)=="index.html")
                    pickerPages["mg"]=entry;
            }
            s["wall"]=Media(entry);
            s["image"]=Media((string)s["image"]);
            s["video"]=Media((string)s["video"]);
            s["entry"]=pages.ContainsKey(id);
        }
        return json.Serialize(data);
    }
    async Task StudioRequest(string raw){
        var req=json.Deserialize<Dictionary<string,object>>(raw);
        string rid=(string)req["rid"],op=(string)req["op"];
        try{
            if(op=="original"){
                var kind=(string)req["kind"];
                var nonce=req.ContainsKey("nonce")?(string)req["nonce"]:null;
                bool notified=false;
                try{
                    if(pickerActive)throw new Exception("已有风格页打开，请先在该页面同步或返回。");
                    pickerActive=true;
                    try{
                        string[] selected=((System.Collections.IEnumerable)req["styles"]).Cast<string>().ToArray();
                        string file;
                        if(!pickerPages.TryGetValue(kind,out file))
                            throw new FileNotFoundException("未找到对应的本地样片库，请检查技能安装并重新扫描。");
                        var ids=await OriginalView.Pick(this,kind,file,selected,kind=="code"?code:mg,Path.Combine(profile,verify?"test-view":"view"),verify,
                            (media,evidence)=>{
                                ViewReceipt(nonce,kind,true,media,evidence);
                                notified=true;
                            });
                        if(!notified)ViewReceipt(nonce,kind,false,false,"页面在加载完成前已关闭。");
                        Send(new{type="studio",rid,data=new{chosen=ids}});
                    }finally{pickerActive=false;}
                }catch(Exception ex){
                    if(!notified)ViewReceipt(nonce,kind,false,false,ex.Message);
                    throw;
                }
                return;
            }
            if(op=="page"){
                string file;
                if(!pages.TryGetValue((string)req["id"],out file)||!File.Exists(file))throw new Exception("请先刷新目录");
                if(!verify)Process.Start(new ProcessStartInfo(file){UseShellExecute=true});
                Send(new{type="studio",rid,data=true});
                return;
            }
            if(op=="visitResource"){
                var input=json.Serialize(new{op="discover",action="visit",id=(string)req["id"],field=(string)req["field"]});
                var link=await Task.Run(()=>RunRequest(input));
                var dest=json.Deserialize<Dictionary<string,string>>(link)["url"];
                Uri uri;
                if(!Uri.TryCreate(dest,UriKind.Absolute,out uri)||uri.Scheme!=Uri.UriSchemeHttps||uri.UserInfo.Length>0)
                    throw new Exception("链接无效");
                if(!verify)Process.Start(new ProcessStartInfo(uri.AbsoluteUri){UseShellExecute=true});
                Send(new{type="studio",rid,data=true});
                return;
            }
            if(!new[]{"discover","state","select","save","delete","advise","boardList","boardGet","boardSave","shortlist"}.Contains(op))throw new Exception("无法识别请求");
            var result=await Task.Run(()=>RunRequest(raw));
            Send(new{type="studio",rid,data=json.DeserializeObject(result)});
        }catch(Exception ex){Send(new{type="studio",rid,error=ex.Message});}
    }
}
