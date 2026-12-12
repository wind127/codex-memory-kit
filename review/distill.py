"""从标准输入的 UTF-8 JSONL 提取一天的待核对候选。仅读取输入流，不保存结果。"""

import argparse
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import json
import re
import sys
from typing import NamedTuple
import unicodedata


TZ = timezone(timedelta(hours=8))
SOURCES = frozenset("codex chatgpt claude gemini cursor cline antigravity other".split())
FIELDS = {"source", "role", "chat_id", "turn_id", "timestamp", "text", "project_key"}
MAX_LINE = 2 * 1024 * 1024
MAX_BYTES = 64 * 1024 * 1024
MAX_ROWS = 100_000

# Match a WHOLE short statement. Nothing captured from its body becomes output.
# Alternatives in each topic are potential conflicts, not instructions to overwrite.
REPLIES = [
    ("回答篇幅", "偏好简洁回答。",
     r"(?:回答|回复)(?:要|请|尽量)?(?:简洁|简短|精简|简明扼要)(?:些|一点)?|"
     r"(?:简洁|简短|精简|简明扼要)(?:直接)?(?:的|地)?(?:回答|回复)|"
     r"(?:short|brief|concise) (?:answers|replies|responses)|keep (?:answers|replies) (?:short|brief|concise)"),
    ("回答篇幅", "偏好详细回答。",
     r"(?:回答|回复)(?:要|请|尽量)?(?:详细|详尽)(?:些|一点)?|(?:详细|详尽)(?:的|地)?(?:回答|回复)|"
     r"detailed (?:answers|replies|responses)"),
    ("回答顺序", "回答时先给结论。",
     r"(?:(?:回答|回复)时?)?先(?:说|给|给出|写|讲|看)结论"
     r"(?:,?再(?:解释|展开|(?:给出?|说|讲|看|说明|解释)(?:依据|理由|原因|细节|过程)))?|"
     r"(?:start|lead) with the conclusion"),
    ("回答顺序", "回答时先说明理由，再给结论。",
     r"先(?:解释|解释原因|说明理由|说明原因),?再(?:说|给|给出)结论"),
    ("回答格式", "偏好 Markdown 格式。",
     r"(?:(?:用|使用) *)?markdown(?: *格式)?(?:回答|回复|输出|排版)?|use markdown"),
    ("回答格式", "偏好纯文本格式。",
     r"(?:用|使用)?纯文本(?:格式)?(?:回答|回复|输出)?|(?:use )?plain text"),
    ("表格", "倾向用表格呈现。",
     r"(?:用|使用)?表格(?:呈现|展示|对比|比较|回答|输出)?|(?:use )?tables"),
    ("表格", "倾向避免使用表格。",
     r"(?:不|别|不要|不再)(?:用|使用)表格|避免(?:用|使用)?表格|avoid tables"),
    ("表情符号", "倾向避免使用表情符号。",
     r"(?:不|别|不要|不再|避免)(?:用|使用|加) *(?:表情符号|表情包|emoji)|avoid emojis?"),
    ("来源标注", "希望标注信息来源。",
     r"(?:回答时|回复时)?(?:标注|注明|标明|附上|给出)(?:信息)?(?:出处|来源)(?:链接)?|cite (?:your )?sources"),
]
for language, zh, en in [
        ("中文", "中文|汉语", "chinese"),
        ("简体中文", "简体中文|简中", "simplified chinese"),
        ("繁体中文", "繁体中文|繁中", "traditional chinese"),
        ("英文", "英文|英语", "english")]:
    REPLIES.append(("回答语言", f"偏好用{language}回答。",
                    rf"(?:用|使用)?(?:{zh})(?:的)?(?:回答|回复|交流|沟通|作答|输出)?|"
                    rf"(?:回答|回复)(?:用|使用)(?:{zh})|"
                    rf"(?:(?:respond|reply|answer) in |use )?{en}(?: replies| answers| responses)?"))

