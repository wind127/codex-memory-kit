"""从选定完整自然周期的每日复盘与手记生成脱敏草稿。"""
import argparse
from collections import Counter, defaultdict
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import stat
import sys

ROOT = Path(__file__).absolute().parents[1]
BEIJING = dt.timezone(dt.timedelta(hours=8))
DAY = dt.timedelta(days=1)
LABELS = {"missing": "缺少日报", "partial": "漏读或格式不完整", "empty": "无可核对记录", "before_start": "早于配置起始日"}
KEY = re.compile(r"<!-- key ([0-9a-f]{64}) -->")
STATUS = re.compile(r"状态　(待审|已采纳|已拒绝)(?:[\s，。 （(].*)?")


def date(text):
    if not isinstance(text, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", text):
        raise ValueError("日期请使用 YYYY-MM-DD")
    return dt.date.fromisoformat(text)


def window(period, end, today):
    boundary = {"day": today, "week": today - DAY * today.weekday(), "month": today.replace(day=1)}[period]
    last = date(end) if end is not None else boundary - DAY
    if last >= today:
        raise ValueError("只能选择已结束的北京时间周期")
    if period == "week" and last.weekday() != 6:
        raise ValueError("周报结束日须为周日")
    if period == "month" and (last + DAY).day != 1:
        raise ValueError("月报结束日须为月末")
    first = {"day": last, "week": last - DAY * last.weekday(), "month": last.replace(day=1)}[period]
    return first, last


def check(path, directory=False):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    if (not kind(info.st_mode) or path.resolve() != path or
            getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT or
            (not directory and info.st_nlink != 1)):
        raise ValueError("拒绝链接或异常文件")
    return True


def read(path):
    return path.read_text(encoding="utf-8-sig") if check(path) else None


def note_counts(text, allowed):
    counts = Counter()
    for line in text.splitlines():
        match = re.fullmatch(r"(?:-\s+)?(\d{4}-\d\d-\d\d)\s+.+", line.strip())
        if match and match[1] in allowed:
            counts[match[1]] += 1
    return counts


def daily(path, day, notes, states):
    if not check(path):
        return "missing"
    # Keep structural markers only, never retain proposal fields or free text.
    heading = re.compile(r"^## " + day.replace("-", "") + r"-\d+ · .+")
    tail = []
    has_summary = valid_header = False
    headings = count = 0
    key = None
    with path.open(encoding="utf-8-sig") as stream:
        for i, line in enumerate(stream):
            line = line.rstrip()
            if i == 0:
                valid_header = line == f"# {day} 工作复盘"
            if i == 2:
                has_summary = bool(line) and not line.startswith(("#", "<!--", "复盘完成。", "有漏读，待补做。"))
            if not line:
                continue
            if key:
                status = STATUS.fullmatch(line)
                if not status:
                    return "partial"
                states[key].append((day, status[1]))
                count += 1
                key = None
            marker = None
            if line.startswith("## "):
                if not heading.match(line):
                    return "partial"
                headings += 1
                marker = "entry"
            elif line.startswith("<!-- key"):
                match = KEY.fullmatch(line)
                if not match or tail[-1:] != ["entry"]:
                    return "partial"
                key = match[1]
            elif line in ("复盘完成。", "<!-- reviewed -->"):
                marker = line
            tail = tail[-1:] + [marker]
    if not tail:
        return "empty"
    if not valid_header or not has_summary or tail[-1] != "<!-- reviewed -->" or headings != count:
        return "partial"
    return "covered" if count or notes else "empty"


PERIOD_NAMES = {'day': '日', 'week': '周', 'month': '月'}
DIARY = "01-每日笔记"
GROWTH = "08-个人成长"
CHECKBOX = re.compile(r"^[-+*]\s+\[([ xX])\](?:\s+(.*))?$")


def vault_path(root):
    folder = root
    for part in ("local", "知识库", DIARY):
        folder = folder / part
        if not check(folder, directory=True):
            raise ValueError("缺少知识库或每日笔记目录")
    return folder.parent


def journal_lines(stream):
    """Yield visible lines only. Skip ambiguous blocks instead of evaluating Markdown."""
    metadata = False
    fence = comment = None
    for i, raw in enumerate(stream):
        line = raw.strip()
        if i == 0 and line == "---":
            metadata = True
            continue
        if metadata:
            metadata = line not in ("---", "...")
            continue
        if fence:
            if line.startswith(fence) and not line.strip(fence[0]):
                fence = None
            continue
        if comment:
            if comment in line:
                comment = None
            continue
        if not line or raw.startswith(("    ", "\t")) or line.startswith(">"):
            continue
        marker = re.match(r"^`{3,}|^~{3,}", line)
        if marker:
            fence = marker[0]
            continue
        if "<!--" in line or "%%" in line:
            for start, stop in (("<!--", "-->"), ("%%", "%%")):
                if start in line and stop not in line.partition(start)[2]:
                    comment = stop
            continue
        if line.startswith(("#", "<", "`", "[[", "![[", "{{")):
            continue
        yield line


def journal_report(root, selected):
    folder = vault_path(root) / DIARY
    gaps = {"missing": [], "empty": []}
    links = []
    latest = {}
    open_days = Counter()
    for d in selected:
        day = str(d)
        path = folder / (day + ".md")
        if not check(path):
            gaps["missing"].append(day)
            continue
        recorded = False
        tasks = {}
        with path.open(encoding="utf-8-sig") as stream:
            for line in journal_lines(stream):
                mark = CHECKBOX.fullmatch(line)
                text = " ".join((mark[2] or "").split()) if mark else line
                if text in ("日期自行填写。", "写下最重要的一件事", day) or not any(c.isalnum() for c in text):
                    continue
                recorded = True
                if mark:
                    token = hashlib.sha256(text.encode("utf-8")).digest()
                    tasks[token] = mark[1] != " "
        if recorded:
            links.append(f"[[{DIARY}/{day}|{day}]]")
        else:
            gaps["empty"].append(day)
        latest.update(tasks)
        open_days.update(token for token, done in tasks.items() if not done)
    repeated = {token for token, count in open_days.items() if count >= 2}
    return dict(recorded=len(links), links=links, gaps=gaps,
                completed=sum(latest.values()), unfinished=len(latest) - sum(latest.values()),
                repeated=len(repeated), resolved=sum(latest[token] for token in repeated))


def summarize(root, period, end=None, today=None, *, vault=False, since=None):
    today = today or dt.datetime.now(BEIJING).date()
    first, last = window(period, end, today)
    check(root, directory=True)
    config = read(root / "config.json")
    start = first if config is None else date(json.loads(config)["start_date"])
    if since:
        start = max(start, date(since))
    if start > today or start > last:
        raise ValueError("所选周期早于配置起始日")
    check(root / "proposed", directory=True)
    selected = [first + DAY * i for i in range((last - first).days + 1)]
    inbox = read(root / "inbox.md")
    notes = note_counts(inbox or "", {str(d) for d in selected if d >= start})
    gaps = {key: [] for key in LABELS}
    states = defaultdict(list)
    for d in selected:
        day = str(d)
        result = "before_start" if d < start else daily(
            root / "proposed" / f"{day}.md", day, notes[day], states)
        if result != "covered":
            gaps[result].append(day)
    covered = len(selected) - sum(map(len, gaps.values()))
    totals = Counter(status for rows in states.values() for _, status in rows)
    duplicates = sum(len(rows) - 1 for rows in states.values())
    conflicts = sum(len({s for _, s in rows}) > 1 for rows in states.values())
    stale = sum(any(s == "待审" and (last - date(d)).days >= 7 for d, s in rows) for rows in states.values())
    actions = []
    if inbox is None:
        actions.append("核实手记文件是否缺失。")
    if gaps['missing'] or gaps['partial']:
        actions.append("按缺口日期补查已授权资料，再核对日报。")
    if gaps['empty']:
        actions.append("核对空白日是否确无活动或存在漏记。")
    if duplicates:
        actions.append("核对重复主题是否来自独立证据。")
    if conflicts:
        actions.append("同一主题标记不一致，请人工核对时间和适用范围。")
    if stale:
        actions.append("核对已满七天的待审记录是否仍适用。")
    if totals['待审']:
        actions.append("需要逐条审阅时，单独确认可查范围。")
    questions = []
    if period == "month":
        questions = ["哪些偏好在不同日期有独立证据，值得修订个人档案？", "哪些旧约定已失效，哪些仅适用于单个项目？", "哪些反例或覆盖缺口需要先核实？"]
    data = dict(period=period, start=str(first), end=str(last), timezone="UTC+08:00",
                complete=covered == len(selected) and inbox is not None,
                days=len(selected), covered=covered, gaps=gaps, inbox_available=inbox is not None,
                notes=sum(notes.values()), proposals=sum(totals.values()), pending=totals['待审'],
                duplicates=duplicates, conflicts=conflicts, stale=stale, actions=actions, questions=questions)
    if vault:
        journal = journal_report(root, [d for d in selected if d >= start])
        data.update(journal=journal, ledger_complete=data['complete'],
                    journal_complete=journal['recorded'] == len(selected))
        data['complete'] = data['ledger_complete'] and data['journal_complete']
        questions.append("哪一项行动留下了可核验的结果？下一步何时能完成？")
        if journal['repeated'] > journal['resolved']:
            questions.append("哪些反复出现的未完成事项需要拆小、改期或取消？")
        if not data['journal_complete']:
            questions.append("没有日记记录的日期，是否有进展尚未记下？")
    return data


def render(data):
    title = PERIOD_NAMES[data['period']]
    state = '完整' if data['complete'] else '未全'
    lines = [f"# {title}复盘草稿（{state}）", '', f"北京时间 {data['start']} 至 {data['end']}，覆盖 {data['covered']}/{data['days']} 天。", '',
             f"手记 {data['notes']} 条，提案 {data['proposals']} 条，其中待审 {data['pending']} 条。",
             f"重复 {data['duplicates']} 条，状态冲突 {data['conflicts']} 个主题，待审满七天 {data['stale']} 个主题。"]
    for key, days in data['gaps'].items():
        if days:
            lines += ['', LABELS[key] + '　' + '、'.join(days)]
    if 'journal' in data:
        j = data['journal']
        ledger_state = '完整' if data['ledger_complete'] else '未全'
        diary_state = '完整' if data['journal_complete'] else '未全'
        lines += ['', '## 日记与行动', '',
                  f"账本{ledger_state}，日记{diary_state}。有日记记录 {j['recorded']}/{data['days']} 天。",
                  f"按最后一次标记，已勾选 {j['completed']} 项，未完成 {j['unfinished']} 项。",
                  f"跨日重复未完成 {j['repeated']} 项，其中后来勾选 {j['resolved']} 项。"]
        for key, label in [('missing', '缺少日记'), ('empty', '无有效日记内容')]:
            if j['gaps'][key]:
                lines += ['', label + '　' + '、'.join(j['gaps'][key])]
        if j['links']:
            lines += ['', '有记录的日记', '', '、'.join(j['links'])]
    prompt_title = '反思问题' if 'journal' in data else '档案修订问题'
    for title, key in [('行动项', 'actions'), (prompt_title, 'questions')]:
        if data[key]:
            lines += ['', '## ' + title, ''] + ['- ' + item for item in data[key]]
    return '\n'.join(lines) + '\n'


def save(root, data):
    if 'journal' in data:
        folder = vault_path(root) / GROWTH
        stem = f"{PERIOD_NAMES[data['period']]}复盘-{data['end']}"
    else:
        folder = root / 'local'
        stem = f"review-{data['period']}-{data['end']}"
    if not check(folder, directory=True):
        folder.mkdir(mode=0o700)
    check(folder, directory=True)
    content = render(data).encode('utf-8')
    version = hashlib.sha256(content).hexdigest()[:16]
    for suffix in ('', '-' + version):
        path = folder / (stem + suffix + '.md')
        if not check(path):
            with path.open('xb') as out:
                out.write(content)
            break
        if path.read_bytes() == content:
            break
    else:
        raise FileExistsError
    return path.relative_to(root).as_posix()


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--period', choices=('day', 'week', 'month'), required=True)
    parser.add_argument('--end', metavar='YYYY-MM-DD')
    parser.add_argument('--since', metavar='YYYY-MM-DD', help='限定最早读取日，只能缩小配置范围')
    parser.add_argument('--json', action='store_true')
    parser.add_argument('--vault', action='store_true', help='附加选定日期的日记统计，保存时写入知识库的 08-个人成长')
    parser.add_argument('--apply', action='store_true', help='在 local/ 新建草稿')
    args = parser.parse_args()
    data = summarize(ROOT, args.period, args.end, vault=args.vault, since=args.since)
    if args.apply:
        data['draft'] = save(ROOT, data)
    if args.json:
        print(json.dumps(data, ensure_ascii=False))
    else:
        print(render(data), end='')
        if args.apply:
            print('草稿路径　' + data['draft'])


if __name__ == '__main__':
    try:
        main()
    except FileExistsError:
        sys.exit('草稿已存在，拒绝覆盖。')
    except (KeyError, TypeError, ValueError, OSError, RuntimeError, OverflowError):
        sys.exit('请检查周期结束日、配置起始日和文件安全性。仅支持已结束的自然日、周（日止）、月（月末止）。')
