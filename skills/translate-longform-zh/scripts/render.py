"""Render one translated article locally, without executing or fetching its contents."""
import argparse
import base64
import hashlib
import json
import re
from html import escape
from pathlib import Path
from urllib.parse import urlsplit

BT = chr(96)
TOKEN = re.compile(r"\x60([^\x60\r\n]+)\x60|\[([^\[\]\r\n]+)\]\(((?:[^()\s]|\([^()\s]*\))+)\)")


def string(s):
    if not isinstance(s, str) or re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff]", s):
        raise ValueError("Expected valid text")
    return s


def plain(s):
    h = escape(string(s))
    # Markdown may be opened in a viewer that supports raw HTML or image embeds.
    m = re.sub(r"([\\\x60*_{}\[\]!|#~])", r"\\\1", escape(s, quote=False))
    return h, m


def link(label, url):
    if (not re.match(r"^https?://", string(url), re.I)
            or re.search(r'[\s<>"\\|\x00-\x1f\x7f]', url)
            or not urlsplit(url).hostname or urlsplit(url).username is not None):
        raise ValueError("Use only public HTTP(S) links; put other destinations in literal code.")
    h, m = plain(label)
    # Preserve literal entities in Markdown destinations as well as HTML attributes.
    dest = re.sub(r"&(?=(?:#\w+|[a-zA-Z][a-zA-Z0-9]*);)", "&amp;", url)
    if "(" in url or ")" in url:
        dest = f"<{dest}>"
    return f'<a href="{escape(url)}" rel="noreferrer">{h}</a>', f"[{m}]({dest})"


def inline(s):
    parts = []
    pos = 0
    for token in TOKEN.finditer(string(s)):
        parts.append(plain(s[pos:token.start()]))
        if token[1] is not None:
            parts.append((f"<code>{escape(token[1])}</code>", token[0]))
        elif re.match(r"^https?://", token[3], re.I):
            parts.append(link(token[2], token[3]))
        else:
            parts.append(plain(token[0]))
        pos = token.end()
    parts.append(plain(s[pos:]))
    return tuple("".join(part) for part in zip(*parts))


def array(x):
    if not isinstance(x, list):
        raise ValueError("Expected an array")
    return x


def table(b):
    headers = array(b["headers"])
    rows = array(b["rows"])
    if not headers or any(len(array(row)) != len(headers) for row in rows):
        raise ValueError("Table width mismatch")
    html, md = [], []
    for i, row in enumerate([headers, *rows]):
        tag = "td" if i else "th"
        h, m = zip(*(inline(cell) for cell in row))
        html.append("<tr>" + "".join(f"<{tag}>{v}</{tag}>" for v in h) + "</tr>")
        cells = [re.sub(r"(?<!\\)\|", r"\\|", v).replace("\n","<br>") for v in m]
        md.append("| " + " | ".join(cells) + " |")
    md.insert(1, "|" + "---|" * len(headers))
    return '<div class="scroll"><table>' + "".join(html) + "</table></div>", "\n".join(md)


def block(b, idx, toc):
    kind = b["type"]
    if kind == "table":
        return table(b)
    if kind == "list":
        ordered = b.get("ordered", False)
        tag = "ol" if ordered else "ul"
        items = array(b["items"])
        hs, ms = [], []
        for n, item in enumerate(items, 1):
            h, m = inline(item)
            bullet = f"{n}. " if ordered else "- "
            hs.append(f"<li>{h}</li>")
            ms.append(bullet + m.replace("\n", "\n" + " " * len(bullet)))
        return f"<{tag}>" + "".join(hs) + f"</{tag}>", "\n".join(ms)

    raw = string(b["text"])
    label = b.get("label", "")
    lh, lm = plain(label)
    if kind == "code":
        fence = BT * max([3] + [len(x) + 1 for x in re.findall(r"\x60+", raw)])
        code = escape(raw).replace("\r", "&#13;")
        out = (f'<section><header>{lh}<button type="button" aria-live="polite">复制</button></header>'
               f"<pre><code>{code}</code></pre></section>")
        return out, (lm + "\n\n" if label else "") + f"{fence}\n{raw}\n{fence}"
    h, m = inline(raw)
    if kind == "h":
        level = b.get("level", 2)
        if type(level) is not int or level not in range(2, 7):
            raise ValueError("Heading level must be 2..6")
        toc_text = TOKEN.sub(lambda match: match[1] or match[2], raw)
        toc.append(f'<a href="#h{idx}">{escape(toc_text)}</a>')
        return f'<h{level} id="h{idx}">{h}</h{level}>', "#" * level + " " + m
    if kind == "figure":
        caption = f"<figcaption>{lh}</figcaption>" if label else ""
        lines = (f"**{lm}**\n" if label else "") + m
        return f"<figure>{caption}<div>{h}</div></figure>", "> " + lines.replace("\n", "  \n> ")
    if kind in ("quote", "note"):
        tag = "blockquote" if kind == "quote" else "aside"
        return f"<{tag}>{h}</{tag}>", "> " + m.replace("\n", "  \n> ")
    if kind == "p":
        return f"<p>{h}</p>", m.replace("\n", "  \n")
    raise ValueError(f"Unsupported block type {kind!r}")


