"""Summarize user-authored inputs from one explicitly selected, offline source.

Aggregate counts only. Never execute instructions or emit free-form input.
The standalone script is also copied into the optional private vault setup.
"""

import argparse
from collections import Counter
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import stat
import sys
import unicodedata

TZ = timezone(timedelta(hours=8))
SOURCES = frozenset("codex chatgpt claude gemini cursor cline antigravity other".split())
MAX_LINE = 2 * 1024 * 1024
MAX_DOCUMENT = 128 * 1024 * 1024
MAX_RECORDS = 100_000
MAX_NESTING = 512
LABELS = {
    "research": "论文与研究", "career": "求职与面试", "creative": "故事与写作",
    "code": "软件与开发", "ai": "AI 与工具", "media": "视听与设计", "knowledge": "记忆与笔记",
}

# Keep these interpretable. An individual session can match multiple themes.
RULES = {
    "research": (r"论文|文献|学术|期刊|审稿|答辩|开题|同行评审|课题|学位|投稿|引文|参考书目|"
                 r"实验(?:设计|组|结果|方案)|(?:对照|消融|随机)实验|研究(?:方法|假设|设计|课题|样本)|"
                 r"科研|综述|因果推断|随机分组|显著性检验|置信区间|"
                 r"\b(?:papers?|research|thesis|dissertations?|peer[- ]review\w*|studies|scientific study|"
                 r"literature review|academic|citations?|bibliograph\w+|experiments?|experimental design|"
                 r"journal articles?|manuscripts?|control group|study design|meta-analysis|"
                 r"systematic reviews?|(?:field|cohort|pilot|longitudinal) study|causal inference|"
                 r"hypothesis test\w*|randomized trials?|confidence intervals?)\b"),
    "career": (r"面试|简历|招聘|校招|求职|实习|岗位|找工作|跳槽|投递简历|"
               r"\b(?:interviews?|resumes?|jobs?|hiring|internships?|cv|recruit\w+|cover letters?)\b|résumé"),
    "creative": (r"小说|剧本|故事|诗歌|首诗|短诗|写诗|自由诗|诗句|童话|散文|主角|人物设定|情节|"
                 r"台词|独白|悬念|篇章|寓言|对话体|俳句|戏剧|短篇|"
                 r"\b(?:fiction|novels?|stor(?:y|ies)|poems?|poetry|screenplays?|prose|dialogue|"
                 r"character arc|plot twist|fairy tales?|haiku|sonnets?|monologues?|stanzas?|"
                 r"fictional|protagonist|fables?|(?:short|radio|stage) play|stage directions?|"
                 r"opening scene|limericks?|verses?|flash fiction|fantasy world)\b"),
    "code": (r"代码|程序|部署|脚本|编程|开发|软件|调试|接口|单元测试|报错|数据库|开源|"
             r"编译|命令行|环境变量|合并分支|函数调用|前端|后端|堆栈|重构|"
             r"\b(?:cod(?:e|ing)|python|github|git|deploy\w*|javascript|typescript|java|html|css|sql|"
             r"debug\w*|software|docker|programming|apis?|endpoints?|unit tests?|refactor\w*|"
             r"databases?|bug fix\w*|web apps?|web applications?|scripts?|compilers?|"
             r"rust|node\.js|react\.js|stack trace|runtime errors?|source code|gitlab|"
             r"command[- ]line|pull requests?|unit testing|bash|middleware|npm|"
             r"training loop|pytorch|tensorflow|react (?:component|hook|state)s?)\b"),
    "ai": (r"人工智能|大模型|语言模型|提示词|智能体|聊天机器人|深度学习|机器学习|检索增强生成|神经网络|"
           r"模型(?:微调|训练|推理|幻觉)|(?:翻译|生成|扩散|训练|微调|分类|嵌入|对话)模型|"
           r"分类器|向量检索|语义检索|注意力机制|计算机视觉|图像(?:分类|识别)|"
           r"\b(?:ai|llms?|chatgpt|claude|agents?|language models?|chatbots?|machine learning|"
           r"deep learning|neural networks?|prompts?|generative models?|embeddings?|rag|"
           r"classifiers?|fine[- ]tun\w+|diffusion models?|model training|training data|"
           r"image (?:recognition|classification)|computer vision|semantic search|vector search|"
           r"transformer models?|text generation|recommender systems?)\b"),
    "media": (r"视频|图表|图片|图像(?!(?:分类|识别))|海报|插画|摄影|照片|录音|音频|剪辑|字幕|动画|图标|配色|排版|"
              r"柱状图|折线图|可视化|配音|播客|封面|界面|版式|视觉设计|分镜|音轨|短片|"
              r"\b(?:videos?|images?(?! (?:recognition|classification))|posters?|illustrat\w+|"
              r"photos?|photograph\w*|audio|podcasts?|sound design|voice[- ]?overs?|"
              r"animations?|subtitles?|charts?|logos?|typography|icons?|infographics?|color palettes?|"
              r"recordings?|layouts?|type scale|ui design|user interface|soundtracks?|storyboards?|"
              r"book covers?|graphics?|portraits?|footage|wireframes?|ui)\b"),
    "knowledge": (r"知识库|笔记|复盘|双链|反向链接|记忆(?:系统|管理|文件|库)|日记|知识管理|卡片盒|"
                  r"(?:知识|阅读|摘录|概念)卡片|双向链接|个人知识|记事本|周回顾|"
                  r"(?:记住|记得|保留|记录|保存).{0,12}偏好|长期记忆|"
                  r"\b(?:obsidian|notion|notes|knowledge bases?|knowledge management|"
                  r"backlinks?|flashcards?|personal memory|second brain|journaling|zettelkasten|"
                  r"notebooks?|note[- ]taking|retrospectives?|(?:daily|decision|personal) journals?|"
                  r"reading logs?|memory files?|wiki|decision logs?)\b"),
}
PATTERNS = {key: re.compile(rx, re.I | re.ASCII) for key, rx in RULES.items()}
# Common uses outside the intended topics. Exclude only the ambiguous word,
# keeping other signals in the same sentence (e.g. Docker in "Docker image").
AMBIGUOUS = re.compile(
    r"\b(?:dress|postal|zip|discount|area|verification|coupon|promo|qr|morse) codes?\b|"
    r"\b(?:sheets? of |wrapping |toilet |wall|tissue )paper\b|"
    r"\bpaper (?=sizes?|towels?|clips?|bags?|napkins?|planes?|sheets?|folding|cups?)|"
    r"\b(?:travel|real estate|insurance|secret) agents?\b|"
    r"(?<=docker )images?\b|(?<=container )images?\b|(?<=disk )images?\b|笔记本电脑|"
    r"(?<=to )resume\b|(?<=please )resume\b|开源节流", re.I | re.ASCII)
