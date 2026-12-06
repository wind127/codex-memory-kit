"""Offline structural and safety checks for the article renderer."""
import base64
import hashlib
import json
import runpy
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "skills/translate-longform-zh/scripts/render.py"
render = runpy.run_path(str(SCRIPT))["render"]


class Page(HTMLParser):
    """Capture parsed values rather than their escaped source representation."""

    def __init__(self, html):
        super().__init__()
        self.tags = []
        self.payloads = {"code": [], "script": [], "style": []}
        self.current = None
        self.feed(html)
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append((tag, dict(attrs)))
        if tag in self.payloads:
            self.payloads[tag].append("")
            self.current = tag

    def handle_data(self, data):
        if self.current:
            self.payloads[self.current][-1] += data

    def handle_endtag(self, tag):
        if tag == self.current:
            self.current = None

    def attrs(self, tag, name):
        return [a[name] for t, a in self.tags if t == tag and name in a]


class RenderTests(unittest.TestCase):
    def test_toc_and_links(self):
        url = "https://example.org/page_(one)?name=a%20b&lang=zh#tag"
        html, md = render({"title": "文章", "source": url, "blocks": [
            {"id": "a", "type": "h", "text": "第一章"},
            {"id": 2, "type": "p", "text": f"见[原文]({url})"},
            {"id": 3, "type": "h", "level": 3, "text": "补充"},
        ]})
        doc = Page(html)
        self.assertEqual(doc.attrs("div", "data-id"), ["a", "2", "3"])
        self.assertEqual(doc.attrs("a", "href"), [url, "#h0", "#h2", url])
        self.assertEqual(doc.attrs("h2", "id") + doc.attrs("h3", "id"), ["h0", "h2"])
        self.assertIn(f"[原文](<{url}>)", md)
        self.assertIn("### 补充", md)

    def test_hostile_input_cannot_add_tags_or_scripts(self):
        attack = '</title><img src=x onerror="bad()"><script>bad()</script>'
        html, md = render({"title": attack, "blocks": [
            {"id": '" onmouseover="bad()', "type": "h", "text": attack},
            {"type": "p", "text": "[click](javascript:bad())"},
        ]})
        doc = Page(html)
        self.assertEqual(doc.attrs("a", "href"), ["#h0"])
        self.assertFalse(any(tag == "img" or "onmouseover" in attrs for tag, attrs in doc.tags))
        self.assertNotIn("<script>", md)
        self.assertIn(r"\[click\]", md)
        policy = next(a["content"] for tag, a in doc.tags
                      if a.get("http-equiv") == "Content-Security-Policy")
        self.assertIn("default-src 'none'", policy)
        for tag in ("script", "style"):
            self.assertEqual(len(doc.payloads[tag]), 1)
            body = doc.payloads[tag][0]
            self.assertNotIn("bad()", body)
            digest = base64.b64encode(hashlib.sha256(body.encode()).digest()).decode()
            self.assertIn(f"{tag}-src 'sha256-{digest}'", policy)

    def test_code_remains_literal_and_copyable(self):
        cases = ["<script>test()</script>\r\n  " + chr(96) * 4, r'D:\Notes\A & B.csv']
        html, md = render({"title": "命令", "blocks": [
            {"type": "code", "text": code} for code in cases
        ]})
        doc = Page(html)
        self.assertEqual(doc.payloads["code"], cases)
        self.assertEqual(doc.attrs("button", "type"), ["button", "button"])
        for code, size in zip(cases, (5, 3)):
            fence = chr(96) * size
            self.assertIn(f"{fence}\n{code}\n{fence}", md)

    def test_table_and_figure(self):
        html, md = render({"title": "表", "blocks": [
            {"type": "figure", "text": "甲 → 乙\n乙 → 丙"},
            {"type": "table", "headers": ["选项", "值"], "rows": [["x|y", "3"]]},
        ]})
        self.assertIn("<td>x|y</td><td>3</td>", html)
        self.assertIn(r"| x\|y | 3 |", md)
        self.assertIn("> 甲 → 乙  \n> 乙 → 丙", md)

    def test_malformed_data_and_unsafe_sources(self):
        base = {"title": "例", "blocks": [{"type": "p", "text": "正文"}]}
        for src in ("javascript:bad()", "file:///etc", "https://a:b@example.org", "https://x\n"):
            with self.subTest(src=src), self.assertRaises(ValueError):
                render(dict(base, source=src))
        for blocks in ([], [{"id": 1, "type": "p", "text": "a"}] * 2,
                       [{"type": "h", "text": "x", "level": 7}],
                       [{"type": "p", "text": "\ud800"}],
                       [{"type": "table", "headers": ["a"], "rows": [["a", "b"]]}]):
            with self.subTest(blocks=repr(blocks)), self.assertRaises(ValueError):
                render(dict(base, blocks=blocks))

    def test_cli_checks_both_destinations_before_writing(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            src = root / "article.json"
            article = {"title": "测试", "blocks": [{"type": "p", "text": "离线"}]}
            src.write_text(json.dumps(article), encoding="utf-8")
            out = root / "out"

            def run(stem):
                return subprocess.run([sys.executable, "-I", "-X", "utf8", str(SCRIPT),
                                       str(src), str(out), "--stem", stem],
                                      cwd=root, capture_output=True, timeout=15)

            for stem in ("../outside", r"..\outside", "NUL", "x:y", "a.md"):
                self.assertNotEqual(run(stem).returncode, 0)
            self.assertEqual(list(root.iterdir()), [src])
            out.mkdir()
            sentinel = out / "test.md"
            sentinel.write_bytes(b"existing")
            self.assertNotEqual(run("test").returncode, 0)
            self.assertEqual(list(out.iterdir()), [sentinel])
            self.assertEqual(sentinel.read_bytes(), b"existing")
            result = run("译文")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("离线", (out / "译文.html").read_text(encoding="utf-8"))
            self.assertIn("离线", (out / "译文.md").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
