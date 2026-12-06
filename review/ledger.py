"""Review in a private installation. Only proposed/YYYY-MM-DD.md is writable."""
import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
STORE = ROOT / "proposed"
TODAY = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
DONE = "<!-- reviewed -->"
SECRET = re.compile(
    r"https?://\S+|[\w.+-]+@[\w.-]+\.\w+|[A-Za-z0-9+/=_-]{32,}"
    r"|(?:sk-|ghp_|Bearer\s+)\S+|(?:api[_-]?key|密码|密钥|token|password)\s*[:：=]\s*\S+",
    re.I,
)
TARGET = re.compile(
    r"(?:(?:me|voice|facts|decisions|taste)\.md|projects/[0-9a-f]{24}\.md"
    r"|skills/[a-z][a-z0-9-]{0,62}/SKILL\.md)"
)


def read(path):
    if path.resolve() != path or (path.exists() and path.stat().st_nlink > 1):
        raise ValueError("拒绝链接文件")
    return path.read_text(encoding="utf-8-sig") if path.exists() else ""


def date(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        raise ValueError("日期必须为 YYYY-MM-DD")
    return dt.date.fromisoformat(value)


def first_day():
    raw = read(ROOT / "config.json")
    try:
        first = date(json.loads(raw)["start_date"])
    except (KeyError, TypeError, ValueError):
        raise ValueError("请在私有目录运行，检查 config.json 中的 start_date") from None
    if first > TODAY:
        raise ValueError("start_date 不能晚于北京时间今天")
    return first


def day(value):
    if not first_day() <= date(value) < TODAY:
        raise ValueError("只能复盘起始日以来的完整自然日")
    return value


def pending():
    current = first_day()
    missing = []
    while current < TODAY:
        if DONE not in read(STORE / f"{current}.md").splitlines():
            missing.append(str(current))
        current += dt.timedelta(days=1)
    return missing


def clean(value, limit):
    if (not isinstance(value, str) or not value.strip() or len(value) > limit
            or re.search(r"[\x00-\x1f\x7f<>]|\]\s*\(", value)
            or len(value.splitlines()) != 1 or SECRET.search(value)):
        raise ValueError("摘要格式无效或疑似含敏感信息")
    return value.strip()


def inbox(value):
    day(value)
    path = ROOT / "inbox.md"
    if not path.is_file():
        raise ValueError("手记文件缺失")
    valid, malformed = [], []
    for i, line in enumerate(read(path).splitlines(), 1):
        line = line.strip()
        if not line or line.startswith(("#", "每条一行", "<!--")):
            continue
        m = re.match(r"^(?:-\s+)?(\d{4}-\d\d-\d\d)\s+(.+)$", line)
        try:
            date(m[1])
        except (ValueError, TypeError):
            malformed.append(i)
            continue
        if m[1] == value:
            valid.append([i, SECRET.sub("[已隐去]", m[2])])
    return dict(lines=valid, undated=malformed)


def save(record):
    value = day(record["day"])
    path = STORE / f"{value}.md"
    existing = read(path)
    if DONE in existing.splitlines():
        return []
    if not isinstance(record["items"], list) or not isinstance(record["issues"], list):
        raise ValueError("items 和 issues 必须是数组")
    coverage = clean(record["coverage"], 200)
    gaps = [clean(v, 140) for v in record["issues"]]
    keys = set()
    for report in STORE.glob("????-??-??.md"):
        keys.update(re.findall(r"^<!-- key ([a-f0-9]+) -->$", read(report), re.M))

    entries, added = [], []
    index = max((int(s) for s in re.findall(r"^## \d{8}-(\d+) ", existing, re.M)), default=0)
    for item in record["items"]:
        target = item["target"]
        if not TARGET.fullmatch(target):
            raise ValueError("正式文件目标不在允许列表")
        scope = clean(item["scope"], 80)
        topic = clean(item["topic"], 64)
        basis = clean(item["basis"], 350)
        change = clean(item["change"], 400)
        key = hashlib.sha256((target + "\n" + topic.casefold()).encode()).hexdigest()
        if key in keys:
            continue
        keys.add(key)
        index += 1
        number = value.replace("-", "") + f"-{index:02}"
        added.append(number)
        entries.append(
            f"## {number} · {topic}\n\n<!-- key {key} -->\n状态　待审\n\n"
            f"范围　{scope}\n\n目标　{target}\n\n依据　{basis}\n\n拟写入　{change}\n"
        )

    suffix = "有漏读，待补做。\n" + "\n".join("- " + v for v in gaps) if gaps else "复盘完成。\n" + DONE
    if gaps and not added and existing.endswith(suffix + "\n"):
        return []
    header = f"# {value} 工作复盘\n\n" if not existing else "\n"
    final = "\n".join([header + coverage + "\n", *entries, suffix]) + "\n"
    STORE.mkdir(exist_ok=True)
    if read(path) != existing:
        raise ValueError("复盘记录已变化，请重试")
    with path.open("a" if existing else "x", encoding="utf-8", newline="\n") as out:
        out.write(final)
    return added


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="cmd", required=True)
    commands.add_parser("pending")
    commands.add_parser("inbox").add_argument("date")
    commands.add_parser("save", help="Read a JSON summary from stdin")
    args = parser.parse_args()
    if args.cmd == "pending":
        result = pending()
    elif args.cmd == "inbox":
        result = inbox(args.date)
    else:
        first_day()
        result = save(json.loads(sys.stdin.read().lstrip("\ufeff")))
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except (OSError, TypeError, KeyError, ValueError) as error:
        sys.exit(str(error))