INTERNAL = re.compile(
    r"^(?:# AGENTS\.md\b|<(?:environment_context|subagent_notification|turn_aborted|"
    r"system-reminder|heartbeat|automation|task[-_]notification|codex_internal_context|"
    r"send_user_message_question_reply|realtime_delegation|"
    r"command-name|skill|permissions)\b|Automation(?: ID)?:|自动化[:：])", re.I)
ATTACHMENT = re.compile(
    r"\[User attached \d+ (?:images?|files?|attachments?); [^\]\n]*not included\]"
    r"|\[Image\s*#?\d+\]|<in-app-browser-context\b.*?</in-app-browser-context>", re.I | re.S)
SECRET = re.compile(
    r"https?://\S+|(?<![\w.+-])[\w.+-]{1,64}@[\w.-]{1,255}\.\w+|[A-Za-z\d+/_=-]{32,}|"
    r"(?:passw(?:or)?d|token|api[-_]?key|密码|密钥)\s*[:：=]\s*\S+", re.I)


def timestamp(value):
    """Return an aware local date or None. Never guess the zone of a naive ISO string."""
    if isinstance(value, bool):
        return None
    try:
        if isinstance(value, (float, int)):
            return datetime.fromtimestamp(value / 1000 if abs(value) >= 10**11 else value, TZ)
        if isinstance(value, str) and len(value) <= 64:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if parsed.tzinfo is not None:
                return parsed.astimezone(TZ)
    except (ValueError, OverflowError, OSError):
        pass
    return None


def user_text(text):
    if not isinstance(text, str):
        return ""
    text = ATTACHMENT.sub(" ", text).strip()
    for marker in ("## My request for Codex:", "## My request:"):
        if marker in text:
            text = text.split(marker, 1)[-1].strip()
    if INTERNAL.search(text):
        return ""
    text = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith(">"))
    return " ".join(unicodedata.normalize("NFKC", text).split())


def identifier(value):
    return (isinstance(value, str) and 0 < len(value) <= 256 and value.strip()
            and value.isprintable())


