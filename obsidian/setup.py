"""在已部署的私人目录里创建独立的 Markdown 知识库。默认只预览。"""

import argparse
import json
import os
from pathlib import Path
import re
import stat

SOURCE = Path(__file__).resolve().parent
VAULT = Path("local") / "知识库"
TOOLS = ("knowledge.py", "capture.py", "profile_report.py")
FOLDERS = (
    "01-每日笔记", "02-知识卡片", "03-科研论文", "04-AI技术", "05-灵感想法",
    "06-项目笔记", "07-阅读收藏", "08-个人成长", "09-模板", "99-附件",
)
SETTINGS = {
    "app.json": {"newFileLocation": "folder", "newFileFolderPath": "05-灵感想法",
                 "attachmentFolderPath": "99-附件"},
    "daily-notes.json": {"folder": "01-每日笔记", "format": "YYYY-MM-DD",
                         "template": "09-模板/每日笔记", "autorun": False},
    "templates.json": {"folder": "09-模板", "dateFormat": "YYYY-MM-DD", "timeFormat": "HH:mm"},
}

HOME_PAGE = """# 我的知识库

[[01-每日笔记/第一篇日记|写第一篇日记]]　·　[[02-知识卡片/双向链接怎么用|试用双向链接]]　·　[[使用指南|设置日记和模板]]

## 今天从哪里开始

- **先记录**　在 `05-灵感想法` 新建一篇笔记，写下一个想弄清楚的问题。
- **再整理**　把能独立说明的结论放进 `02-知识卡片`，注明证据和适用范围。
- **留条线索**　输入两个左方括号，选一篇相关笔记。以后就能从反向链接找回来。

## 按用途找笔记

| 想做什么 | 打开左侧的文件夹 |
| --- | --- |
| 回看某一天，记录下一步 | 01-每日笔记 |
| 查找概念、例子和反例 | 02-知识卡片 |
| 比较论文的方法和实验 | 03-科研论文 |
| 留下能复现的技术步骤 | 04-AI技术 |
| 收集还没想完的问题 | 05-灵感想法 |
| 跟踪项目决定与交接 | 06-项目笔记 |
| 保存阅读来源和短评 | 07-阅读收藏 |
| 回顾目标和阶段变化 | 08-个人成长 |

用[[使用指南#按需检索|本地检索工具]]查找相关笔记。日记和笔记不会自动写进正式记忆。
"""

GUIDE = """# 使用指南

[[00-首页|首页]]　·　[[01-每日笔记/第一篇日记|开始写日记]]

## 打开知识库

在 Obsidian 里选择“打开文件夹作为仓库”，只选私人目录下的 `local/知识库`。
这样上级目录中的正式记忆、项目页和复盘记录就留在仓库外。用普通 Markdown 编辑器也可以直接读写这些文件。

## 日记和模板

1. 现在就可以在《第一篇日记》里填写内容。之后在 `01-每日笔记` 新建以日期命名的文件，或使用下一步的内置功能。
2. 在 Obsidian 的核心插件里启用“日记”和“模板”。把模板目录设为 `09-模板`。
3. 在日记设置中选择目录 `01-每日笔记`，日期格式填 `YYYY-MM-DD`，模板选 `09-模板/每日笔记`。从命令面板打开今天的日记。
4. 其他笔记可从命令面板执行“插入模板”。在“文件与链接”中可将新笔记的默认位置设为 `05-灵感想法`，附件设为 `99-附件`。

## 按需检索

在私人目录打开终端，按本机环境选用 `python` 或 `python3`。

```sh
python -I -B -X utf8 knowledge.py search 双向链接
python -I -B -X utf8 knowledge.py links 00-首页
python -I -B -X utf8 capture.py --help
python -I -B -X utf8 profile_report.py --help
```

通用检索会跳过项目笔记、模板和附件。Obsidian 自带搜索仍能找到项目笔记。需要在别的工具中引用笔记时，只摘取必要内容，先检查有没有私人信息。

## 记录想法和回顾会话

`capture.py` 从标准输入接收一篇 Markdown 笔记，按标题和分类预览文件名。加 `--apply` 才会创建新文件。

`profile_report.py` 只处理你指定的本地文件或标准输入。预览统计后，加 `--apply` 可把汇总保存到 `08-个人成长`。请把原始会话导出文件留在知识库以外，别把聊天正文当作普通笔记同步。

## 手记与正式记忆

日记留在本库。需要让复盘考虑某条想法时，在私人目录的 `inbox.md` 里单独写一行日期、范围和内容。只有你明确采纳一条建议，才应更新对应的正式记忆。请给本地笔记单独安排备份。
"""

