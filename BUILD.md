# Windows x64 构建与验收

使用 Windows PowerShell 5.1 或 PowerShell 7、Windows 自带的 64 位 .NET Framework 4.x 编译器、Python 3.12+（含 SQLite）和 WebView2 Runtime。在仓库根目录运行以下命令。

```powershell
.\SkillHub\build.ps1
.\SkillHub\SkillHub.exe
```

构建脚本从官方 NuGet 源取得 `Microsoft.Web.WebView2 1.0.2535.41`，校验脚本内固定的 SHA-256 后提取 Core、WinForms、x64 Loader 和许可声明。也可用 `-Package` 提供该版本的本地 nupkg。请先退出运行中的程序再构建。程序不要求安装 Office。

## 验收

```powershell
python -I -B -X utf8 .\SkillHub\test_director.py
python -I -B -X utf8 .\SkillHub\test_portable.py
$trial = Start-Process -FilePath .\SkillHub\SkillHub.exe -ArgumentList '--verify' -PassThru -Wait -WindowStyle Hidden
$trial.ExitCode
Get-Content .\SkillHub\verify.log -Encoding UTF8
```

桌面验收需要已登录的 Windows 图形会话。退出码为 0 且报告中 `passed` 为 true 时通过。测试使用单独的 `data/test-guanli` 和 `data/test-view`，会留下测试项目与 `release.png`。如要测试独立空库，应在隔离用户下运行。不要公开未经检查的截图和日志。

程序安装到 Codex 后，若本机可访问 Codex 命令行，可运行 `python -I -B -X utf8 .\SkillHub\check_discovery.py` 核对技能发现状态。用下列命令可在源码目录检查本机连接，输出可能包含本机路径。

```powershell
python -I -B -X utf8 .\guanli-skill\scripts\guanli.py status
python -I -B -X utf8 .\guanli-skill\scripts\guanli.py preview '知识短片' --list-only
```

## 发布文件

从干净的源码树构建。完整包应在源码基础上加入 `SkillHub.exe`、三个 WebView2 DLL、`WebView2.LICENSE.txt` 和 `WebView2.NOTICE.txt`，均放在 SkillHub 目录。排除工作树历史、依赖缓存、运行数据、项目和测试日志。
