"""Exercise the optional installer in disposable homes with synthetic notes."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1]
INSTALLER = SOURCE / "obsidian" / "setup.py"
TOOLS = ("knowledge.py", "capture.py", "profile_report.py")


class VaultSetupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.home = self.base / "brain"
        self.vault = self.home / "local" / "知识库"
        self.env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
        self.env.update(HOME=str(self.base), USERPROFILE=str(self.base),
                        APPDATA=str(self.base / "appdata"), LOCALAPPDATA=str(self.base / "localappdata"))
        self.run_script(SOURCE / "init.py", "--apply")

    def run_script(self, script, *args, ok=True, stdin=""):
        result = subprocess.run(
            [sys.executable, "-I", "-B", "-X", "utf8", str(script), *map(str, args)],
            cwd=self.base, env=self.env, input=stdin, capture_output=True, encoding="utf-8", timeout=20,
        )
        message = result.stdout + result.stderr
        self.assertEqual(result.returncode, 0 if ok else 1, message)
        self.assertNotIn("Traceback", message)
        return message

    def setup_vault(self, *args, ok=True):
        return self.run_script(INSTALLER, *args, ok=ok)

    def snapshot(self):
        return {p: (p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
                for p in self.base.rglob("*")}

    def test_default_preview_and_install_are_separate(self):
        before = self.snapshot()
        output = self.setup_vault()
        self.assertIn("仅预览", output)
        self.assertIn("00-首页.md", output)
        self.assertNotIn(".obsidian", output)
        self.assertEqual(before, self.snapshot())
        self.setup_vault("--apply")
        self.assertFalse((self.vault / ".obsidian").exists())
        self.assertEqual(set(self.base.iterdir()), {self.home})
        for name in TOOLS:
            self.assertEqual((self.home / name).read_bytes(), (INSTALLER.parent / name).read_bytes())
        for path, metadata in before.items():
            if path.is_file():
                self.assertEqual((path.stat().st_mtime_ns, path.read_bytes()), metadata)
        expected = {"01-每日笔记", "02-知识卡片", "03-科研论文", "04-AI技术", "05-灵感想法",
                    "06-项目笔记", "07-阅读收藏", "08-个人成长", "09-模板", "99-附件"}
        self.assertEqual({p.name for p in self.vault.iterdir() if p.is_dir()}, expected)
        self.assertTrue((self.vault / "01-每日笔记/第一篇日记.md").is_file())
        template = (self.vault / "09-模板/每日笔记.md").read_text(encoding="utf-8")
        self.assertIn("{{date:YYYY-MM-DD}}", template)
        for p in self.vault.rglob("*.md"):
            self.assertNotIn(str(self.base), p.read_text(encoding="utf-8"))

    def test_custom_home_and_explicit_vault_settings(self):
        custom = self.base / "测试 O'Brien 空格"
        self.run_script(SOURCE / "init.py", "--home", custom, "--apply")
        args = ("--home", custom, "--configure-vault")
        before = self.snapshot()
        self.assertIn("app.json", self.setup_vault(*args))
        self.assertEqual(before, self.snapshot())
        self.setup_vault(*args, "--apply")
        self.assertFalse(self.vault.exists())
        settings = custom / "local/知识库/.obsidian"
        config = {f.name: json.loads(f.read_text(encoding="utf-8")) for f in settings.iterdir()}
        self.assertEqual(set(config), {"app.json", "daily-notes.json", "templates.json"})
        self.assertEqual(config["app.json"]["newFileFolderPath"], "05-灵感想法")
        self.assertEqual(config["app.json"]["attachmentFolderPath"], "99-附件")
        self.assertEqual(config["daily-notes.json"]["folder"], "01-每日笔记")
        self.assertEqual(config["daily-notes.json"]["template"], "09-模板/每日笔记")
        self.assertFalse(config["daily-notes.json"]["autorun"])
        self.assertEqual(config["templates.json"]["folder"], "09-模板")
        self.assertEqual(set(self.base.iterdir()), {self.home, custom})

    def test_rerun_preserves_edited_notes_and_settings(self):
        self.setup_vault("--apply")
        note = self.vault / "00-首页.md"
        note.write_text("custom home", encoding="utf-8")
        settings = self.vault / ".obsidian/app.json"
        settings.parent.mkdir()
        settings.write_text('{"mySetting":true}', encoding="utf-8")
        result = self.setup_vault("--configure-vault", "--apply")
        self.assertIn("手动核对", result)
        self.assertEqual(settings.read_text(), '{"mySetting":true}')
        self.assertEqual(note.read_text(), "custom home")
        before = self.snapshot()
        self.setup_vault("--configure-vault", "--apply")
        self.assertEqual(before, self.snapshot())

    def test_installed_tools_work_in_isolation(self):
        self.setup_vault("--apply")
        links = json.loads(self.run_script(self.home / "knowledge.py", "--json", "links", "00-首页"))
        self.assertIn("使用指南.md", links["outgoing"])
        self.assertFalse(links["missing"])
        self.run_script(self.home / "capture.py", "--title", "合成笔记", "--category", "卡片",
                        "--apply", stdin="仅用于离线测试")
        self.assertTrue((self.vault / "02-知识卡片/合成笔记.md").is_file())
        data = dict(role="user", source="other", turn_id="test", chat_id="sample", text="合成笔记正文")
        self.run_script(self.home / "profile_report.py", "--apply", stdin=json.dumps(data) + "\n")
        report, = (self.vault / "08-个人成长").glob("*.md")
        self.assertNotIn(data["text"], report.read_text(encoding="utf-8"))

    def test_preflight_stops_before_copying_when_a_script_differs(self):
        (self.home / TOOLS[-1]).write_text("original", encoding="utf-8")
        before = self.snapshot()
        self.setup_vault("--apply", ok=False)
        self.assertEqual(before, self.snapshot())

    def test_first_install_conflicting_note_blocks_every_write(self):
        target = self.vault / "09-模板/灵感.md"
        target.parent.mkdir(parents=True)
        target.write_text("existing note", encoding="utf-8")
        before = self.snapshot()
        self.setup_vault("--configure-vault", "--apply", ok=False)
        self.assertEqual(before, self.snapshot())

    def test_refuse_uninitialized_home_source_and_enclosing_repo(self):
        self.setup_vault("--home", self.base / "unknown", "--apply", ok=False)
        self.setup_vault("--home", SOURCE, ok=False)
        self.assertFalse((self.base / "unknown").exists())
        (self.base / ".git").write_text("gitdir: synthetic")
        self.setup_vault("--apply", ok=False)
        self.assertFalse(self.vault.exists())

    @unittest.skipUnless(shutil.which("git"), "Git is optional outside repositories")
    def test_orphan_ancestor_directory_with_independent_private_repo(self):
        marker = self.base / ".git"
        marker.mkdir()
        self.setup_vault(ok=False)
        subprocess.run(["git", "init", "-q", str(self.home)], env=self.env,
                       cwd=self.base, timeout=20, check=True)
        self.setup_vault()
        (marker / "HEAD").write_text("ref: refs/heads/test\n")
        self.setup_vault(ok=False)
        self.assertFalse(self.vault.exists())

    @unittest.skipUnless(shutil.which("git"), "Git is optional outside repositories")
    def test_allow_independent_private_git_but_refuse_remote(self):
        subprocess.run(["git", "init", "-q", str(self.home)], env=self.env,
                       cwd=self.base, timeout=20, check=True)
        self.setup_vault("--apply")
        self.assertTrue((self.vault / "00-首页.md").is_file())
        with (self.home / ".git/config").open("a", encoding="utf-8") as file:
            file.write('\n[remote "example"]\n    url = https://example.invalid/repo.git\n')
        self.setup_vault("--apply", "--configure-vault", ok=False)
        self.assertFalse((self.vault / ".obsidian").exists())

    def test_refuse_nested_git_and_worktree(self):
        (self.home / "local/.git").mkdir()
        self.setup_vault("--apply", ok=False)
        self.assertFalse(self.vault.exists())
        (self.home / ".git").write_text("gitdir: synthetic")
        self.setup_vault("--apply", ok=False)

    def test_existing_config_file_conflict_stops_before_first_write(self):
        path = self.vault / ".obsidian/templates.json"
        path.mkdir(parents=True)
        before = self.snapshot()
        self.setup_vault("--configure-vault", "--apply", ok=False)
        self.assertEqual(before, self.snapshot())

    def test_refuse_hardlinked_files_even_when_bytes_match(self):
        original = self.base / "copy"
        original.write_bytes((INSTALLER.parent / TOOLS[-1]).read_bytes())
        try:
            os.link(original, self.home / TOOLS[-1])
        except OSError:
            self.skipTest("No hard links on this volume")
        self.setup_vault("--apply", ok=False)
        self.assertFalse(self.vault.exists())
        self.assertFalse((self.home / TOOLS[0]).exists())

    def test_refuse_linked_directory_before_writing_any_file(self):
        outside = self.base / "outside"
        outside.mkdir()
        self.vault.mkdir()
        link = self.vault / "09-模板"
        try:
            link.symlink_to(outside, target_is_directory=True)
        except OSError as error:
            if getattr(error, "winerror", None) != 1314:
                self.skipTest("No directory links on this volume")
            import _winapi
            _winapi.CreateJunction(str(outside), str(link))
        self.setup_vault("--apply", ok=False)
        self.assertFalse((self.home / TOOLS[0]).exists())
        self.assertEqual(list(outside.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
