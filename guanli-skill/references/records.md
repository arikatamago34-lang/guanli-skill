# 本机记录和风格页

每个 PowerShell 命令块先按 SKILL.md 第 3 步设置 `$py` 和 `$g`。以下命令中的文字和编号只作语法示例，按用户真实要求与本机已安装内容替换。各类写入都只作用于本机共享库。处理引号敏感的任务时使用 PowerShell 单引号字符串并把内部单引号写两次，或用字面 here-string 传变量，不能拼接可执行命令。

## 查找和复用

```powershell
& $py -I -B -X utf8 $g list recipes --name '公众号心理科普'
& $py -I -B -X utf8 $g list preferences --scene '视频动效'
& $py -I -B -X utf8 $g list history --scene '视频动效' --limit 5
& $py -I -B -X utf8 $g styles 'A2 A1 V1' --paths
& $py -I -B -X utf8 $g search 'vibe-knowledge'
```

不记得确切名称时去掉 --name，按更新时间取最近方案。可按场景筛选，--name 接受精确名称或 ID。复用时读取 steps、skills、styles 和约束，确认仍然可用，结合本次新任务修改内容。只在用户明确希望应用勾选时改动 Hub 选择。已保存方案不等于已完成作品。低评分经验可提示替代。没有使用记录时如实说，不推断用户不喜欢。

## 需要用户明确表达保存或更改意愿

```powershell
& $py -I -B -X utf8 $g preference --scene '视频动效' --likes '纸张纹理，水墨' --avoid '霓虹，密集转场'
& $py -I -B -X utf8 $g recipe '公众号心理科普' --scene '视频动效' --skills vibe-knowledge code-animation-prompts --styles A2 A1 A3 --steps '先做叙事提纲，再做光标独白和字雨，末尾留白。' --notes '先看十秒小样'
& $py -I -B -X utf8 $g record '沟通主题第一期' --scene '视频动效' --skills vibe-knowledge code-animation-prompts --styles A2 A1 --rating 4 --feedback '开头有效，下一期减少字雨密度'
```

场景建议为 通用、视频动效、影像设计、科研答辩、学术科研、界面设计、文档办公、写作表达、开发工具。也可自定义，下次查询同样传 --scene。技能允许唯一 slug 或完整 ID，套件使用 search 返回的完整 suite 值。--use-selection 仅在明确需要保存界面当前勾选时使用。评分 1 到 5，未评分为 0。只记用户真实反馈，不给自己打分。
同名方案和同场景偏好不会被自动覆盖。先查 list，明确更新时带 --id 和合并后的各字段全文。删除用 `delete recipes 记录ID`（或 preferences、history），仅针对用户指定的具体记录。写后读取目标验证。

## 风格选择

视频创作先在当前聊天中讨论并确认完整文章。下列选型操作仅用于定稿后的改编或独立的素材查询。旧偏好和勾选不表示已经定稿。

```powershell
& $py -I -B -X utf8 $g open styles --ids A1 A2 V1 ART-17_ink
& $py -I -B -X utf8 $g open code
& $py -I -B -X utf8 $g open mg
& $py -I -B -X utf8 $g open art
& $py -I -B -X utf8 $g open studio '旅行照片做杂志海报'
& $py -I -B -X utf8 $g selection --paths
```

按需只打开一个窗口。open styles 不传编号可以浏览全部。open saved、open history 和 open preferences 可直达管理页。open 发出窗口请求，不证明用户已选。code 与 mg 的 V 编号指相同样片。只有从 Skill Hub 进入的两个原版页面支持“同步到 Skill Hub”，浏览器里单独打开的网页与此应用隔离。用户明确想直接改选择时 `select A2 A1` 替换清单，带 --append 可追加，`clear-selection` 清空清单。按本次使用意图操作，保留其他方案。场景偏好、评分和记录由两端共享，标签备注在 Hub 编辑。不要读取浏览器底层数据库。