DIARY = """[[00-首页|返回首页]]

## 今天想完成什么

- [ ] 写下最重要的一件事

## 实际发生了什么

## 哪条经验值得留下

## 明天的第一步
"""

LINKS = """# 双向链接怎么用

点击[[使用指南#日记和模板|日记和模板]]，在目标页打开“反向链接”。可以看到这张卡片引用了它。

在自己的笔记里输入 `[[使用指南]]` 可以链接到整篇笔记。加上 `#` 可以选择小节，用 `|` 自定义显示文字。

[[00-首页|返回首页]]
"""


def notes():
    yield "00-首页.md", HOME_PAGE
    yield "使用指南.md", GUIDE
    yield "01-每日笔记/第一篇日记.md", "# 第一篇日记\n\n日期自行填写。\n\n" + DIARY
    yield "02-知识卡片/双向链接怎么用.md", LINKS
    yield "09-模板/每日笔记.md", "# {{date:YYYY-MM-DD}}\n\n" + DIARY
    for name, headings in (
        ("知识卡片", ("一句话结论", "证据和例子", "适用范围与反例", "相关笔记")),
        ("论文", ("原文与出处", "研究问题", "方法与对照", "结果和图表位置", "局限")),
        ("阅读", ("来源", "作者的核心观点", "我同意和存疑的地方", "相关笔记")),
        ("项目笔记", ("目标与验收条件", "决定与依据", "已验证的结果", "下一步和负责人")),
        ("灵感", ("刚想到的问题", "可以先试的小步骤")),
    ):
        body = "# {{title}}\n\n{{date}}\n" + "".join(f"\n## {h}\n" for h in headings)
        yield f"09-模板/{name}.md", body


