"""Tests run only in disposable directories with synthetic preferences."""

import datetime as dt
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1]


class SetupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.home = self.base / "brain"
        self.env = dict(os.environ, HOME=str(self.base), USERPROFILE=str(self.base))
        self.env = {k: v for k, v in self.env.items() if not k.upper().startswith("GIT_")}

    def run_py(self, script, *args, cwd=None, ok=True):
        r = subprocess.run(
            [sys.executable, "-I", "-B", "-X", "utf8", str(script), *map(str, args)],
            cwd=cwd or self.base, env=self.env, encoding="utf-8", capture_output=True,
        )
        self.assertEqual(r.returncode == 0, ok, r.stdout + r.stderr)
        return r.stdout.strip()

    def init(self, *args, ok=True):
        return self.run_py(SOURCE / "init.py", *args, ok=ok)

    def test_preview_default_and_install(self):
        self.init()
        self.assertEqual(list(self.base.iterdir()), [])
        before = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
        self.init("--apply")
        after = dt.datetime.now(dt.timezone(dt.timedelta(hours=8))).date()
        self.assertEqual(list(self.base.iterdir()), [self.home])
        config = json.loads((self.home / "config.json").read_text(encoding="utf-8"))
        self.assertIn(config["start_date"], {str(before), str(after)})
        self.assertFalse((self.home / ".git").exists())
        self.assertEqual(list((self.home / "proposed").iterdir()), [])
        self.assertEqual(list((self.home / "skills").iterdir()), [])
        self.assertIn("/inbox.md", (self.home / ".gitignore").read_text(encoding="utf-8"))
        self.assertTrue((self.home / "review" / "README.md").is_file())
        (self.home / "voice.md").write_text("keep", encoding="utf-8")
        self.init("--apply", ok=False)
        self.assertEqual((self.home / "voice.md").read_text(), "keep")

    def test_empty_custom_home_and_quoted_command(self):
        custom = self.base / "测试 O'Brien $(literal)"
        custom.mkdir()
        self.init("--home", custom, "--apply")
        snippet = (custom / "GLOBAL.md").read_text(encoding="utf-8")
        cmd = next(x.strip() for x in snippet.splitlines() if x.startswith("    python"))
        path = str(custom / "context.py")
        if os.name == "nt":
            self.assertTrue(cmd.endswith("'" + path.replace("'", "''") + "'"))
        else:
            self.assertEqual(shlex.split(cmd)[-1], path)
        self.assertFalse(self.home.exists())

    def test_extend_existing_without_upgrading_or_rewriting_the_base(self):
        self.init("--extend", ok=False)
        self.home.mkdir()
        for sub in ("local", "review"):
            (self.home / sub).mkdir()
        for file in ("voice.md", "facts.md", "me.md", "context.py", "GLOBAL.md"):
            (self.home / file).write_bytes(b"unchanged")
        before = {p: p.read_bytes() for p in self.home.rglob("*") if p.is_file()}
        preview = self.init("--extend")
        self.assertIn("保留现有启动脚本", preview)
        self.init("--extend", "--a", ok=False)
        self.assertIn("recall.py", preview)
        self.assertFalse((self.home / "recall.py").exists())
        self.init("--extend", "--apply")
        for p, raw in before.items():
            self.assertEqual(p.read_bytes(), raw)
        for name in ("recall.py", "review/periods.py", "review/distill.py"):
            self.assertEqual((self.home / name).read_bytes(), (SOURCE / name).read_bytes())
        self.assertIn("0 个", self.init("--extend", "--apply"))
        self.assertFalse((self.home / "local/知识库").exists())
        (self.home / "review/distill.py").write_text("custom")
        self.init("--extend", "--apply", ok=False)
        self.assertEqual((self.home / "review/distill.py").read_text(), "custom")

    def test_refuse_git_destination_before_writing(self):
        repo = self.base / "repo"
        repo.mkdir()
        # Git worktrees have a .git file instead of a directory.
        (repo / ".git").write_text("gitdir: fake")
        self.init("--home", repo / "nested" / "private", "--apply", ok=False)
        self.assertFalse((repo / "nested").exists())
        # The source directory is also protected in archives with no .git.
        self.init("--home", SOURCE / "example", ok=False)

    @unittest.skipUnless(shutil.which("git"), "Git is optional for plain directories")
    def test_git_project_isolation(self):
        self.init("--apply")
        project = self.base / "示例项目"
        subprocess.run(["git", "init", "-q", str(project)], cwd=self.base, env=self.env, check=True)
        sub = project / "sub"
        sub.mkdir()
        other = self.base / "other"
        other.mkdir()
        script = self.home / "context.py"
        key = self.run_py(script, "--key", cwd=project)
        self.assertRegex(key, r"^[0-9a-f]{24}$")
        self.env["GIT_DIR"] = str(other)
        self.assertEqual(key, self.run_py(script, "--key", cwd=sub))
        (self.home / "projects" / (key + ".md")).write_text("this project only", encoding="utf-8")
        (self.home / "me.md").write_text("shared preference", encoding="utf-8")
        (self.home / "inbox.md").write_text("private note", encoding="utf-8")
        for cwd in [project, sub, other]:
            out = self.run_py(script, cwd=cwd)
            self.assertEqual("this project only" in out, cwd != other)
            self.assertIn("shared preference", out)
            self.assertNotIn("private note", out)

    def test_linked_project_page_refused(self):
        self.init("--apply")
        script = self.home / "context.py"
        key = self.run_py(script, "--key")
        private = self.base / "unrelated.md"
        private.write_text("do not read")
        try:
            os.link(private, self.home / "projects" / (key + ".md"))
        except OSError:
            self.skipTest("hard links unavailable")
        self.assertNotIn("do not read", self.run_py(script, ok=False))


if __name__ == "__main__":
    unittest.main()
