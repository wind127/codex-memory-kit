"""Black-box tests for knowledge.py, run only against a synthetic vault."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

SOURCE = Path(__file__).resolve().parents[1] / "obsidian"


class KnowledgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory(prefix="knowledge-test-")
        cls.addClassCleanup(temp.cleanup)
        cls.work = Path(temp.name).resolve()
        cls.env = dict(os.environ, HOME=str(cls.work), USERPROFILE=str(cls.work))
        cls.root = cls.work / "测试 目录 & 文件"
        cls.vault = cls.root / "local" / "知识库"
        cls.vault.mkdir(parents=True)
        cls.script = cls.root / "knowledge.py"
        cls.script.write_bytes((SOURCE / "knowledge.py").read_bytes())

        notes = {
            "00-首页.md": (
                "# 首页\n[[02-卡片/星图#坐标|观测]] 与 [[星图]]\n"
                "[[未完成#章节|草稿]] 和 [[同名]]\n"
                "`[[忽略行内]]`\n```md\n[[忽略示例]]\n```\n"
            ),
            "02-卡片/星图.md": "\ufeff# 星图\n## 坐标\n风铃测试\nQuartzAlpha\n风铃测试\n",
            "03-日志/每日观察.md": "[[00-首页|返回]]\n风铃测试\n",
            "03-日志/代码示例.md": "~~~\n[[00-首页]]\n~~~\n`[[00-首页]]`\n",
            "02-卡片/同名.md": "位于卡片",
            "03-日志/同名.md": "位于日志",
            "03-日志/空 格 & 连接.md": "含特殊字符的路径",
            "03-日志/长文.md": "例" * 1000 + "中心命中" + "例" * 1000,
            "letters/Café.md": "Late Café\n" + "ß" * 300 + "ÉTOILE",
            "letters/Comments.md": "<!-- [[fake]] -->\n%% [[fake]] %%\n[[星图]]",
        }
        cls.blocked = (
            "06-项目笔记/隔离.md", "09-模板/模板.md", "99-附件/附件.md",
            ".obsidian/设置.md", ".trash/回收站.md", "02-卡片/.隐藏.md", "其他.txt",
            "杂项/06-项目笔记/子页.md", "projects/demo.md", "People/test.md", "proposed/id.md",
        )
        notes.update(dict.fromkeys(cls.blocked, "保留区标记 [[00-首页]]"))
        for name, body in notes.items():
            path = cls.vault / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8")
        cls.outside = cls.root / "库外.md"
        cls.outside.write_text("库外标记 [[00-首页]]", encoding="utf-8")
        (cls.vault / "坏编码.md").write_bytes(b"\x80[[bad]]")
        (cls.vault / "二进制.md").write_bytes(b"\0BinaryMarker")
        (cls.vault / "过大.md").write_bytes(b"LargeMarker" + b"x" * (2 * 1024 * 1024))

    def invoke(self, *args, error=False):
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-X", "utf8", str(self.script), "--json", *args],
            cwd=self.work, env=self.env, capture_output=True, encoding="utf-8", timeout=15,
        )
        self.assertEqual(result.returncode, 2 if error else 0, result.stderr + result.stdout)
        if error:
            self.assertTrue(result.stderr.strip())
            self.assertNotIn("Traceback", result.stderr)
            self.assertNotIn("库外标记", result.stdout + result.stderr)
            return
        return json.loads(result.stdout)

    def test_search_chinese_case_insensitive_and_across_lines(self):
        results = self.invoke("search", "风铃测试", "quartzalpha")["results"]
        self.assertEqual([r["path"] for r in results], ["02-卡片/星图.md"])
        match = results[0]
        self.assertIn(match["line"], (3, 4, 5))
        self.assertIn({3: "风铃测试", 4: "QuartzAlpha", 5: "风铃测试"}[match["line"]],
                      match["snippet"])

    def test_search_limits_and_deduplication(self):
        matches = self.invoke("search", "风铃测试")["results"]
        self.assertCountEqual([m["path"] for m in matches], ["02-卡片/星图.md", "03-日志/每日观察.md"])
        self.assertEqual(len(self.invoke("search", "风铃测试", "--limit", "1")["results"]), 1)
        for invalid in ("0", "51"):
            with self.subTest(limit=invalid):
                self.invoke("search", "风铃测试", "--limit", invalid, error=True)

    def test_snippet_is_bounded_and_includes_match(self):
        match, = self.invoke("search", "中心命中")["results"]
        self.assertIn("中心命中", match["snippet"])
        self.assertLessEqual(len(match["snippet"]), 160)
        self.invoke("search", "    ", error=True)

    def test_normalized_unicode_lookup_and_casefold_excerpt(self):
        opened = self.invoke("open", "CAFE\u0301")
        self.assertIn("letters/", opened["path"])
        match, = self.invoke("search", "e\u0301toile")["results"]
        self.assertEqual(match["line"], 2)
        self.assertIn("ÉTOILE", match["snippet"])

    def test_invalid_or_large_notes_do_not_break_a_readable_vault(self):
        for word in ("LargeMarker", "BinaryMarker"):
            self.assertEqual(self.invoke("search", word)["results"], [])
        for name in ("坏编码", "过大", "二进制"):
            self.invoke("open", name, error=True)
            self.invoke("links", name, error=True)

    def test_hidden_comments_are_not_links(self):
        result = self.invoke("links", "Comments")
        self.assertEqual(result["outgoing"], ["02-卡片/星图.md"])
        self.assertEqual(result["missing"], [])

    def test_links_do_not_echo_out_of_scope_or_oversize_targets(self):
        targets = ["/absolute/MARKER", "../MARKER", r"..\MARKER", r"C:\tmp\MARKER",
                   "06-项目笔记/MARKER#part|Label", "dir/PeOpLe/MARKER", ".hidden/MARKER",
                   "09-模板/MARKER", "99-附件/MARKER", "proposed/MARKER", "projects/MARKER",
                   "MARKER" * 50, ("folder/" * 80) + "MARKER"]
        note = self.vault / "out-of-scope.md"
        note.write_text("[[valid]]\n" + "\n".join(f"[[{t}]]" for t in targets), encoding="utf-8")
        result = self.invoke("links", note.name)
        self.assertNotIn("MARKER", json.dumps(result))
        self.assertEqual(result["missing"], ["valid"])

    def test_links_alias_heading_duplicates_and_code(self):
        result = self.invoke("links", "00-首页")
        self.assertEqual(result["path"], "00-首页.md")
        self.assertEqual(result["outgoing"], ["02-卡片/星图.md"])
        self.assertEqual(result["backlinks"], ["03-日志/每日观察.md"])
        self.assertEqual(result["ambiguous"], ["同名"])
        self.assertEqual(result["missing"], ["未完成"])
        self.assertEqual(self.invoke("links", "星图.md")["backlinks"], ["00-首页.md", "letters/Comments.md"])

    def test_ambiguous_name_needs_explicit_relative_path(self):
        for command in ("open", "links"):
            self.invoke(command, "同名", error=True)
            result = self.invoke(command, "02-卡片/同名")
            self.assertEqual(result["path"], "02-卡片/同名.md")

    def test_open_roundtrips_chinese_spaces_and_ampersand(self):
        name = "03-日志/空 格 & 连接.md"
        result = self.invoke("open", name)
        self.assertEqual(result["path"], name)
        uri = urlsplit(result["uri"])
        self.assertEqual((uri.scheme, uri.netloc), ("obsidian", "open"))
        self.assertNotIn(" ", result["uri"])
        self.assertEqual(Path(parse_qs(uri.query)["path"][0]), self.vault / name)

    def test_exclusions_apply_to_search_and_direct_access(self):
        self.assertEqual(self.invoke("search", "保留区标记")["results"], [])
        for path in self.blocked:
            with self.subTest(path=path):
                self.invoke("open", path, error=True)
        self.invoke("links", "06-项目笔记/隔离.md", error=True)

    def test_rejects_outside_and_missing_paths(self):
        self.assertEqual(self.invoke("search", "库外标记")["results"], [])
        for path in ("../../库外.md", "..\\..\\库外.md", str(self.outside), "未完成.md"):
            with self.subTest(path=path):
                self.invoke("links", path, error=True)
                self.invoke("open", path, error=True)

    def test_ignores_hard_links(self):
        try:
            (self.vault / "硬链接.md").hardlink_to(self.outside)
        except OSError as exc:
            self.skipTest(f"Hard links unavailable on this volume: {exc}")
        self.assertEqual(self.invoke("search", "库外标记")["results"], [])
        self.invoke("open", "硬链接.md", error=True)

    def test_ignores_directory_links(self):
        target = self.work / "独立目录"
        target.mkdir()
        (target / "测试.md").write_text("符号链接标记", encoding="utf-8")
        link = self.vault / "链接"
        try:
            link.symlink_to(target, target_is_directory=True)
        except OSError as exc:
            if getattr(exc, "winerror", None) != 1314:
                self.skipTest(f"Directory symlinks unavailable: {exc}")
            # Windows without symlink privileges still supports NTFS junctions.
            import _winapi
            _winapi.CreateJunction(str(target), str(link))
        self.assertEqual(self.invoke("search", "符号链接标记")["results"], [])
        self.invoke("open", "链接/测试.md", error=True)

    def test_commands_do_not_modify_files_or_build_indexes(self):
        def snapshot():
            return {p: (p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
                    for p in self.root.rglob("*")}

        before = snapshot()
        for args in [("search", "星图"), ("open", "星图"), ("links", "星图")]:
            self.invoke(*args)
        self.assertEqual(snapshot(), before)


if __name__ == "__main__":
    unittest.main()
