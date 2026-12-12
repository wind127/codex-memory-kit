"""Test the standalone preview with only synthetic files."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "ledger.py"


class PreviewTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name).resolve()
        self.file = self.folder / "review.json"
        self.script = self.folder / "review" / "ledger.py"
        self.script.parent.mkdir()
        self.script.write_bytes(SCRIPT.read_bytes())
        self.source = dict(source="recallnest", conversation_id="d246344b-b6e8-411c-8001-5d4de9c4042d",
                           message_id="322b4535-95fd-4a9a-ab7d-60e1910b713a", version=4,
                           relation="support", timestamp="2026-01-31T16:01:00+00:00")
        self.item = dict(format="selfdiff.memory-review.v1", insight_id="a"*32, revision=3,
                         origin="user_revision", verdict="confirmed", text="我会先做小版本。", sources=[self.source])

    def run_preview(self, *extra):
        before = {path: path.read_bytes() for path in self.folder.rglob("*") if path.is_file()}
        result = subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", str(self.script),
                                 "preview-selfdiff", str(self.file), *extra], cwd=self.folder, capture_output=True,
                                encoding="utf-8", timeout=10)
        self.assertEqual(before, {path: path.read_bytes() for path in self.folder.rglob("*") if path.is_file()})
        self.assertFalse((self.folder / "proposed").exists())
        return result

    def test_no_install_or_mutation_and_dedup(self):
        self.item["sources"] = [self.source, self.source, dict(self.source, relation="counter")]
        self.file.write_text(json.dumps(self.item), encoding="utf-8")
        result = self.run_preview()
        self.assertEqual(result.returncode, 0, result.stderr)
        data = json.loads(result.stdout)
        self.assertEqual(data["status"], "待人工确认")
        self.assertFalse(data["written"])
        self.assertFalse(data["index_checked"])
        self.assertEqual(data["distinct_messages"], 1)
        self.assertEqual(data["relations"], {"support": 1, "counter": 1, "context": 0})
        self.assertEqual(data["text"], self.item["text"])
        self.assertEqual(data["sources"], [self.source, dict(self.source, relation="counter")])
        self.assertEqual(data["coverage"], {"conversations": 1, "utc_days": 1,
                                            "mixed_messages": 1, "support_messages": 1})
        self.assertNotIn("items", data)
        self.assertNotIn("target", data)

    def test_matching_and_stale_selection_index(self):
        index = self.folder / "index.json"
        self.file.write_text(json.dumps(self.item), encoding="utf-8")
        ref = {k: self.source[k] for k in ("conversation_id", "message_id", "timestamp", "version")}

        def check(rows):
            info = dict(written=False, message_count=len(rows), selection_sha256="a"*64, messages=rows)
            index.write_text(json.dumps(info), encoding="utf-8-sig")
            return self.run_preview("--index", str(index))

        result = check([ref])
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(json.loads(result.stdout)["index_checked"])
        for bad in [[dict(ref, version=5)], [dict(ref, version=True)], [ref, ref],
                    [dict(ref, conversation_id=ref["message_id"])], [dict(ref, text="private")]]:
            result = check(bad)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(result.stdout)
            self.assertNotIn("private", result.stderr)
            self.assertNotIn("Traceback", result.stderr)

    def assert_rejected(self):
        result = self.run_preview()
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(result.stdout)
        self.assertIn("无法预览", result.stderr)
        self.assertNotIn("private", result.stderr)
        self.assertNotIn("Traceback", result.stderr)

    def test_reject_unapproved_sensitive_and_ambiguous_data(self):
        for changes in [
            {"revision": True}, {"insight_id": "private"}, {"format": "SelfDiff"},
            {"verdict": "partial"}, {"origin": "model"}, {"observation": "private"},
            {"text": "password:private"}, {"text": "private@example.com"}, {"text": "private\nclaim"},
            {"text": "private\u2028"}, {"text": "private\u2029"},
            {"text": "private\u202e"}, {"text": " "}, {"sources": []}, {"sources": [dict(self.source, quote="private")]},
            {"sources": [dict(self.source, relation="context")]}, {"sources": [dict(self.source, version=True)]},
            {"sources": [dict(self.source, timestamp="2026-01-31T16:01:00")]},
            {"sources": [dict(self.source, source="private")]},
            {"sources": [self.source, dict(self.source, version=5)]},
        ]:
            with self.subTest(keys=list(changes)):
                self.file.write_text(json.dumps(dict(self.item, **changes)), encoding="utf-8")
                self.assert_rejected()

    def test_reject_missing_malformed_or_linked_input(self):
        self.assert_rejected()
        for payload in (b"{", b"\xff", b" "*65537, b'{"text":"private",' + json.dumps(self.item).encode()[1:]):
            self.file.write_bytes(payload)
            self.assert_rejected()
        self.file.write_text(json.dumps(self.item), encoding="utf-8")
        os.link(self.file, self.folder / "alias.json")
        self.assert_rejected()