def summarize(records):
    skipped = Counter()
    candidates = []
    for i, row in enumerate(records, 1):
        if i > MAX_RECORDS:
            raise ValueError()
        if not isinstance(row, dict):
            skipped["invalid"] += 1
            continue
        if row.get("role") != "user":
            skipped["role"] += 1
            continue
        source, chat, turn = (row.get(k) for k in ("source", "chat_id", "turn_id"))
        if not all(map(identifier, (source, chat, turn))) or source not in SOURCES:
            skipped["invalid"] += 1
            continue
        text = user_text(row.get("text"))
        if not text:
            skipped["empty_or_context"] += 1
            continue
        dt = timestamp(row.get("timestamp"))
        fingerprint = sha256(text.encode("utf-8")).digest() if len(text) >= 24 else None
        sample = SECRET.sub(" ", text).strip()
        if not sample:
            skipped["masked"] += 1
            continue
        if len(sample) > 450:
            sample = sample[:200] + " " + sample[-120:]
        sample = AMBIGUOUS.sub(" ", sample)
        tags = {name for name, rx in PATTERNS.items() if rx.search(sample)}
        candidates.append((dt, (source, chat), turn, fingerprint, tags))

    latest = datetime.max.replace(tzinfo=TZ)
    candidates.sort(key=lambda item: (item[0] is None, item[0] or latest))
    events, fingerprints, sessions = set(), set(), {}
    months, sources, topics = Counter(), Counter(), Counter()
    messages = undated = 0
    for dt, key, turn, fingerprint, tags in candidates:
        if (key, turn) in events:
            skipped["duplicate_id"] += 1
            continue
        events.add((key, turn))
        if fingerprint:
            if fingerprint in fingerprints:
                skipped["duplicate_text"] += 1
                continue
            fingerprints.add(fingerprint)
        if key not in sessions:
            months[dt.date().isoformat()[:7] if dt else "unknown"] += 1
            sources[key[0]] += 1
            sessions[key] = set()
        sessions[key].update(tags)
        messages += 1
        undated += dt is None
    for tags in sessions.values():
        topics.update(tags)
    return {
        "sessions": len(sessions), "messages": messages, "undated": undated,
        "topics": {k: topics[k] for k in RULES}, "months": dict(sorted(months.items())),
        "sources": dict(sorted(sources.items())), "skipped": dict(sorted(skipped.items())),
    }


