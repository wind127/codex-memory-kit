# 把本机记忆和 Obsidian 放在一起用

Brain 2.0 可在[周期复盘](../review/PERIODS.md)中加 `--vault`，按日期统计日记勾选情况，并把审阅草稿放入 `08-个人成长`。如需引用历史做法，单独摘成[任务参考卡](../RECALL.md)。任务检索不会自动扫描整个知识库。

在 Obsidian 里写日记、整理知识卡片和查看自己的会话统计。Codex 仍按原规则读取通用偏好和当前项目页。知识库中的内容只有在你指定后才需要交给助手。

## 安装一次

需要 Python 3.10 或更新版本。先按[基础部署](../README.md#快速开始)准备独立的私人目录。如果已经部署过基础记忆，请保留现有目录。以下两条命令在包含本扩展的源码目录运行，第一条只预览。

```sh
python -I -B -X utf8 obsidian/setup.py --configure-vault
python -I -B -X utf8 obsidian/setup.py --configure-vault --apply
```

- 默认私人目录是 `~/brain`。自定义安装位置时，两次传入相同的 `--home "绝对路径"`。
- 可省略 `--configure-vault`。加上后只补齐本库缺少的 `app.json`、`daily-notes.json`、`templates.json`。已有设置原样保留。安装器不会注册 Obsidian 仓库、修改全局规则、装插件或打开同步。
- 在 Obsidian 选择“打开文件夹作为仓库”，只选 **`~/brain/local/知识库`**，打开 `00-首页.md`。照《使用指南》启用内置的日记和模板。使用其他 Markdown 编辑器也能完成以下步骤。
- 工具装在私人目录根部，和知识库分开。现有同名脚本内容不一致时会停止。升级前单独备份并逐个比较脚本，确认后再替换。重跑安装会保留已有笔记和设置，补回缺失的示例。
- 安装位置须与源码、其他 Git 工作区分开。私人目录若已单独初始化 Git，请勿设置远端，并在它自己的 `.gitignore` 中保留 `/local/`。请自行检查跟踪状态和同步程序。[隐私说明](../SECURITY.md)

## 试用一次

在私人目录中运行。以下以 PowerShell 7 的 UTF-8 管道为例。先从灵感写成一张卡片，再看首页的反向链接。

```powershell
Set-Location -LiteralPath "$HOME/brain"
'从 [[00-首页]] 回顾这周做成的一件小事。' | python -I -B -X utf8 capture.py --category 卡片 --title 一周小结
'从 [[00-首页]] 回顾这周做成的一件小事。' | python -I -B -X utf8 capture.py --category 卡片 --title 一周小结 --apply
python -I -B -X utf8 knowledge.py search 一周 小事 --limit 5
python -I -B -X utf8 knowledge.py links 00-首页
python -I -B -X utf8 knowledge.py open 一周小结
```

`capture.py` 从标准输入读一篇 UTF-8 Markdown。默认分类是灵感，也可选卡片、论文、AI、阅读、成长。含标题至多 2 MiB。不会覆盖同名文件。不要把路径、链接标记或文件后缀写进标题。

`knowledge.py` 可加 `--json`。搜索要求所有词都命中。双链检查会列出出链、反向链接、未解析和重名项。同名时传入 `02-知识卡片/一周小结` 这样的相对路径。`open` 只打印链接，需要时自行打开。脚本按需读取 Markdown，跳过项目笔记、模板、附件、隐藏目录、文件系统链接及超过 2 MiB 的笔记。它只识别常见的双链写法。Obsidian 自身的索引范围和语法支持会有所不同。

## 从会话到个人档案

在私人目录运行 `profile_report.py`。不指定文件时从标准输入读取，默认输出 Markdown。以下示例均为虚构输入。

```powershell
'{"source":"other","chat_id":"sample","turn_id":"one","role":"user","timestamp":"2025-04-30T16:30:00Z","text":"把论文做成一页笔记"}' | python -I -B -X utf8 profile_report.py --json
```

结果中有 1 个会话、1 条输入。北京时间已经是 5 月。该会话同时计入论文与研究、记忆与笔记。如果有导出文件，将下列路径替换成知识库和源码目录之外的本地路径。

```sh
python -I -B -X utf8 profile_report.py --format chatgpt --input "/path/to/conversations.json"
python -I -B -X utf8 profile_report.py --format codex --input "/path/to/rollout.jsonl"
python -I -B -X utf8 profile_report.py --input "/path/to/normalized.jsonl" --apply
```

仅 `--apply` 在已安装的 `local/知识库/08-个人成长` 里新建带时间戳的统计页。同一秒重名、无可用输入或格式错误时停止。原文件不变，输出不含聊天正文、标题、完整 ID 或自由填写的字段。统计页仍属于私人资料。

| 格式 | 支持范围 |
| --- | --- |
| 默认 `jsonl` | 每行一个 UTF-8 JSON 对象。按示例提供非空字符串 `source`、`chat_id`、`turn_id`、`role`、`text`。仅选角色 `user`。来源限 `codex chatgpt claude gemini cursor cline antigravity other`。不同来源要用稳定编号。 |
| `chatgpt` | 一个解包后的 JSON 数组，按 `mapping` 从 `current_node` 追溯当前分支。只用可见用户消息的文字片段。忽略其他分支、图片与附件。最大 128 MiB。 |
| `codex` | 一份未压缩的顶层 JSONL，带 `session_meta` 和 `event_msg/item_completed/UserMessage`。支持 `cli`、`vscode`、`appServer`。排除可识别的自动触发、工具事件和其他线程。旧格式、压缩文件和子代理记录不在范围内。 |

JSONL 每行上限 2 MiB，一次最多分析 10 万条候选输入。三种格式都允许 JSON 数组和对象合计嵌套至多 512 层。遇到嵌套超限、重复字段名或非有限数值时，整批停止，不生成笔记。

其他客户端可先在本机转成统一格式。需要跨平台去重时，使用一份合并的统一格式文件。各次运行独立，命令不会扫描账号或尝试自动寻找聊天。

- 可选时间戳使用带时区的 ISO 8601 或 Unix 秒、毫秒。按会话最早保留的有效日期归入北京时间月份，没有可靠日期时单列。
- 优先保留日期较早的输入。按来源、会话和轮次去重。清理上下文、引用并归一化空白和字符后，长度至少 24 个字符的相同文本按指纹再次合并。重复使用的长模板也可能被合并。
- 只用掩去常见网址、凭据等内容后的文字做主题匹配。超过 450 个字符只取开头 200 和结尾 120 个字符。同一会话各主题分别至多计一次。未命中关键词的会话仍可计入总数。[评测方法与结果](../evals/profile/RESULTS.md)

把这页作为核对线索。先记下缺失的账号、时间段或附件，再挑几条不同日期的本人发言复核。可以照下表另写一页私人档案，标清过往目标、反例和需要本人确认的推断。涉及代写、引用、扮演和模板的内容都要另外核实。

| 日期与依据 | 能确认的内容 | 仍需核实 |
| --- | --- | --- |
| 4 月与 6 月的两次虚构请求 | 两次都请助手把论文整理成笔记 | 是否所有阅读都需要同一模板 |

工具不会推断学历、职业或人格。若希望某条经验成为长期偏好，先在手记中写明适用范围，再走[逐条确认流程](../review/README.md)。停用时只需停止运行工具，在 Obsidian 中关闭该库。基础记忆仍可独立使用。
