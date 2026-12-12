# 本机部署指南 · Local setup

若需要 Brain 2.0，请先按[新版快速开始](README.md#快速开始)或[已有目录扩展步骤](RECALL.md)单独安装，检查新版启动命令和任务校验值。下方固定版本不含任务检索和周期报告。

For Brain 2.0, use the [current quick start](README.en.md#quick-start) or the [extension path](RECALL.md). The pinned version below predates task recall and periodic reports.

以下固定版本用于基础记忆。单独启用 [Obsidian 和会话统计](obsidian/README.md) 时，请另用包含该扩展的新版源码，核对后只运行扩展的安装命令。

The pinned release below installs base memory. The optional [vault and profile tools](obsidian/README.md) require a newer checkout containing the extension. Review it separately and run only its setup command.

## 简体中文

请在本机部署 Codex Memory Kit，让新会话加载通用偏好和当前项目的记忆。
仓库 https://github.com/wind127/codex-memory-kit.git
版本 v0.1.0，提交 dfe0f832c899addafcf9136920f9d4127311a6ff

1. 检查 Git 和 Python 3.10+。
   把指定版本克隆到新的临时目录，核对提交号，检查安装脚本和规则模板后再执行。
   依赖缺失或版本不符就停止并说明。
2. 默认用 ~/brain。
   先检查已有全局规则和记忆目录。
   同版已接入就只验证，不重复安装。
   遇到非空目录、路径或规则冲突，先问我，不覆盖旧资料。
3. 在源码目录运行 python -I -B -X utf8 init.py 预览。
   确认目标在 Git 工作区之外后，加 --apply 执行。
   按系统选用 python 或 python3。
   自定义目录时两次都传相同的 --home。
4. 在 CODEX_HOME（默认 ~/.codex）中，优先使用非空的 AGENTS.override.md，否则用 AGENTS.md。
   为已有文件做独立备份，只追加生成的 GLOBAL.md 中带起止标记的规则，保留原文。
5. 回到原项目，运行生成的只读命令并加 --key，核对项目键和全局规则仅有一份。
   告诉我安装路径、验证结果、如何在新会话试用和撤回。

不要改项目文件、读取聊天、上传资料或启用定时任务。
翻译技能等我单独要求再安装。

## English

Set up Codex Memory Kit locally so new sessions load shared preferences and
the current project's notes.
Repository https://github.com/wind127/codex-memory-kit.git
Version v0.1.0, commit dfe0f832c899addafcf9136920f9d4127311a6ff

1. Check for Git and Python 3.10+. Clone the specified version into a new
   temporary directory, verify the commit and inspect the installer and rule
   template before running anything. Stop and explain if a dependency is
   missing or the commit differs.
2. Default to ~/brain. Check existing global instructions and the memory
   directory first. If this version is already active, verify only. Ask
   before proceeding with a nonempty directory or conflicting paths or rules.
   Never overwrite existing data.
3. From the checkout, preview with python -I -B -X utf8 init.py. Verify the
   destination is outside Git worktrees, then rerun with --apply. Use python3
   if needed. Pass the same --home to both commands for a custom directory.
4. In CODEX_HOME (default ~/.codex), use AGENTS.override.md if nonempty,
   otherwise AGENTS.md. Make a separate backup of any existing file. Append
   only the marked section from the generated GLOBAL.md and preserve the
   existing text.
5. Return to the original project. Run the generated read-only command with
   --key. Verify the project key and that the global rules appear exactly
   once. Report the install path, checks, how to try a new session and how to
   undo setup.

Do not modify project files, read chats, upload data or schedule tasks.
Install the translation skill only if I request it separately.