FACTS = [
    ("常用系统", r"我(?:常用)?的(?:主力)?(?:操作)?系统是|my (?:primary )?(?:os|operating system) is ",
     ["Windows", "macOS", "Linux"], "常用操作系统为 {}。"),
    ("常用终端", r"我常用的(?:命令行|shell)是|my (?:default )?shell is ",
     ["PowerShell", "Bash", "Zsh"], "常用命令行环境为 {}。"),
    ("常用编辑器", r"我(?:常用)?的(?:主力)?编辑器是|my (?:primary )?editor is ",
     ["VS Code", "Vim", "Neovim", "Emacs"], "常用编辑器为 {}。"),
    ("常用编程语言", r"我常用的编程语言是|my primary programming language is ",
     ["Python", "JavaScript", "TypeScript", "Go", "Rust", "Java", "C++"], "常用编程语言为 {}。"),
    ("时区", r"我的时区是|我使用的时区是|my time ?zone is ",
     ["北京时间", "UTC+8", "UTC+08:00", "东八区"], "使用北京时间（UTC+8）。"),
]
REGULAR_USE = r"我(?:主要|一直|长期|平时|日常|通常|常)(?:使用|用)(?:的是)?|i (?:mainly|usually) use "
RULES = [(topic, phrase, re.compile(pattern)) for topic, phrase, pattern in REPLIES]
ATTRIBUTES = [(topic, template.format(value),
               re.compile(rf"(?:{prefix}|{REGULAR_USE}) *{re.escape(value.lower()).replace(' ', ' *')}"))
              for topic, prefix, values, template in FACTS for value in values]

SCOPE = re.compile(
    r"(?:(?P<global>(?:在)?(?:所有|每个)(?:项目|对话|会话)(?:中|里)?|全局|"
    r"(?:in|across) all (?:projects|chats))|"
    r"(?:只|仅)?(?:在)?(?:本|这个|当前)项目(?:中|里)?|in this project) *,? *")
CORRECTION = re.compile(r"(?:(?:纠正|更正)(?:一下)?|我改主意了|correction|i changed my mind) *[:,]? *")
PAST = re.compile(r"(?:(我)?(?:以前|过去|之前|曾经|不再)|previously) *,? *")
PREFERENCE = re.compile(
    r"(?:我(?:个人|一直|长期|通常|更|比较|一般)?(?:偏好|喜欢|习惯|倾向于)|"
    r"(?:请|我希望你?)?(?:以后|今后|往后|从现在起|从今以后|每次|始终|默认|一律)"
    r"(?:(?:回答|回复)(?:时|(?=请|都|一律|默认|优先|尽量|始终)))? *,? *"
    r"(?:请)?(?:都|一律|默认|优先|尽量|始终)?(?:请)?|"
    r"i (?:generally |usually )?prefer |(?:please )?(?:always |by default,? |from now on,? )(?:please )?) *")
CHANGE = re.compile(r"(?:改用|改为|改成|switch to ) *")


class Statement(NamedTuple):
    scope: str
    kind: str
    topic: str
    candidate: str
    past: bool


def classify(text):
    """Require a first-person declaration or durable default, even after a correction."""
    if not isinstance(text, str) or len(text) > 160 or not text.isprintable():
        return None
    text = unicodedata.normalize("NFKC", text).casefold().strip()
    text = re.sub(r"[。.!]$", "", text).strip()
    scope = "范围待确认"
    if m := SCOPE.match(text):
        scope = "通用" if m["global"] else "仅本项目（缺项目键）"
        text = text[m.end():]
    correction = CORRECTION.match(text)
    if correction:
        text = text[correction.end():]
    past = PAST.match(text)
    if past:
        text = (past[1] or "") + text[past.end():]
    if re.fullmatch(r"我不喜欢(?:用|使用)?表格|i dislike tables", text):
        text = "我偏好避免使用表格"
    if re.fullmatch(r"我不喜欢(?:用|使用)? *(?:表情符号|emoji)|i dislike emojis?", text):
        text = "我偏好避免使用表情符号"
    rules, kind = ATTRIBUTES, "稳定属性"
    if m := PREFERENCE.match(text):
        rules, kind = RULES, "明确偏好"
        text = text[m.end():]
        if change := CHANGE.match(text):
            correction = change
            text = text[change.end():]
    for topic, candidate, pattern in rules:
        if pattern.fullmatch(text):
            return Statement(scope, "纠正" if correction else kind, topic, candidate, bool(past))
    return None


