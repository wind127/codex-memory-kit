"""Initialize private memory files outside the source repository (preview by default)."""

import argparse
import datetime as dt
import json
import os
from pathlib import Path
import runpy

SOURCE = Path(__file__).resolve().parent
PAGES = ("me.md", "voice.md", "facts.md", "taste.md", "decisions.md", "inbox.md")
EXTENSION = ("recall.py", "review/periods.py", "review/PERIODS.md",
             "review/distill.py", "review/DISTILL.md")
SCRIPTS = ("context.py", "review/ledger.py", "review/collect.js", "review/README.md", *EXTENSION)
FOLDERS = ("projects", "people", "skills", "briefs", "evals", "proposed", "local", "review")


def destination(path):
    path = path.expanduser()
    home = path.resolve()
    if Path(os.path.abspath(path)) != home:
        raise ValueError("目标路径包含链接，请指定真实目录。")
    if home.is_relative_to(SOURCE):
        raise ValueError("请在源代码之外创建私人记忆目录。")
    for folder in (home, *home.parents):
        if folder.name.lower() == ".git" or os.path.lexists(folder / ".git"):
            raise ValueError("目标位于 Git 工作区或 Git 元数据目录中。")
        if (folder / "HEAD").is_file() and (folder / "objects").is_dir():
            raise ValueError("目标位于 Git 仓库中。")
    if home.exists() and (not home.is_dir() or any(home.iterdir())):
        raise ValueError("目标必须是新目录或空目录。请用 --home 指定另一个目录。")
    return home


def script_argument(path):
    # A quoted literal in the local shell. PowerShell also recognizes smart quotes.
    text = str(path)
    if not text.isprintable() or any(c in text for c in "‘’‚‛"):
        raise ValueError("路径包含控制字符或弯引号，请改用其他路径。")
    escaped = text.replace("'", "''" if os.name == "nt" else "'\"'\"'")
    return "'" + escaped + "'"


def source_bytes(name):
    file = SOURCE / name
    if file.resolve() != file or not file.is_file() or file.stat().st_nlink > 1:
        raise ValueError(f"缺少普通源文件 {name}")
    return file.read_bytes()


def payload(home):
    # Explicit allowlist. Do not recursively copy a checkout or existing private data.
    files = {name: source_bytes("templates/" + name) for name in PAGES}
    files.update({name: source_bytes(name) for name in SCRIPTS})
    files[".gitignore"] = source_bytes("templates/gitignore.txt")
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
    files["config.json"] = (json.dumps({"start_date": str(today)}) + "\n").encode()
    shell, python = ("PowerShell", "python") if os.name == "nt" else ("POSIX shell", "python3")
    command = f"{python} -I -B -X utf8 {script_argument(home / 'context.py')}"
    recall = f"{python} -I -B -X utf8 {script_argument(home / 'recall.py')} --stdin"
    snippet = source_bytes("templates/global-snippet.md").decode("utf-8")
    files["GLOBAL.md"] = (snippet.replace("{{SHELL}}", shell)
                          .replace("{{RECALL_COMMAND}}", recall)
                          .replace("{{CONTEXT_COMMAND}}", command).encode("utf-8"))
    return files


def install(home, files):
    destination(home)
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    for name in FOLDERS:
        folder = home / name
        if folder.resolve() != folder:
            raise ValueError("拒绝向链接目录写入。")
        folder.mkdir(mode=0o700)
    for name, data in files.items():
        file = home / name
        if file.resolve() != file:
            raise ValueError("拒绝向链接写入。")
        with open(file, "xb", opener=lambda p, flags: os.open(p, flags, 0o600)) as out:
            out.write(data)


def extend(path, apply, lang='zh-CN'):
    # Reuse private-home validation and exclusive file creation. Do not run vault setup.
    source_bytes("obsidian/setup.py")
    setup = runpy.run_path(str(SOURCE / "obsidian" / "setup.py"))
    home = setup["destination"](path)
    setup["check"](home / "review", folder=True)
    setup["git_boundary"](home / "review")
    files = {}
    for name in EXTENSION:
        target = home / name
        incoming = source_bytes(name)
        if not setup["check"](target, optional=True):
            files[target] = incoming
        elif target.read_bytes().replace(b"\r\n", b"\n") != incoming.replace(b"\r\n", b"\n"):
            raise ValueError(f"已有不同版本的 {name}，已保留原件。请先比较差异。")
    print(f"Existing private directory: {home}" if lang == "en" else
              f"已有私人目录　{home}")
    if (home / "context.py").read_bytes() != source_bytes("context.py"):
        print("Keeping the existing startup script. It may print full versioned records. Keep reference cards in local/recall." if lang == "en" else
              "保留现有启动脚本。它可能全文显示版本化记录，请仅在 local/recall 使用参考卡。")
    print(f"Missing tools and guides: {len(files)}" if lang == "en" else
              f"新增工具与说明 {len(files)} 个。")
    for target in files:
        print("  " + str(target.relative_to(home)))
    if apply:
        setup["install"](home, [], files)
        print("Installed missing tools. Existing startup scripts, global instructions, schedules and notes are unchanged." if lang == "en" else
              "已补齐工具。保留原有启动脚本、全局规则、定时任务和记忆。")
    else:
        print("Preview only. No files written. Check the list before adding --apply." if lang == "en" else
              "仅预览，未写入。确认后加 --apply。")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--home", type=Path, default=Path.home() / "brain", help="私人目录，默认 ~/brain")
    parser.add_argument("--apply", action="store_true", help="确认创建文件")
    parser.add_argument("--extend", action="store_true", help="仅向已有私人目录补齐检索与复盘工具")
    parser.add_argument("--lang", choices=("zh-CN", "en"), default="zh-CN",
                        help="Language for setup messages. Installed files keep their names and contents.")
    args = parser.parse_args()
    lang = args.lang
    try:
        if args.extend:
            extend(args.home, args.apply, lang)
            return
        home = destination(args.home)
        files = payload(home)
        print(f"Private directory: {home}" if lang == "en" else
              f"私人目录　{home}")
        print("Folders: " + ", ".join(FOLDERS) if lang == "en" else "目录　" + "、".join(FOLDERS))
        print("Files: " + ", ".join(files) if lang == "en" else "文件　" + "、".join(files))
        if not args.apply:
            print("Preview only. No files written. Check the destination and contents before adding --apply." if lang == "en" else
              "仅预览，未写入。确认路径和内容后加 --apply。")
            return
        install(home, files)
    except (OSError, RuntimeError, ValueError) as error:
        if lang == "en":
            parser.exit(1, f"Setup stopped. Check the destination before retrying. Original detail: {error}\n")
        parser.exit(1, f"初始化停止。{error}\n")
    print("Created the private directory. Review GLOBAL.md before merging its marked block into your global instructions." if lang == "en" else
              "已创建私人目录。检查 GLOBAL.md 后自行合并到全局规则。")
    print("Codex settings are unchanged. No skills or Git repository were installed. Daily review is off." if lang == "en" else
              "未修改 Codex 配置、安装技能、创建 Git 仓库或启用复盘。")


if __name__ == "__main__":
    main()
