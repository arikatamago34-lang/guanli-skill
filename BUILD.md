# Windows x64 构建与验收

使用 Windows PowerShell 5.1 或 PowerShell 7、Windows 自带的 64 位 .NET Framework 4.x 编译器、Python 3.12+（含 SQLite）和 WebView2 Runtime。在仓库根目录运行以下命令。

```powershell
.\SkillHub\build.ps1
.\SkillHub\SkillHub.exe
```

构建脚本从官方 NuGet 源取得 `Microsoft.Web.WebView2 1.0.2535.41`，校验脚本内固定的 SHA-256 后提取 Core、WinForms、x64 Loader 和许可声明。也可用 `-Package` 提供该版本的本地 nupkg。请先退出运行中的程序再构建。程序不要求安装 Office。

## 验收

```powershell
python -I -B -X utf8 .\test_maintenance.py
python -I -B -X utf8 .\SkillHub\test_director.py
python -I -B -X utf8 .\SkillHub\test_portable.py
python -I -B -X utf8 .\SkillHub\test_github_public.py
python -I -B -X utf8 .\SkillHub\test_resource_store.py
python -I -B -X utf8 .\SkillHub\test_discovery.py
$trial = Start-Process -FilePath .\SkillHub\SkillHub.exe -ArgumentList '--verify' -PassThru -Wait -WindowStyle Hidden
$trial.ExitCode
Get-Content .\SkillHub\verify.log -Encoding UTF8
```

4.0 的离线测试覆盖公开检索、版本检查、空库、安装确认、分类、同步和移除恢复。联接测试需 Windows 用户有权在临时目录创建目录联接。桌面验收还覆盖技能发现六个页面和视频查询前的文章提示。

桌面验收需要已登录的 Windows 图形会话。退出码为 0 且报告中 `passed` 为 true 时通过。测试使用单独的 `data/test-guanli` 和 `data/test-view`，会留下测试项目和文章、分镜、技能库、欢迎页、维护页的截图。如要测试独立空库，应在隔离用户下运行。不要公开未经检查的截图和日志。

程序安装到 Codex 后，若本机可访问 Codex 命令行，可运行 `python -I -B -X utf8 .\SkillHub\check_discovery.py` 核对技能发现状态。用下列命令可在源码目录检查本机连接，输出可能包含本机路径。

```powershell
python -I -B -X utf8 .\guanli-skill\scripts\guanli.py status
python -I -B -X utf8 .\guanli-skill\scripts\guanli.py preview '知识短片' --list-only
```

桌面自检覆盖视频选题首次进入和切换主题、十种偏好的对话请求、纯文章保存、逐镜对应原文和历史版本恢复。推荐命令对视频默认返回 articleRequired。只有已在对话确认全文时才加 --after-article，参数只作用于本次查询。测试通过表示工作台和本地接口正常，不代表已运行真实模型对话。

## 空库联网验收

只在独立测试用户下执行。在没有第三方技能和样片的初始状态确认 `status`。先验证未定稿的视频不会联网，模拟全文确认后运行 `recommend '科普视频' --after-article --discover`。检查返回的真实仓库和固定版本，分别选一项正式技能和一项带网页的素材。加入清单，验证不带同意标志的安装会被拒绝。核对并批准测试对象后，确认 `discover state`、技能查询、风格页、桌面扫描与新 Codex 进程的识别结果。不要在验收中执行外部脚本。

## 发布文件

从干净的源码树构建。版本号使用三段数字，ZIP 内的唯一顶层目录为 guanli-skill-版本号。完整包应在源码基础上加入 `SkillHub.exe`、三个 WebView2 DLL、`WebView2.LICENSE.txt` 和 `WebView2.NOTICE.txt`，均放在 SkillHub 目录。排除工作树历史、依赖缓存、运行数据、项目和测试日志。


## 安装回归

仅在隔离的测试用户下执行。先指定独立的 CODEX_HOME、USERPROFILE、SKILLHUB_DESKTOP 和 -Target，再用 setup.ps1 -Package 指定发布 ZIP，旁边放同名 .zip.sha256。-NoLaunch 仍会运行真实的 --smoke 测试。核对桌面快捷方式、技能目录联接和全新 Codex 进程的发现结果。

安装后的维护入口是固定目录下的 SkillHub/manager/install.py。分别测试 list、check、backup、restore --name 文件名、uninstall --confirm 和重装，核对测试文件内容。旧版本请使用未经修改的 3.0 正式 ZIP 建立模拟安装。不要在日常使用的目录中测试卸载。
