# 本机部署指南 · Local setup

[简体中文](#简体中文) · [English](#english) · [Obsidian](obsidian/README.md) · [兼容性与检索](RECALL.md)

## 简体中文

请在本机部署 Brain 2.0。以下提交包含任务检索、候选预览和周期报告工具。安装这些工具不会启动自动化。

- 仓库 https://github.com/wind127/codex-memory-kit.git
- 固定提交 `34f5ef85d37c9a039ad361705afe759540afd1aa`

检查 Git 和 Python 3.10+。在新临时目录克隆仓库，执行 `git checkout --detach 34f5ef85d37c9a039ad361705afe759540afd1aa`，用 `git rev-parse HEAD` 核对完整提交号。检查安装器、将要安装的脚本和规则模板。按本页步骤操作，固定提交中旧的部署说明只适用于早期版本。依赖缺失或提交不符就停止并说明。

默认目录为 `~/brain`。先检查目录和现有全局规则。按系统选用 `python` 或 `python3`。自定义目录时，每次调用安装器都加上相同的 `--home "绝对路径"`。对照下表只选一条路径。

| 目录状态 | 在源码目录预览 | 核对后执行 |
| --- | --- | --- |
| 新建或空目录，位于 Git 工作区外 | `python -I -B -X utf8 init.py` | `python -I -B -X utf8 init.py --apply` |
| 已有 Codex Memory Kit 私人目录 | `python -I -B -X utf8 init.py --extend` | 仅当有缺失工具时运行 `python -I -B -X utf8 init.py --extend --apply` |

不认识的非空目录、同名文件内容不同或规则有冲突时，保留原件，先说明差异。不要强制覆盖。

1. **新建目录**。检查生成的 `GLOBAL.md`。在 `CODEX_HOME`（默认 `~/.codex`）中优先使用非空的 `AGENTS.override.md`，否则用 `AGENTS.md`。独立备份已有文件，仅追加尚未接入的完整标记块，保留其余原文。
2. **扩展旧目录**。保留现有 `context.py`、全局规则和定时任务。旧启动脚本可能显示正式页上的过期行，结构化参考卡先放在 `local/recall`。扩展后默认手动查询。若另行要求新会话按需查询，见[接入方法](RECALL.md#与-codex-和复盘配合)。
3. **验证**。回到原项目，用私人目录中 `context.py --key` 核对项目键，用 `recall.py --audit` 查看汇总。两条都使用 `python -I -B -X utf8` 和脚本的完整路径。新建时确认全局规则只出现一次，扩展时确认原配置不变。报告路径、验证结果和试用方式。撤回新增规则时，仅移除本次追加的内容，保留私人目录。

不要改项目文件、读取聊天、上传资料、创建知识库、安装技能或启用定时任务。

## English

Set up Brain 2.0 locally. This commit includes task recall, candidate previews and periodic report tools. Installing them does not schedule any jobs.

- Repository https://github.com/wind127/codex-memory-kit.git
- Pinned commit `34f5ef85d37c9a039ad361705afe759540afd1aa`

Check for Git and Python 3.10+. Clone into a fresh temporary directory, run `git checkout --detach 34f5ef85d37c9a039ad361705afe759540afd1aa` and verify the full hash with `git rev-parse HEAD`. Inspect the installer, scripts and rule template. Follow this page throughout setup. The deployment guide inside the pinned checkout describes an earlier version. Stop and explain if a dependency is missing or the commit differs.

Check the existing global rules and memory directory first. Default to `~/brain`. Use `python3` if needed. For a custom home, add the same `--home "absolute path"` to every installer call. Choose one row and run it from the checkout.

| Destination | Preview | After checking the preview |
| --- | --- | --- |
| New or empty directory outside Git | `python -I -B -X utf8 init.py` | `python -I -B -X utf8 init.py --apply` |
| Existing private Codex Memory Kit home | `python -I -B -X utf8 init.py --extend` | Only for missing tools, run `python -I -B -X utf8 init.py --extend --apply` |

For an unknown nonempty directory, differing files or conflicting rules, preserve the originals and report the differences. Never force an overwrite.

1. **New home.** Review the generated `GLOBAL.md`. In `CODEX_HOME` (default `~/.codex`), use a nonempty `AGENTS.override.md` if present, otherwise `AGENTS.md`. Back up the existing file separately and append the marked block only if absent. Preserve existing text.
2. **Existing home.** Keep the current `context.py`, global rules and scheduled jobs. Older startup scripts may display expired lines from formal pages. Keep structured cards in `local/recall`. Retrieval is available on demand. If separately requested, merge just the query paragraph, command and result handling rule from the [template](templates/global-snippet.md) into the existing block. Replace `{{RECALL_COMMAND}}` with the command for the installed `recall.py --stdin` using its full path.
3. **Verify.** From the original project, check the project key with `context.py --key` and the counts with `recall.py --audit`. Use `python -I -B -X utf8` and absolute script paths for both. Verify one copy of the global rules for a new home or unchanged settings for an extension. Report paths, checks and how to try it. To undo added rules, remove only the appended block and keep private data intact.

Do not modify project files, read conversations, upload data, create a vault, install skills or schedule jobs.