def check(path, *, folder=False, optional=False):
    """Inspect without following file links, junctions or dangling links."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        if optional:
            return False
        raise ValueError(f"缺少 {path.name}，请先用 init.py 部署私人目录。") from None
    normal = stat.S_ISDIR(info.st_mode) if folder else stat.S_ISREG(info.st_mode) and info.st_nlink == 1
    if not normal or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError(f"拒绝链接或文件类型冲突，已保留原件 {path}")
    return True


def git_boundary(folder, private=False, allow_empty_ancestor=False):
    git = folder / ".git"
    if folder.name.casefold() == ".git" or (
        os.path.lexists(folder / "HEAD") and os.path.lexists(folder / "objects")
    ):
        raise ValueError("请勿在 Git 元数据或裸仓库中安装。")
    if not os.path.lexists(git):
        return
    if not private:
        # An empty, ordinary .git directory is not a worktree. Only tolerate it
        # above an independent private repository, never inside the vault.
        if allow_empty_ancestor:
            check(git, folder=True)
            if not any(git.iterdir()):
                return
        raise ValueError("私人目录不能位于其他 Git 工作区内，知识库也不能嵌套 Git 仓库。")
    # Allow a separate, local-only repository created directly in the private home.
    check(git, folder=True)
    check(git / "config")
    check(folder / ".gitignore")
    config = (git / "config").read_text(encoding="utf-8-sig")
    if (any(os.path.lexists(git / name) for name in ("commondir", "config.worktree"))
            or re.search(r"(?im)^\s*(?:\[\s*(?:remote|include|includeif)\b|worktree\s*=|bare\s*=\s*true)", config)):
        raise ValueError("私人 Git 目录须独立使用，不能配置远端、外部配置或工作树。")
    if "/local/" not in (folder / ".gitignore").read_text(encoding="utf-8-sig").splitlines():
        raise ValueError("请先在私人目录的 .gitignore 中单独写一行 /local/。")


def destination(path):
    home = path.expanduser().absolute()
    if home.resolve(strict=True) != home:
        raise ValueError("请指定不含链接和上级跳转的真实私人目录。")
    if home.is_relative_to(SOURCE.parent) or SOURCE.parent.is_relative_to(home):
        raise ValueError("私人目录必须与开源仓库分开。")
    for folder in (*reversed(home.parents), home):
        check(folder, folder=True)
    git_boundary(home, private=True)
    independent = (home / ".git" / "HEAD").is_file()
    for folder in home.parents:
        git_boundary(folder, allow_empty_ancestor=independent)
    for name in ("context.py", "me.md", "voice.md", "facts.md"):
        check(home / name)
    check(home / "local", folder=True)
    git_boundary(home / "local")
    return home


def plan(home, configure):
    """Preflight every destination before any write. Never read existing notes."""
    vault = home / VAULT
    missing, files, existing = [], {}, []
    directories = [vault, *(vault / name for name in FOLDERS)]
    if configure:
        directories.append(vault / ".obsidian")
    for path in directories:
        if check(path, folder=True, optional=True):
            git_boundary(path)
        else:
            missing.append(path)
    for name in TOOLS:
        source, target = SOURCE / name, home / name
        check(source)
        data = source.read_bytes()
        if not check(target, optional=True):
            files[target] = data
        elif target.read_bytes() != data:
            raise ValueError(f"同名工具的内容不同，请单独核对版本。已保留 {target}")
    installed = len(files) < len(TOOLS)
    for name, text in notes():
        target = vault / name
        if not check(target, optional=True):
            files[target] = text.encode("utf-8")
        elif installed:
            existing.append(target)
        else:
            raise ValueError(f"首次安装遇到同名笔记，已保留 {target}")
    if configure:
        for name, settings in SETTINGS.items():
            target = vault / ".obsidian" / name
            if check(target, optional=True):
                existing.append(target)
            else:
                files[target] = (json.dumps(settings, ensure_ascii=False, indent=2) + "\n").encode()
    return missing, files, existing


def install(home, folders, files):
    for path in [*folders, *files]:
        for parent in path.parents:
            check(parent, folder=True)
            if parent == home:
                break
        if path in files:
            with open(path, "xb", opener=lambda p, flags: os.open(p, flags, 0o600)) as stream:
                stream.write(files[path])
        else:
            path.mkdir(mode=0o700)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--home", type=Path, default=Path.home() / "brain", help="已部署的私人目录")
    parser.add_argument("--apply", action="store_true", help="只创建缺少的文件")
    parser.add_argument("--configure-vault", action="store_true", help="补齐本库缺少的笔记、日记、模板设置")
    args = parser.parse_args()
    try:
        home = destination(args.home)
        folders, files, existing = plan(home, args.configure_vault)
        print(f"知识库　{home / VAULT}")
        print(f"新增目录 {len(folders)} 个，新增文件 {len(files)} 个，保留已有笔记或设置 {len(existing)} 个。")
        for path in [*folders, *files]:
            print("  " + str(path.relative_to(home)))
        for path in existing:
            if path.suffix == ".json":
                print(f"保留现有 {path.name}，请按《使用指南》手动核对设置。")
        if not args.apply:
            print("仅预览，未写入。确认后加 --apply。")
            return
        install(home, folders, files)
        print("准备完成。在 Obsidian 里打开上述知识库文件夹，查看 00-首页.md。")
        print("未注册仓库、修改全局设置或更新正式记忆。")
    except (OSError, RuntimeError, ValueError) as exc:
        parser.exit(1, f"安装停止。{exc}\n")


if __name__ == "__main__":
    main()
