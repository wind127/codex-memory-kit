"""从标准输入接收 Markdown。默认只预览目标，显式 --apply 才新建笔记。"""
import argparse
import os
import re
import stat
import sys
import unicodedata
from pathlib import Path

BASE = Path(__file__).resolve().parent
MAX_BYTES = 2 * 1024 * 1024
FOLDERS = {
    "卡片": "02-知识卡片",
    "论文": "03-科研论文",
    "AI": "04-AI技术",
    "灵感": "05-灵感想法",
    "阅读": "07-阅读收藏",
    "成长": "08-个人成长",
}


def check_parents(folder):
    current = BASE
    for part in folder.relative_to(BASE).parts:
        current = current / part
        info = current.lstat()
        if (not stat.S_ISDIR(info.st_mode)
                or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError("目标必须是普通目录，不能使用链接或重解析点")


def destination(title, category):
    if any(c in title for c in "#[]^|"):
        raise ValueError("标题不能含有双链保留字符 # [ ] ^ |")
    device = title.partition(".")[0].rstrip()
    if (not title or title.strip() != title or title.startswith(".")
            or not title.isprintable() or title.endswith(".") or re.search(r'[<>:"/\\|?*]', title)
            or re.fullmatch(r"CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³]", device, re.I)
            or len((title + ".md").encode("utf-8")) > 255):
        raise ValueError("请使用有效的文件名，含后缀最长 255 个 UTF-8 字节")

    folder = BASE / "local" / "知识库" / FOLDERS[category]
    check_parents(folder)
    path = folder / (title + ".md")
    # Match knowledge.py across case-sensitive and decomposing filesystems.
    key = unicodedata.normalize("NFC", path.name).casefold()
    if any(unicodedata.normalize("NFC", p.name).casefold() == key for p in folder.iterdir()):
        raise ValueError("该分类下已有同名笔记，请换一个标题")
    return path


def render(title, body):
    if not body.strip() or "\x00" in body:
        raise ValueError("请通过标准输入提供非空 Markdown 正文")
    # Keep YAML front matter at the start of the file.
    if body.startswith("---\n") or re.search(r"^ {0,3}#(?:[ \t]|$)", body, re.M):
        return body
    return f"# {title}\n\n{body}"


def create(path, data):
    """Use exclusive creation even if another process wrote the note after preview."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
    if os.open in os.supports_dir_fd and hasattr(os, "O_NOFOLLOW"):
        # Pin each directory from the trusted script root without traversing symlinks.
        mode = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        folder = os.open(BASE, mode)
        try:
            for part in path.parent.relative_to(BASE).parts:
                child = os.open(part, mode, dir_fd=folder)
                os.close(folder)
                folder = child
            fd = os.open(path.name, flags, 0o600, dir_fd=folder)
        finally:
            os.close(folder)
    else:
        # Platforms without dir_fd cannot pin the parent directory. Recheck it
        # immediately before the exclusive open, without any intervening input.
        check_parents(path.parent)
        fd = os.open(path, flags, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--title", required=True, help="笔记标题，不带 .md 后缀")
    parser.add_argument("--category", choices=FOLDERS, default="灵感")
    parser.add_argument("--apply", action="store_true", help="新建一篇不超过 2 MiB 的 UTF-8 笔记")
    args = parser.parse_args()
    try:
        raw = sys.stdin.buffer.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("输入超过 2 MiB")
        body = raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
        data = render(args.title, body).encode("utf-8")
        if len(data) > MAX_BYTES:
            raise ValueError("笔记含标题超过 2 MiB")
        path = destination(args.title, args.category)
        if args.apply:
            create(path, data)
        print("已新建" if args.apply else "预览，未写入", path.relative_to(BASE / "local" / "知识库").as_posix())
    except UnicodeError:
        parser.error("请输入有效的 UTF-8 文本")
    except OSError:
        parser.error("请确认分类目录存在、笔记尚未创建且有相应权限")
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
