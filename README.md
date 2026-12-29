# guanli-skill · Skill Hub 3.0

把本机的 Codex 技能整理成一个可搜索的中文技能库。想做新作品时，在对话里说出想法，管家会先问清目标，再从你安装的技能里搭配方案。拍视频时，可以在桌面端逐镜审稿、挑样片、改运镜。

**[下载 Windows x64 完整包](https://github.com/arikatamago34-lang/guanli-skill/releases/latest/download/guanli-skill-3.0.0-windows-x64.zip)**　·　[版本与校验文件](https://github.com/arikatamago34-lang/guanli-skill/releases/latest)　·　[使用说明](SkillHub/使用说明.md)　·　[从源码构建](BUILD.md)

![导演工作台，演示项目包含三个镜头和十二秒的时间线](docs/director.png)

## 第一次使用

准备 Windows x64、带 SQLite 的 [Python 3.12 或更新版本](https://www.python.org/downloads/windows/) 和 [WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/)。在 Codex 中使用管家还需要安装 Codex。

1. 从上方下载完整包，将整个文件夹解压到个人可写的固定位置。GitHub 的 Source code 压缩包不含桌面程序。
2. 双击 `SkillHub\SkillHub.exe` 即可管理本地技能。只用桌面端可跳过后两步。
3. 在解压目录打开终端，检查脚本后运行 `python -I -B install.py`。也可在允许运行脚本的 PowerShell 中使用 `.\install.ps1`。任选一种方式即可。安装程序会将 `guanli-skill` 目录联接到当前用户的 Codex 技能目录。遇到同名的其他安装会停止并保留原件。
4. 打开一个新的 Codex 对话，输入 **用 guanli-skill**。也可以用 `$guanli-skill` 明确点名。

安装后请保留解压目录，保持 `guanli-skill` 与 `SkillHub` 并列。若设置了 `CODEX_HOME`，安装和扫描默认使用该位置。找不到 Python 时，可运行 `py -3 -I -B install.py`，或将 `SKILLHUB_PYTHON` 设为可信的 `python.exe` 绝对路径供桌面端和 PowerShell 安装器使用。

## 可以这样开始

> 用 guanli-skill。我想拍一条讲亲子沟通的短片，帮我比较三种方向，并让我看看本机有哪些合适的动效。

> 用 guanli-skill。我有一份研究报告，想把它讲给非专业听众。帮我判断做成图文还是演示文稿更好。

| 在哪里 | 可以做什么 |
| --- | --- |
| 技能库 | 按用途和套件浏览，收藏、标注、分类，在右侧预览并复制调用指令 |
| 创作推荐 | 预览本机候选，复制到 Codex，由当前对话模型分析和建议 |
| 风格库 | 查看本机已有的静帧、动图、视频或原版选择页，读取已选编号 |
| 导演工作台 | 编排文案、对白、时长、镜头、风格与声音，单独改镜头并恢复历史版本 |
| 方案与偏好 | 按场景保存组合、喜好和使用反馈 |

## 视频如何审稿

管家先核对需求。确定方向并同意写稿后，才给出文案、导演分镜、美术和声音方案。看完稿件可选择局部修改、只看指定预览图、做一段小样或制作完整视频。仅批准小样时流程在交付小样后停止。这些确认是对话规则，不能替代操作系统权限控制。

想把稿件放进工作台，可以说“把这版导演稿保存到工作台并打开”。在工作台修改后点“保存版本”，再点“带到 Codex”，即可把项目编号和镜号复制回对话。每次恢复会新增一版，保留旧稿。

## 数据与边界

- 发行包只含管理工具、技能说明、中文卡片索引和运行组件。**不含第三方技能、提示词库、样片或视频渲染服务**。可选内容取决于你本机安装的技能。空库也能使用工作台。
- 风格预览需要本机有对应素材。识别到相应目录时，管家可以接入代码动画、MG 和艺术史等已有库。只有静帧时无法预览完整动效。第三方网页只在确认来源可信后打开。
- 管理器的扫描和排序在本地进行。勾选、草稿、偏好及本机示例保存在 `SkillHub/data`。在对话中调用时，模型可看到你提供或允许其读取的资料。发送前可检查复制内容。
- 更新前退出程序并备份整个 `SkillHub/data`。不要把个人数据目录提交到仓库。安装脚本不迁移旧版数据。
- 这是独立的个人项目。Windows 桌面程序和安装脚本未做发布者代码签名。WebView2 组件随附微软许可与第三方声明。
