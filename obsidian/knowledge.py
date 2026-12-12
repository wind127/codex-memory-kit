"""Read-only, on-demand search and wiki links for the local Obsidian vault."""
import argparse
import json
import os
import re
import stat
import unicodedata
from pathlib import Path
from urllib.parse import quote

VAULT = Path(__file__).resolve().parent / "local" / "知识库"
SKIP = {"06-项目笔记", "09-模板", "99-附件", "projects", "people", "proposed"}
MAX_SNIPPET = 160
MAX_BYTES = 2 * 1024 * 1024
MAX_TARGET_BYTES = 512


def fold(value):
    return unicodedata.normalize("NFC", value).casefold()


def safe_stat(path):
    """Refuse symlinks, Windows junctions and other reparse points."""
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise ValueError("不支持链接或重解析点")
    return info


def catalog():
    for folder in (VAULT.parent, VAULT):
        if not stat.S_ISDIR(safe_stat(folder).st_mode):
            raise ValueError("未找到知识库目录")
    files = {}
    stack = [VAULT]
    while stack:
        folder = stack.pop()
        try:
            safe_stat(folder)
            children = list(folder.iterdir())
        except (OSError, ValueError):
            if folder == VAULT:
                raise
            continue
        for path in children:
            if (not path.name.isprintable() or path.name.startswith(".")
                    or fold(path.name) in SKIP or "\\" in path.name or ":" in path.name):
                continue
            try:
                info = safe_stat(path)
            except (OSError, ValueError):
                continue
            if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_HIDDEN:
                continue
            if stat.S_ISDIR(info.st_mode):
                stack.append(path)
            elif (path.suffix.lower() == ".md" and stat.S_ISREG(info.st_mode)
                  and info.st_nlink == 1 and info.st_size <= MAX_BYTES):
                files[path.relative_to(VAULT).as_posix()] = path
    return files


def read_note(path):
    """Skip unusable notes. Only catalogued files may be opened."""
    try:
        folder = VAULT.parent.parent
        for part in path.parent.relative_to(folder).parts:
            folder = folder / part
            if not stat.S_ISDIR(safe_stat(folder).st_mode):
                return None
        info = safe_stat(path)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            return None
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
        with os.fdopen(os.open(path, flags | getattr(os, "O_BINARY", 0)), "rb") as stream:
            opened = os.fstat(stream.fileno())
            if (not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1
                    or (os.name != "nt" and not os.path.samestat(info, opened))):
                return None
            data = stream.read(MAX_BYTES + 1)
        if len(data) <= MAX_BYTES and b"\0" not in data:
            return data.decode("utf-8-sig")
    except (OSError, ValueError):
        pass
    return None


def excerpt(line, folded, offset):
    # Unicode case folding may expand characters, for example ß into ss.
    if len(folded) != len(line):
        for index, char in enumerate(line):
            offset -= len(char.casefold())
            if offset < 0:
                offset = index
                break
    start = max(0, offset - 45)
    text = line[start:start + MAX_SNIPPET]
    return "".join(c if c.isprintable() else " " for c in text).strip()


def search(files, words, limit):
    terms = set(fold(" ".join(words)).split())
    if not terms:
        raise ValueError("请提供搜索词")
    matches = []
    for name in sorted(files, key=lambda n: (fold(n), n)):
        raw = read_note(files[name])
        if raw is None:
            continue
        raw = unicodedata.normalize("NFC", raw)
        title, body = fold(name[:-3]), raw.casefold()
        if not all(t in title or t in body for t in terms):
            continue
        result = {"path": name, "line": 0, "snippet": name[:-3][:MAX_SNIPPET]}
        best = 0
        for number, line in enumerate(raw.splitlines(), 1):
            folded = line.casefold()
            hits = [folded.find(t) for t in terms if t in folded]
            if len(hits) > best:
                best = len(hits)
                result.update(line=number, snippet=excerpt(line, folded, min(hits)))
                if best == len(terms):
                    break
        rank = sum(t in title for t in terms)
        matches.append((rank, best, result))
    matches.sort(key=lambda item: (-item[0], -item[1]))
    return {"results": [item[2] for item in matches[:limit]]}


FENCE = re.compile(r"^\s*(\x60{3,}|~{3,})")
MARKUP = re.compile(r"(?<!\\)(<!--|-->|%%|\x60+|\[\[([^\[\]\r\n]+)\]\])")