def timestamp(value):
    try:
        if type(value) in (int, float):
            return datetime.fromtimestamp(value / 1000 if abs(value) >= 10**11 else value, TZ)
        if isinstance(value, str) and re.fullmatch(
                r"[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}(?::[0-9]{2}(?:\.[0-9]+)?)?"
                r"(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])", value) and len(value) <= 64:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(TZ)
    except (ValueError, OverflowError, OSError):
        pass
    return None


def unique_keys(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError()
    return obj


def reject_constant(_):
    raise ValueError()


def read_lines(stream):
    total = 0
    while raw := stream.readline(MAX_LINE + 1):
        total += len(raw)
        if len(raw) > MAX_LINE or total > MAX_BYTES:
            raise ValueError()
        yield json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_keys,
                         parse_constant=reject_constant)


def review_date(value=None):
    today = datetime.now(TZ).date()
    if value is None:
        return today - timedelta(days=1)
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError()
    day = date.fromisoformat(value)
    if day >= today:
        raise ValueError()
    return day


def digest(*fields):
    return sha256("\0".join(fields).encode("utf-8", errors="surrogatepass")).digest()


class Event(NamedTuple):
    line: int
    source: str
    session: bytes
    stamp: datetime
    key: str
    fingerprint: bytes
    statement: Statement | None


def select(records, day, skipped):
    """Ignore other days before classification. Quarantine ambiguous event IDs."""
    unique = {}
    for line, row in enumerate(records, 1):
        if line > MAX_ROWS:
            raise ValueError()
        if not isinstance(row, dict) or row.get("role") != "user":
            skipped["非用户或非记录"] += 1
            continue
        source, chat, turn = (row.get(k) for k in ("source", "chat_id", "turn_id"))
        key, text = row.get("project_key"), row.get("text")
        if (row.keys() - FIELDS or not isinstance(source, str) or source not in SOURCES
                or any(not isinstance(v, str) or not 0 < len(v) <= 256
                       or not v.isprintable() or not v.strip() for v in (chat, turn))
                or not isinstance(text, str)
                or ("project_key" in row and (not isinstance(key, str)
                                              or not re.fullmatch("[0-9a-f]{24}", key)))):
            skipped["字段无效"] += 1
            continue
        stamp = timestamp(row.get("timestamp"))
        if stamp is None or stamp.date() != day:
            skipped["日期不明" if stamp is None else "其他日期"] += 1
            continue
        identity = digest(source, chat, turn)
        event = Event(line, source, digest(source, chat), stamp, key or "",
                      digest(text), classify(text))
        if identity not in unique:
            unique[identity] = event
        elif unique[identity] and unique[identity][1:] == event[1:]:
            skipped["重复事件"] += 1
        else:
            skipped["同一事件记录不一致"] += 1 + int(unique[identity] is not None)
            unique[identity] = None
    seen = set()
    for event in unique.values():
        if not event:
            continue
        if not event.statement:
            skipped["不符合明确句式"] += 1
            continue
        mirror = event.key, event.stamp, event.fingerprint
        if mirror in seen:
            skipped["重复事件"] += 1
            continue
        seen.add(mirror)
        yield event


def conflicts(topic, a, b):
    if topic == "回答语言" and "偏好用中文回答。" in (a, b):
        return "偏好用英文回答。" in (a, b)
    return a != b