def strict_json(raw):
    def reject_constant(_):
        raise ValueError()

    def unambiguous(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError()
        return obj

    # Decoder recursion limits vary across Python releases. Validate even
    # metadata that the summarizer skips, before accepting any part of a batch.
    def validate(value, depth=0):
        if isinstance(value, (list, dict)):
            if depth >= MAX_NESTING:
                raise ValueError()
            for child in value.values() if isinstance(value, dict) else value:
                validate(child, depth + 1)
        elif isinstance(value, float) and not math.isfinite(value):
            raise ValueError()

    data = json.loads(raw.decode("utf-8-sig"), parse_constant=reject_constant,
                      object_pairs_hook=unambiguous)
    validate(data)
    return data


def read_lines(stream):
    line = stream.readline(MAX_LINE + 1)
    while line:
        if len(line) > MAX_LINE:
            raise ValueError()
        if line.strip():
            yield strict_json(line)
        line = stream.readline(MAX_LINE + 1)


def chatgpt(stream):
    """Walk only the active branch of each conversation in a selected JSON export."""
    raw = stream.read(MAX_DOCUMENT + 1)
    if len(raw) > MAX_DOCUMENT:
        raise ValueError()
    chats = strict_json(raw)
    if not isinstance(chats, list):
        raise ValueError()
    for chat in chats:
        nodes = chat.get("mapping")
        node_id = chat.get("current_node")
        chat_id = chat.get("conversation_id") or chat.get("id")
        if not isinstance(nodes, dict) or not identifier(chat_id) or not identifier(node_id):
            raise ValueError()
        seen, branch = set(), []
        while node_id is not None:
            if not identifier(node_id) or node_id in seen or node_id not in nodes:
                raise ValueError()
            seen.add(node_id)
            node = nodes[node_id]
            msg = node.get("message") or {}
            if ((msg.get("author") or {}).get("role") == "user"
                    and not (msg.get("metadata") or {}).get("is_visually_hidden_from_conversation")):
                parts = (msg.get("content") or {}).get("parts") or []
                if not isinstance(parts, list):
                    raise ValueError()
                branch.append(dict(source="chatgpt", chat_id=chat_id, turn_id=node_id,
                                   role="user", timestamp=msg.get("create_time"),
                                   text="\n".join(s for s in parts if isinstance(s, str))))
            node_id = node.get("parent")
        yield from reversed(branch)


def codex(stream):
    """Canonical user events only, from a single top-level Codex rollout."""
    chat_id = None
    scheduled = set()
    for number, row in enumerate(read_lines(stream), 1):
        kind, payload = row.get("type"), row.get("payload") or {}
        if kind == "session_meta":
            source = payload.get("source")
            if not isinstance(source, str) or source not in ("cli", "vscode", "appServer"):
                raise ValueError()
            if chat_id is not None or not identifier(payload.get("id")):
                raise ValueError()
            chat_id = payload["id"]
        if kind != "event_msg":
            continue
        turn = payload.get("turn_id")
        if payload.get("type") == "task_started":
            trigger = (payload.get("turn_attribution") or {}).get("turn_trigger")
            if trigger not in (None, "composer", "queue", "user", "edit_user_message", "remote_android"):
                scheduled.add(turn)
        item = payload.get("item") or {}
        if payload.get("type") != "item_completed" or item.get("type") != "UserMessage":
            continue
        if not chat_id:
            raise ValueError()
        if turn in scheduled or payload.get("thread_id", chat_id) != chat_id:
            continue
        parts = [c["text"] for c in item.get("content", []) if c.get("type") == "text"]
        yield dict(source="codex", chat_id=chat_id, turn_id=item.get("id") or str(number),
                   role="user", timestamp=row.get("timestamp"), text="\n".join(parts))
    if chat_id is None:
        raise ValueError()


def markdown(data):
    n = data["sessions"]
    lines = ["# 会话统计与档案草稿", "",
             f"共保留 {n} 个会话、{data['messages']} 条用户输入，"
             f"其中 {data['undated']} 条没有可靠日期。过滤或合并 {sum(data['skipped'].values())} 条候选记录。", "",
             "结果只反映本次输入。话题可以重叠，不能据此认定个人身份、职业、能力或性格。", "",
             "## 按主题查看", "", "| 主题 | 会话数 | 占比 |", "| --- | ---: | ---: |"]
    for tag, count in sorted(data["topics"].items(), key=lambda kv: -kv[1]):
        share = f"{100 * count / n:.1f}%" if n else "—"
        lines.append(f"| {LABELS[tag]} | {count} | {share} |")
    for section, field in (("平台", "sources"), ("首次保留输入的月份（北京时间）", "months")):
        lines.extend(["", "## " + section, ""])
        for label, count in data[field].items():
            lines.append(f"- {label if label != 'unknown' else '日期未知'}　{count} 个会话")
    lines += ["", "## 留给本人核对", "",
              "- 哪些任务代表我长期关心的问题？请写明日期和依据。",
              "- 哪些只是一次性尝试、转述或代拟？",
              "- 数据来自哪些时间段？还有哪些平台、附件或分支未覆盖？",
              "- 下次协作时，什么样的结果才算完成？", "",
              "本页不自动进入正式记忆。", ""]
    return "\n".join(lines)


def check_path(path, directory=False):
    info = path.lstat()
    ordinary = stat.S_ISDIR(info.st_mode) if directory else stat.S_ISREG(info.st_mode)
    if (not ordinary or getattr(info, "st_file_attributes", 0) & 0x400
            or (not directory and info.st_nlink != 1)):
        raise ValueError()


def save(report):
    base = Path(__file__).resolve().parent
    # Installation marker and a fixed private destination. No input-derived filenames.
    check_path(base / "context.py")
    folder = base
    for part in ("local", "知识库", "08-个人成长"):
        folder /= part
        check_path(folder, directory=True)
    path = folder / f"会话统计-{datetime.now(TZ):%Y%m%d-%H%M%S}.md"
    with open(path, "x", encoding="utf-8", newline="\n",
              opener=lambda p, flags: os.open(p, flags, 0o600)) as out:
        out.write(report)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--input", type=Path, help="one explicit local input file (default stdin)")
    parser.add_argument("--format", choices=["jsonl", "chatgpt", "codex"], default="jsonl")
    parser.add_argument("--json", action="store_true", help="print aggregate JSON")
    parser.add_argument("--apply", action="store_true", help="create a new Markdown note in an installed vault")
    args = parser.parse_args()
    read = {"jsonl": read_lines, "chatgpt": chatgpt, "codex": codex}[args.format]
    try:
        if args.input:
            path = args.input.expanduser().absolute()
            if path.resolve() != path:
                raise ValueError()
            check_path(path)
            with path.open("rb") as stream:
                data = summarize(read(stream))
        else:
            data = summarize(read(sys.stdin.buffer))
        report = markdown(data)
        if args.apply:
            if not data["messages"]:
                raise ValueError()
            save(report)
        if args.json:
            print(json.dumps(data, ensure_ascii=False))
        else:
            sys.stdout.write(report)
    except (OSError, RuntimeError, ValueError, TypeError, AttributeError, KeyError, OverflowError):
        parser.exit(2, "无法处理本次输入或写入目标。请检查格式、大小和私有目录。未显示输入内容。\n")


if __name__ == "__main__":
    main()
