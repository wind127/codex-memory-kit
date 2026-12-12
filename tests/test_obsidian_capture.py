"""Exercise the installed CLI contract in a synthetic workspace only."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

SOURCE = Path(__file__).resolve().parents[1] / "obsidian"


class CaptureTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="brain-archive-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.env = dict(os.environ, HOME=str(self.root), USERPROFILE=str(self.root))
        self.vault = self.root / "local" / "知识库"
        for folder in ("02-知识卡片", "03-科研论文", "04-AI技术", "05-灵感想法",
                       "07-阅读收藏", "08-个人成长"):
            (self.vault / folder).mkdir(parents=True)
        for name in ("knowledge.py", "capture.py"):
            (self.root / name).write_bytes((SOURCE / name).read_bytes())

    def cli(self, *args, body="合成测试", failure=False, tool="capture.py"):
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-X", "utf8", str(self.root / tool), *args],
            cwd=self.root, env=self.env, input=body, encoding="utf-8", capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 2 if failure else 0, result.stderr + result.stdout)
        self.assertNotIn("Traceback", result.stderr)
        return result.stdout

    def test_preview_never_creates(self):
        self.assertIn("05-灵感想法/雾.md", self.cli("--title", "雾"))
        self.cli("--title", "雾", "--app", failure=True)
        self.assertEqual(list(self.vault.rglob("*.md")), [])

    def test_create_round_trip_and_refuse_overwrite(self):
        args = ("--title", "水滴", "--category", "卡片", "--apply")
        self.cli(*args, body="这是一条 [[云层]] 笔记。")
        dest = self.vault / "02-知识卡片" / "水滴.md"
        before = dest.read_text(encoding="utf-8")
        self.assertEqual(before, "# 水滴\n\n这是一条 [[云层]] 笔记。")
        self.cli(*args, body="覆盖", failure=True)
        self.assertEqual(dest.read_text(encoding="utf-8"), before)
        self.cli("--title", "云层", "--apply", body="# 现有标题\n[[水滴]]")
        links = json.loads(self.cli("--json", "links", "云层", tool="knowledge.py"))
        self.assertEqual(links["outgoing"], ["02-知识卡片/水滴.md"])
        self.assertEqual(links["outgoing"], links["backlinks"])
        self.assertEqual((self.vault / "05-灵感想法/云层.md").read_text(encoding="utf-8"),
                         "# 现有标题\n[[水滴]]")

    def test_category_and_frontmatter(self):
        data = "---\ntags: [sample]\n---\n正文"
        for category, folder in (("论文", "03-科研论文"), ("AI", "04-AI技术"),
                                 ("阅读", "07-阅读收藏"), ("成长", "08-个人成长")):
            self.cli("--title", "笔记", "--apply", "--category", category, body=data)
            self.assertEqual((self.vault / folder / "笔记.md").read_text(encoding="utf-8"), data)

    def test_block_invalid_paths_or_blank_body(self):
        for name in ("../边界", "..\\边界", "CON", "NUL.txt", "x:y", ".hidden", "尾巴.", "a|b",
                     "LPT².log", "a" * 253, "a\u202eb", "bad\nname"):
            self.cli("--title", name, "--apply", failure=True)
        self.cli("--title", "空白", "--apply", body=" \n", failure=True)
        self.cli("--title", "项目", "--category", "项目", "--apply", failure=True)
        self.assertEqual(list(self.root.rglob("*.md")), [])

    def test_size_includes_generated_title_and_invalid_body_is_rejected(self):
        for body in ("\x00invalid", "\ufeff  ", "文" * 700_000, "x" * (2 * 1024 * 1024)):
            self.cli("--title", "test", "--apply", body=body, failure=True)
        self.assertEqual(list(self.vault.rglob("*.md")), [])

    def test_reject_wikilink_syntax_in_titles(self):
        for marker in "#[]^|":
            self.cli("--title", "note" + marker + "part", "--apply", failure=True)
        self.assertFalse(list(self.vault.rglob("*.md")))

    def test_input_is_complete_before_destination_check(self):
        module = runpy.run_path(str(self.root / "capture.py"))
        stdin = mock.Mock()
        stdin.buffer.read.return_value = b"example"

        def checked(*args):
            stdin.buffer.read.assert_called_once()
            return module["destination"](*args)

        main = module["main"]
        with mock.patch.dict(main.__globals__, destination=checked), \
                mock.patch.object(sys, "stdin", stdin), mock.patch.object(sys, "stdout"), \
                mock.patch.object(sys, "argv", ["capture.py", "--title", "sample", "--apply"]):
            main()
        self.assertEqual((self.vault / "05-灵感想法/sample.md").read_bytes(), b"# sample\n\nexample")

    def test_duplicate_case_and_unicode_normalization(self):
        folder = self.vault / "05-灵感想法"
        existing = folder / "Café.md"
        existing.write_text("preserve", encoding="utf-8")
        self.cli("--title", "CAFE\u0301", "--apply", failure=True)
        self.assertEqual(existing.read_bytes(), b"preserve")
        self.assertEqual(len(list(folder.iterdir())), 1)

    def test_reject_bad_utf8_without_echoing_content(self):
        run = subprocess.run(
            [sys.executable, "-I", "-B", "-X", "utf8", str(self.root / "capture.py"),
             "--title", "note", "--apply"], cwd=self.root, env=self.env,
            input=b"private-marker\xff", capture_output=True, timeout=15)
        self.assertEqual(run.returncode, 2)
        self.assertNotIn(b"private-marker", run.stdout + run.stderr)
        self.assertNotIn(b"Traceback", run.stderr)
        self.assertFalse(list(self.vault.rglob("*.md")))

    def test_linked_destination_is_never_overwritten(self):
        outside = self.root / "outside.md"
        outside.write_text("untouched", encoding="utf-8")
        path = self.vault / "05-灵感想法" / "linked.md"
        try:
            path.hardlink_to(outside)
        except OSError:
            self.skipTest("Hard links unavailable on this volume")
        self.cli("--title", "linked", "--apply", failure=True)
        self.assertEqual(outside.read_bytes(), b"untouched")

    def link_directory(self, dest, outside):
        try:
            dest.symlink_to(outside, target_is_directory=True)
        except OSError as exc:
            if getattr(exc, "winerror", None) != 1314:
                self.skipTest(f"symlink unavailable: {exc}")
            import _winapi
            _winapi.CreateJunction(str(outside), str(dest))

    def test_directory_swap_after_validation_is_rechecked_without_dir_fd(self):
        module = runpy.run_path(str(self.root / "capture.py"))
        target = module["destination"]("example", "灵感")
        folder = target.parent
        outside = self.root / "outside"
        outside.mkdir()
        saved = self.vault / "original"
        self.assertEqual(folder.resolve().parent, self.vault)
        self.assertEqual(saved.resolve().parent, self.vault)
        folder.rename(saved)
        self.link_directory(folder, outside)
        with mock.patch.object(os, "supports_dir_fd", set()), self.assertRaises(ValueError):
            module["create"](target, b"example")
        self.assertFalse(list(outside.iterdir()))

    def test_reparse_point_cannot_redirect_creation(self):
        work = self.root / "alternative"
        work.mkdir()
        dest = work / "local"
        outside = self.root / "outside"
        (outside / "知识库/05-灵感想法").mkdir(parents=True)
        self.link_directory(dest, outside)
        (work / "capture.py").write_bytes((self.root / "capture.py").read_bytes())
        self.cli("--title", "禁止", "--apply", failure=True, tool="alternative/capture.py")
        self.assertFalse((outside / "知识库/05-灵感想法/禁止.md").exists())


if __name__ == "__main__":
    unittest.main()
