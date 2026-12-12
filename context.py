"""Read shared memory and the one page matching the current directory."""

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import os
from pathlib import Path
import runpy
import subprocess

BASE = Path(__file__).resolve().parent


def project_root(cwd):
    here = Path(cwd).resolve(strict=True)
    if not any(os.path.lexists(folder / ".git") for folder in (here, *here.parents)):
        return here

    # Resolve Git from PATH, never from a relative entry or Windows' implicit cwd.
    name = "git.exe" if os.name == "nt" else "git"
    for folder in map(Path, os.get_exec_path()):
        git = folder / name
        if folder.is_absolute() and git.is_file() and os.access(git, os.X_OK):
            break
    else:
        raise ValueError("检测到 Git 项目，但找不到 Git。")

    # Ignore inherited GIT_DIR, GIT_WORK_TREE, etc. They can select another project.
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    result = subprocess.run(
        [str(git), "rev-parse", "--git-common-dir"], cwd=here, env=env,
        capture_output=True, encoding="utf-8", check=True, timeout=10,
    )
    path = result.stdout.rstrip("\r\n")
    if not path:
        raise ValueError("Git 未返回项目目录。")
    common = (here / path).resolve(strict=True)
    return common.parent if common.name == ".git" else common


def key(cwd):
    name = os.path.normcase(str(project_root(cwd))).replace(os.sep, "/")
    return hashlib.sha256(name.encode("utf-8")).hexdigest()[:24]


def read_page(path, optional=False, *, helpers=None, today=None):
    if path.resolve() != path:
        raise ValueError("不读取链接文件。")
    if optional and not path.exists():
        return ""
    if not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError(f"缺少普通记忆文件 {path.name}。")
    # Only recall.py resolves cards. Never emit raw versions at startup.
    helpers = helpers or load_helpers()
    today = today or datetime.now(timezone(timedelta(hours=8))).date()
    if path.stat().st_size > helpers["MAX_PAGE"]:
        raise ValueError("记忆页过大。")
    page = path.read_text(encoding="utf-8-sig")
    rows = page.splitlines()
    result = []
    for number, line in helpers["clean_lines"](page):
        if line.startswith("["):
            continue
        try:
            entry = helpers["parse"](line, False)
        except ValueError:
            continue
        if entry["start"] <= today and helpers["safe_text"](entry["text"]):
            result.append(rows[number - 1])
    return "\n".join(result).strip()


def load_helpers():
    script = BASE / "recall.py"
    if script.resolve() != script or not script.is_file() or script.stat().st_nlink != 1:
        raise ValueError("缺少同版的 recall.py 或检测到链接。")
    return runpy.run_path(str(script))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--key", action="store_true", help="只显示当前项目键")
    args = parser.parse_args()
    try:
        k = key(Path.cwd())
        if args.key:
            print(k)
            return
        helpers = load_helpers()
        pages = [read_page(BASE / name, helpers=helpers) for name in ("me.md", "voice.md", "facts.md")]
        pages.append(read_page(BASE / "projects" / f"{k}.md", optional=True, helpers=helpers))
        print("\n\n".join(page for page in pages if page))
        print("当前项目键", k)
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"无法读取当前项目的记忆。{error}\n")


if __name__ == "__main__":
    main()