def targets(raw):
    fence = ""
    closing = ""
    for line in raw.splitlines():
        plain = line.lstrip(" \t>")
        match = FENCE.match(plain)
        if fence:
            if match and match[1].startswith(fence) and not plain[match.end():].strip():
                fence = ""
            continue
        if match and not closing:
            fence = match[1]
            continue
        if line.startswith(("    ", "\t")) and not closing:
            continue
        if not line.strip() and closing.startswith("\x60"):
            closing = ""
        for token in MARKUP.finditer(line):
            if closing:
                if token[1] == closing:
                    closing = ""
            elif token[2]:
                target = token[2].split("|", 1)[0].split("#", 1)[0].strip().rstrip("\\")
                if target and target.isprintable():
                    yield target
            elif token[1] != "-->":
                closing = "-->" if token[1] == "<!--" else token[1]


def without_extension(name):
    return name[:-3] if name.lower().endswith(".md") else name


def link_index(files):
    # Only resolve against the allowlisted catalog, including for CLI arguments.
    index = {}
    for name in files:
        full = fold(name[:-3])
        for key in {full, full.rsplit("/", 1)[-1], "./" + full}:
            index.setdefault(key, []).append(name)
    return index


def link_key(target):
    """Only an in-scope path may be looked up or reported as unresolved."""
    if not target.isprintable() or len(target.encode("utf-8")) > MAX_TARGET_BYTES:
        return None
    key = without_extension(target.strip().replace("\\", "/"))
    parts = key.removeprefix("./").split("/")
    if re.search(r'[<>:"|?*#\[\]^]', key) or parts[0] == "~":
        return None
    for part in parts:
        if (not part or part.startswith(".") or part.endswith(".") or part != part.strip()
                or fold(part) in SKIP or len(part.encode("utf-8")) > 255):
            return None
    return fold(key)


def links(files, index, note):
    groups = {k: set() for k in ("outgoing", "backlinks", "missing", "ambiguous")}
    for name, path in files.items():
        for target in targets(read_note(path) or ""):
            key = link_key(target)
            if key is None:
                continue
            matches = index.get(key, [])
            if name == note:
                if len(matches) == 1:
                    groups["outgoing"].add(matches[0])
                else:
                    kind = "ambiguous" if matches else "missing"
                    groups[kind].add(without_extension(target))
            elif matches == [note]:
                groups["backlinks"].add(name)
    return {"path": note, **{k: sorted(v, key=lambda n: (fold(n), n)) for k, v in groups.items()}}


def run(args):
    files = catalog()
    if args.command == "search":
        if not 1 <= args.limit <= 50:
            raise ValueError("--limit 的范围是 1 到 50")
        return search(files, args.words, args.limit)
    index = link_index(files)
    matches = index.get(link_key(args.note), [])
    if not matches:
        raise ValueError("未找到可检索的笔记，请使用库内相对路径")
    if len(matches) > 1:
        raise ValueError("笔记同名，请使用库内完整相对路径\n" + "\n".join(sorted(matches)))
    note = matches[0]
    if read_note(files[note]) is None:
        raise ValueError("无法读取此笔记，请检查文件及 UTF-8 编码")
    if args.command == "open":
        return {"path": note, "uri": "obsidian://open?path=" + quote(str(files[note]), safe="")}
    return links(files, index, note)


def display(result):
    if "results" in result:
        if not result["results"]:
            print("没有匹配的笔记。")
        for item in result["results"]:
            line = item["line"] or "标题"
            print(f'{item["path"]} · {line}  {item["snippet"]}')
    elif "uri" in result:
        print(result["path"], result["uri"], sep="\n")
    else:
        print(result["path"])
        for key, label in (("outgoing", "出链"), ("backlinks", "反向链接"),
                           ("missing", "未解析"), ("ambiguous", "同名待确认")):
            print(label, "、".join(result[key]) or "无")


def main():
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS,
                        help="以 JSON 输出结果")
    parser = argparse.ArgumentParser(description=__doc__, parents=[common])
    commands = parser.add_subparsers(dest="command", required=True)
    find = commands.add_parser("search", parents=[common], help="按标题和正文搜索")
    find.add_argument("words", nargs="+", help="全部关键词均须匹配")
    find.add_argument("--limit", type=int, default=10, help="最多返回 1 到 50 篇")
    for action, tip in (("links", "查找双链"), ("open", "仅输出 Obsidian 链接")):
        cmd = commands.add_parser(action, parents=[common], help=tip)
        cmd.add_argument("note", help="笔记标题或库内相对路径")
    args = parser.parse_args()
    try:
        result = run(args)
    except OSError:
        parser.error("请确认知识库目录存在且可读")
    except ValueError as exc:
        parser.error(str(exc))
    if getattr(args, "json", False):
        print(json.dumps(result, ensure_ascii=False))
    else:
        display(result)


if __name__ == "__main__":
    main()
