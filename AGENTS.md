# 安装 guanli-skill 和 Skill Hub

用户明确要求安装此仓库时，请在用户的 Windows x64 本机完成以下流程。此仓库交付一套配对应用。不要只把 `guanli-skill` 子目录复制到技能库，也不要运行浏览到的其他技能脚本。仅阅读或咨询时无需安装。

## 自动安装

1. 确认有本机文件与网络权限。优先使用本机已有且来源匹配的干净仓库，或将 `https://github.com/arikatamago34-lang/guanli-skill.git` 浅克隆到全新的临时目录。没有 Git 时可从该仓库同一稳定版本获取根目录的 `setup.ps1` 和 `maintenance.py`，放入同一个空目录。先检查脚本和发布来源。请遵守用户已有的目录与权限要求。
2. 在仓库根目录用 64 位 PowerShell 运行以下命令。使用非管理员的当前用户会话。系统需要许可时说明原因，缺少授权时不要绕过。
```
.\setup.ps1 -InstallDependencies
```
   引导程序检查 Python 3.12+ x64、SQLite 和 WebView2，只补齐缺少的依赖，使用经签名检查的官方来源。它会从本仓库最新稳定 Release 下载 Windows x64 ZIP、核对 GitHub 附件摘要和校验文件（API 限流时自动使用正式发布页）、解压并执行成套安装，最后运行管家和桌面自检，创建桌面快捷方式并打开 Skill Hub。
3. 新装使用当前用户的固定目录。若指定目录，用 `-Target '绝对路径'` 指向包含两个组件的专用父目录。已有正式安装时保持原目录，不额外建立第二份。不要把安装目标设为临时下载目录。检测到其他同名安装、已改动的文件或未保存工作时，请先保留原件并说明冲突。不要强行删除或终止用户进程。仅当用户不希望弹出应用时添加 `-NoLaunch`。
4. 若系统策略限制脚本且依赖已就绪，直接用已核实的 64 位 Python 运行 `python -I -B -X utf8 maintenance.py setup`。也可以用 Python 的绝对路径。若缺失依赖且无法使用脚本，在获得所需授权后从 Python 官方与 Microsoft WebView2 官方来源补齐，重试上述命令。不要修改系统执行策略。自动下载不可用时，可使用同一正式版 ZIP 和校验文件运行 `python -I -B -X utf8 maintenance.py setup --package "完整 ZIP 路径"`。不能将 Source code 当作完整发行包。
5. 核验安装器退出码、正式版版本、技能联接、管理器自检和桌面快捷方式。入口基于 `CODEX_HOME` 或当前用户的 `.codex`，检查 `skills\guanli-skill\SKILL.md` 可读并运行同目录下 `scripts\guanli.py status`。如果本机有可执行的 Codex 命令行，再用 Python 运行安装目录中 `SkillHub\check_discovery.py --cwd "用户的项目目录"`，核对新进程只发现一个已启用的同名技能，路径及说明一致。若不可用，注明只完成了本地自检。用同一管家入口检查 `discover state` 能正常读取。安装管理器不授权安装其他技能或运行第三方项目。无需另发真实模型请求。
6. 用用户的语言说明安装位置、备份和实测结果，引导在新会话输入“用 $guanli-skill”。如果没有刷新，再重启 Codex。请勿声称所有第三方技能、媒体或插件已随应用安装。

## 维护或开发

修改代码时请保留其他技能和用户数据。不要提交任何真实配置、缓存、使用记录、包含本机路径的截图或第三方样片。测试使用隔离的用户目录，参考 BUILD.md。
