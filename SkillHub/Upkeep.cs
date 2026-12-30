using System;
using System.IO;
using System.Diagnostics;
using System.Text;
using System.Linq;
using System.Collections.Generic;
using System.Threading.Tasks;

partial class Hub {
    bool maintaining;
    string ReadPrefs(){
        string file=Path.Combine(studioFolder,"hub.json");
        return !verify && File.Exists(file)?File.ReadAllText(file):"";
    }
    static string ManagerFolder(){
        string installed=Path.Combine(root,"manager");
        if(File.Exists(Path.Combine(installed,"install.py")))return installed;
        return Path.GetFullPath(Path.Combine(root,".."));
    }
    static ProcessStartInfo Manager(string args,bool capture){
        string path=ManagerFolder();
        if(!File.Exists(Path.Combine(path,"install.py"))||!File.Exists(Path.Combine(path,"maintenance.py")))
            throw new FileNotFoundException("缺少管理组件，请重新运行完整包中的安装程序。");
        var info=new ProcessStartInfo(python.Value,"-I -B -X utf8 install.py "+args){
            WorkingDirectory=path,CreateNoWindow=true,UseShellExecute=false,
            RedirectStandardOutput=capture,RedirectStandardError=capture};
        if(capture){info.StandardOutputEncoding=Encoding.UTF8;info.StandardErrorEncoding=Encoding.UTF8;}
        return info;
    }
    static string QueryManager(string action){
        using(var p=Process.Start(Manager(action+" --json",true))){
            var error=p.StandardError.ReadToEndAsync();
            var output=p.StandardOutput.ReadToEndAsync();
            if(!p.WaitForExit(90000)){p.Kill();throw new TimeoutException("检查超时，请稍后重试。");}
            if(p.ExitCode!=0)throw new Exception(error.Result.Trim());
            return output.Result;
        }
    }
    async Task Maintain(string raw){
        string action="";
        if(maintaining||verify)return;
        maintaining=true;
        try{
            var request=json.Deserialize<Dictionary<string,string>>(raw);
            action=request["action"];
            if(action=="check"||action=="list"){
                var response=await Task.Run(()=>QueryManager(action));
                Send(json.Deserialize<Dictionary<string,object>>(response));
                return;
            }
            if(!new[]{"backup","restore","update","uninstall"}.Contains(action))throw new Exception("未知操作。");
            if((action=="update"||action=="uninstall")&&!File.Exists(Path.Combine(root,"manager","state.json")))
                throw new Exception("请先从完整发行包安装，再更新或卸载。");
            if(pickerActive||busy)throw new Exception("请先结束扫描或关闭样片选择页。");
            var args=action+" --ui --parent "+Process.GetCurrentProcess().Id.ToString();
            if(action=="restore")args+=" --encoded-name "+Convert.ToBase64String(Encoding.UTF8.GetBytes(request["name"]));
            await Task.Yield();
            using(var p=Process.Start(Manager(args,false))){if(p==null)throw new Exception("维护工具启动失败。");}
            Close();
        }catch(Exception ex){Send(new{type="maintenance",action,ok=false,message=ex.Message});}
        finally{maintaining=false;}
    }
}