def summarize(scope, topic, variants):
    for phrase, events in variants.items():
        events.sort(key=lambda e: (e.stamp, e.line))
        current = [e for e in events if not e.statement.past]
        other = [e for alternative, rows in variants.items() if conflicts(topic, phrase, alternative)
                 for e in rows if not e.statement.past]
        flags = []
        if len(events) > 1:
            flags.append("重复表达")
        if current and other:
            flags.append("可能冲突")
        if not current or any(e.statement.kind == "纠正" and e.stamp > current[-1].stamp for e in other):
            flags.append("可能已过时")
        if current and any(e.statement.past for e in events):
            flags.append("含历史说法")
        sample = events if len(events) <= 3 else [events[0], *events[-2:]]
        evidence = {"events": len(events), "sessions": len({e.session for e in events}),
                    "sources": dict(sorted(Counter(e.source for e in events).items())),
                    "examples": [{"line": e.line, "time": e.stamp.strftime("%H:%M:%S"),
                                  "source": e.source, "kind": e.statement.kind,
                                  "past": e.statement.past} for e in sample]}
        yield {"scope": scope, "kind": (current or events)[-1].statement.kind,
               "topic": topic, "candidate": phrase, "signals": flags, "evidence": evidence}


def distill(records, day=None):
    day = review_date(day)
    skipped, projects = Counter(), {}
    groups = defaultdict(lambda: defaultdict(list))
    accepted = 0
    for event in select(records, day, skipped):
        accepted += 1
        statement = event.statement
        scope = statement.scope
        if event.key:
            scope = projects.setdefault(event.key, f"项目 {len(projects) + 1}")
        groups[scope, statement.topic][statement.candidate].append(event)
    candidates = [item for (scope, topic), variants in groups.items()
                  for item in summarize(scope, topic, variants)]
    return {"day": str(day), "timezone": "UTC+08:00", "written": False, "status": "待逐条核对",
            "coverage": {"received": accepted + sum(skipped.values()), "accepted": accepted,
                         "skipped": dict(sorted(skipped.items()))}, "candidates": candidates}


def markdown(data):
    cov = data["coverage"]
    lines = [f"# {data['day']} 待逐条核对（北京时间）", "",
             f"输入 {cov['received']} 条，保留 {cov['accepted']} 条证据。未保存、未采纳。", ""]
    if cov["skipped"]:
        lines.extend(["已跳过 " + "、".join(f"{k} {n} 条" for k, n in cov["skipped"].items()), ""])
    if not data["candidates"]:
        lines.append("未找到符合句式的候选。")
    for i, item in enumerate(data["candidates"], 1):
        evidence = item["evidence"]
        flags = " · ".join([item["kind"], *item["signals"]])
        refs = "、".join(f"第 {r['line']} 行 {r['source']} {r['time']}"
                        + ("（过去）" if r["past"] else "") for r in evidence["examples"])
        lines += [f"## {i}. {item['topic']} · {item['scope']}", "",
                  f"{item['candidate']}（{flags}）", "",
                  f"依据来自 {evidence['sessions']} 个会话的 {evidence['events']} 条表述。可回查 {refs}。", ""]
    return "\n".join(lines)


class PrivateParser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, "参数无效。请使用 --day YYYY-MM-DD 和可选的 --json。\n")


def main():
    parser = PrivateParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--day", help="已结束的北京时间自然日，默认昨天")
    parser.add_argument("--json", action="store_true", help="输出 JSON，默认 Markdown")
    args = parser.parse_args()
    try:
        data = distill(read_lines(sys.stdin.buffer), args.day)
        print(json.dumps(data, ensure_ascii=False) if args.json else markdown(data))
    except (OSError, ValueError, OverflowError, RecursionError):
        parser.exit(2, "无法处理输入。请核对日期、UTF-8 JSONL 格式和大小。未显示输入内容。\n")


if __name__ == "__main__":
    main()
