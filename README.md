# Codex Memory Kit

[![Tests](https://github.com/wind127/codex-memory-kit/actions/workflows/test.yml/badge.svg)](https://github.com/wind127/codex-memory-kit/actions/workflows/test.yml)
[English quick start](README.en.md) · [复盘与审批](review/README.md) · [翻译技能](skills/translate-longform-zh/SKILL.md) · [MIT](LICENSE)

**每次开新对话都要重讲习惯，换个项目又怕沿用上一个项目的约定？** 把通用偏好和项目笔记分开写在本机的 Markdown 里。Codex 启动时读通用文件和当前项目对应的一页，复盘提出的改动由你逐条决定是否写入。

[部署提示词](#一键部署-prompt) · [手动安装](#快速开始) · [已有目录如何升级](RECALL.md) · [隐私说明](SECURITY.md)

[![同一句征稿查询在两个示例项目中分别返回四月二日中午和五月九日傍晚，并标明出处。](docs/images/project-recall.svg)](evals/recall/cases.json)

图中用[两场虚构展览](evals/recall/cases.json)做测试。在两个项目里输入同一句话，`recall.py` 分别取回各自的征稿记录，附文件和行号。图中的项目名是示例代号，实际文件名使用项目键。[查看同题评测](evals/recall/RESULTS.md)

## 一键部署 Prompt

复制到能运行本机命令的 Codex 聊天中。[部署步骤](DEPLOY.md#简体中文)固定到已验证的 Brain 2.0 提交。新目录包含任务检索和复盘工具，已有目录只补缺失的工具。Obsidian 和定时任务另行启用。

```text
请按 https://github.com/wind127/codex-memory-kit 的 DEPLOY.md 简体中文步骤部署 Brain 2.0。已有记忆目录只做兼容扩展，保留原配置和资料。
```

## 快速开始

想手动部署，可以按以下步骤操作。

需要 Python 3.10+，无需安装 Python 包。Git 项目还需本机有 Git。若系统命令为 `python3`，请替换下文的 `python`。

```sh
git clone https://github.com/wind127/codex-memory-kit.git
cd codex-memory-kit
python -I -B -X utf8 init.py
```

**到这里仅预览。** 确认输出路径后运行以下命令，创建独立的私有目录 `~/brain`。

```sh
python -I -B -X utf8 init.py --apply
```

已有同名非空目录时，给两条命令都加 `--home "<其他空目录的绝对路径>"`。安装器拒绝写入开源仓库或现有 Git 工作区，不会覆盖旧资料。

### 让记忆生效

1. 在私有目录的 `voice.md` 里写一句通用偏好，注明日期。也可以先让 Codex 逐个提问，只记录你确认的答案。
2. 检查生成的 `GLOBAL.md`。将其中带起止标记的规则合并到 [Codex 全局指令](https://developers.openai.com/codex/guides/agents-md)（默认 `~/.codex/AGENTS.md`）。保留现有内容。若设置了 `CODEX_HOME` 或非空的 `AGENTS.override.md`，请合并到实际生效的文件。
3. 在目标项目开新会话，问“我的回复偏好是什么？当前项目键是什么？”然后试说“仅在这个项目记住，发布前检查链接”。核对写入的 `projects/<项目键>.md`，再换个仓库，确认这条约定没有被加载。

手动检查时，在目标项目运行 `GLOBAL.md` 里的命令。加 `--key` 只显示项目键。同一 Git 仓库的子目录和工作树共用一个键。非 Git 目录按当前路径区分。移动仓库后请重新核对键。

| 私有目录中的文件 | 用途 |
| --- | --- |
| `me.md`、`voice.md`、`facts.md` | 每次读入的协作习惯、表达偏好和已确认的事实 |
| `projects/<项目键>.md` | 只读匹配当前项目的一页 |
| `taste.md`、`decisions.md` | 按需查看的质量标准和决定 |
| `inbox.md`、`proposed/` | 个人手记和待审建议，默认不进入 Git |

## Brain 2.0

在要处理的项目目录运行 `recall.py`，按任务找出适用的事实、偏好和历史参考，附来源与行号。版本冲突、日期过期或没有命中时可以返回空结果。

```powershell
'准备一份培训讲义' | python -I -B -X utf8 "$HOME/brain/recall.py" --stdin
```

首次安装请按[快速开始](#快速开始)操作。已有私人目录可在新版源码里运行 `python -I -B -X utf8 init.py --extend` 预览，核对后加 `--apply`。旧启动脚本、全局规则和定时任务会保留。请先看[兼容性与任务检索](RECALL.md)。

| 要做的事 | 入口 |
| --- | --- |
| 用任务主题查当前项目的记忆，检查冲突和失效条件 | [检索与参考卡](RECALL.md) |
| 从明确指定的一天提取可核对的候选 | [离线候选预览](review/DISTILL.md) |
| 按北京时间回顾日、周、月的进度与缺口 | [周期报告与 Obsidian](review/PERIODS.md) |
| 对比无记忆、旧版全文、按任务检索 | [同题评测与实测结果](evals/recall/RESULTS.md) |

## 可选功能

**Obsidian 和个人档案。** 基础目录部署后，在包含 `obsidian/` 的源码目录运行以下命令预览。确认后加 `--apply`，在 Obsidian 中只打开 `~/brain/local/知识库`，从 `00-首页.md` 开始。无需插件或模型。日记、卡片和会话统计都留在知识库，启动脚本不会加载这些内容。[安装与检索](obsidian/README.md) · [会话评测结果](evals/profile/RESULTS.md)

```sh
python -I -B -X utf8 obsidian/setup.py
```

**每日复盘。** 可以只用手记，也可以明确授权 Codex 桌面工具读取本机所有未归档聊天。按北京时间处理已结束的自然日，记录建议的依据、范围、拟写入文字和编号。回复 `采纳 编号` 或 `拒绝 编号` 由助手处理。安装器不读取聊天，也不启用自动化。[手动操作与定时任务模板](review/README.md) · [记忆修订评测](evals/QUALITY.md)

**英文长文中译。** 单独复制 [技能目录](skills/translate-longform-zh/) 到 `~/.agents/skills/translate-longform-zh/`，已有同名技能时先比较内容。新会话输入 `$translate-longform-zh 请完整翻译这篇英文文章`，附链接、文件或正文。Codex 翻译并核对图表、数字、代码和提示词，脚本负责生成离线 HTML 和 Markdown。[9 个自编评测案例](evals/translate-longform-zh/README.md)

## 隐私、升级和撤回

- 私有目录保存明文。项目键用于选择文件，不限制其他程序访问。进入 Codex 会话的文字可能交给模型服务。请勿写入凭据或上传私有目录。详见 [安全说明](SECURITY.md)。
- 需要版本管理时，在私有目录单独运行 `git init`，不添加远端，只提交核对过的文件。个人手记和建议另行安全备份。
- 更新开源仓库不会覆盖已安装副本。升级前备份，逐个比较脚本和规则，保留资料并重新核实定时任务的校验值。
- 停用时先暂停定时任务，再从全局指令移除 `codex-memory-kit:start` 至 `codex-memory-kit:end`（含标记）。技能可单独移出技能目录。无需删除私有资料。

## 开发与测试

离线测试只用临时文件和模拟聊天。运行全部测试需要 Git、Python 和 Node.js 22。测试不调用模型，也不代表译文质量评分。提交改动时请附可复现的虚构案例。

```sh
python -I -B -X utf8 -m unittest discover -s tests -v
python -I -B -X utf8 -m unittest discover -s review/tests -v
node --test review/tests/collect.test.cjs
python -I -B -X utf8 evals/quality.py
python -I -B -X utf8 evals/recall/benchmark.py
python -I -B -X utf8 evals/recall/benchmark.py --cases evals/recall/holdout.json
python -I -B -X utf8 evals/profile/benchmark.py
python -I -B -X utf8 evals/profile/benchmark.py --cases evals/profile/holdout.json
python -I -B -X utf8 evals/profile/benchmark.py --cases evals/profile/validation.json
python -I -B -X utf8 evals/profile/benchmark.py --cases evals/profile/paired.json
```

项目受 [Greg Isenberg 的智能体使用指南](https://x.com/gregisenberg/status/2128546860163879229) 启发。仓库仅提供独立实现和自编案例，未收录指南原文、译文或配图。项目由社区维护，与 OpenAI 无隶属关系。