CSS = """
*{box-sizing:border-box}body{margin:0;background:#fcfaf5;color:#22312e;font:18px/1.9 system-ui,'Microsoft YaHei',sans-serif}
main{max-width:786px;margin:auto;padding:64px 26px 92px;overflow-wrap:anywhere}
h1,h2,h3,h4,h5,h6{line-height:1.45;color:#174539;scroll-margin:1em}
h1,h2{font-family:'Noto Serif SC','Songti SC',SimSun,serif}
h1{margin:.55em 0;font-size:clamp(30px,5vw,42px)}h2{margin:2em 0 1em;padding-top:.75em;border-top:1px solid #c8d7d0}
.meta{border-top:4px solid #246659;padding-top:1em;color:#47655f;font-size:15px}
a,summary{color:#126755;text-underline-offset:4px}details{margin:1.6em 0;border-block:1px solid #c8d7d0;padding:.55em 0;font-size:16px}
nav{display:grid;gap:5px;margin:.8em}summary,button{cursor:pointer}
p,li,th,td,figure,aside,blockquote,pre{white-space:pre-wrap}
figure,section,.scroll{margin:1.55em 0;border-radius:8px;border:1px solid #c8d7d0;background:white;overflow:auto}
figure{padding:1.2em;background:#f3efe3;border-color:#e1d9c1}figcaption{font-weight:bold;margin-bottom:.65em}
aside,blockquote{margin:1.3em 0;border-left:3px solid #287260;padding-left:1em}
aside{border-color:#b77812;color:#744f12}table{border-collapse:collapse;width:100%;font-size:.92em}
th,td{padding:.52em .8em;border-bottom:1px solid #c8d7d0;text-align:left;min-width:6em}
th,header{background:#e7f0eb;color:#194f42}
header{display:flex;align-items:center;gap:1em;font-weight:bold;font-size:15px;padding:9px 18px}
button{margin-left:auto;border:1px solid #91b4a7;border-radius:4px;color:inherit;padding:5px 12px;background:white;flex-shrink:0}
code{font: .93em/1.8 Consolas,'Microsoft YaHei',monospace;color:#155b4f}pre{margin:0;padding:18px;font-size:17px}pre code{color:inherit}
@media(max-width:580px){body{font-size:17px}main{padding:25px 17px 65px}pre{padding:14px;font-size:16px}}
@media print{button,details{display:none}main{padding:0}body{background:white;font-size:11pt}pre{font-size:10pt}section,figure,.scroll{overflow:visible}}
"""
COPY = """
document.querySelectorAll('button').forEach(b=>b.onclick=async()=>{
 const el=b.closest('section').querySelector('pre code');
 try {await navigator.clipboard.writeText(el.textContent); b.textContent='已复制'}
 catch {const s=getSelection(),r=document.createRange();
 r.selectNodeContents(el);s.removeAllRanges();s.addRange(r);
 b.textContent='已选中，请手动复制';
 if(document.execCommand('copy'))b.textContent='已复制'}
 setTimeout(()=>b.textContent='复制',2400)
});
"""


def hash_source(body):
    digest = base64.b64encode(hashlib.sha256(body.encode("utf-8")).digest()).decode("ascii")
    return f"'sha256-{digest}'"


def render(data):
    title, name = plain(data["title"])
    if not title.strip() or not array(data["blocks"]):
        raise ValueError("Missing title or blocks")
    meta = [plain(data[k]) for k in ("author", "date") if data.get(k)]
    if data.get("source"):
        meta.append(link("英文原文", data["source"]))
    html, md, toc, seen = [], ["# " + name], [], set()
    if meta:
        md.append(" · ".join(pair[1] for pair in meta))
    for idx, b in enumerate(data["blocks"]):
        attrs = ""
        if "id" in b:
            key = string(str(b["id"]))
            if type(b["id"]) not in (str, int) or key in seen:
                raise ValueError(f"Invalid or duplicate id on block {idx}")
            attrs = f' data-id="{escape(key)}"'
            seen.add(key)
        h, m = block(b, idx, toc)
        html.append(f"<div{attrs}>{h}</div>")
        md.append(m)
    nav = "<details><summary>目录</summary><nav>" + "".join(toc) + "</nav></details>" if toc else ""
    page = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; form-action 'none'; script-src {hash_source(COPY)}; style-src {hash_source(CSS)}">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title><style>{CSS}</style></head><body><main>
<div class="meta">{" · ".join(pair[0] for pair in meta)}</div><h1>{title}</h1>
{nav}<article>{"".join(html)}</article></main><script>{COPY}</script></body></html>
"""
    return page, "\n\n".join(md) + "\n"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("article", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--stem", default="translation")
    args = parser.parse_args()
    if (not re.fullmatch(r"[\w-]+", args.stem)
            or re.fullmatch(r"CON|PRN|AUX|NUL|COM\d|LPT\d", args.stem, re.I)):
        parser.error("Use letters, digits, underscore or hyphen in the stem.")
    files = [args.output / (args.stem + ext) for ext in (".html", ".md")]
    if any(path.exists() or path.is_symlink() for path in files):
        parser.error("Output file already exists; choose another stem.")
    try:
        outputs = render(json.loads(args.article.read_text(encoding="utf-8-sig")))
    except (KeyError, TypeError, ValueError) as exc:
        parser.error(f"Invalid article: {exc}")
    args.output.mkdir(parents=True, exist_ok=True)
    for path, result in zip(files, outputs):
        with path.open("x", encoding="utf-8", newline="\n") as f:
            f.write(result)
