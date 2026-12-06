"""Run with python -I -B -X utf8 test_ledger.py. All data lives in a temporary tree."""
from datetime import date
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("ledger", Path(__file__).resolve().parents[1] / "ledger.py")
ledger = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ledger)


class LedgerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        ledger.ROOT = Path(temp.name).resolve()
        ledger.STORE = ledger.ROOT / "proposed"
        self.config = ledger.ROOT / "config.json"
        self.config.write_text('{"start_date":"2021-02-05"}', encoding="utf-8")
        ledger.TODAY = date(2021, 2, 7)
        self.memory = ledger.ROOT / "voice.md"
        self.memory.write_bytes(b"original")
        self.record = dict(day="2021-02-05", coverage="虚构会话", issues=[], items=[dict(
            scope="通用", topic="标注版本", target="voice.md", basis="在测试中纠正过两次", change="标注版本"
        )])
        self.report = ledger.STORE / "2021-02-05.md"

    def tearDown(self):
        self.assertEqual(self.memory.read_bytes(), b"original")

    def test_require_valid_private_config(self):
        self.config.unlink()
        with self.assertRaises(ValueError):
            ledger.pending()
        for raw in ('{}', '[]', '{', '{"start_date":null}', '{"start_date":"20210205"}',
                    '{"start_date":"2021-02-29"}', '{"start_date":"2021-02-08"}'):
            self.config.write_text(raw, encoding="utf-8")
            with self.subTest(config=raw), self.assertRaises(ValueError):
                ledger.save(self.record)
        self.assertFalse(self.report.exists())

    def test_complete_days_only(self):
        self.assertEqual(ledger.pending(), ["2021-02-05", "2021-02-06"])
        for invalid in ("2021-02-04", "2021-02-07", "2021-02-08", "../2021-02-06"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                ledger.save(dict(self.record, day=invalid))

    def test_incomplete_retry_dedup_and_completion(self):
        incomplete = dict(self.record, issues=["一页读取失败"])
        self.assertEqual(ledger.save(incomplete), ["20210205-01"])
        initial = self.report.read_bytes()
        self.assertIn("2021-02-05", ledger.pending())
        self.assertEqual(ledger.save(incomplete), [])
        self.assertEqual(self.report.read_bytes(), initial)
        self.assertEqual(ledger.save(self.record), [])
        self.assertEqual(ledger.pending(), ["2021-02-06"])
        done = self.report.read_bytes()
        self.assertEqual(ledger.save(self.record), [])
        self.assertEqual(self.report.read_bytes(), done)
        self.assertEqual(ledger.save(dict(self.record, day="2021-02-06")), [])
        self.assertEqual(ledger.pending(), [])

    def test_reject_malicious_targets(self):
        for target in ("../voice.md", "C:/voice.md", "..\\voice.md", "AGENTS.md",
                       "skills/../SKILL.md", "projects/../../me.md"):
            with self.subTest(target=target), self.assertRaises(ValueError):
                ledger.save(dict(self.record, items=[dict(self.record["items"][0], target=target)]))
        self.assertFalse(self.report.exists())

    def test_reject_hardlink_to_formal_memory(self):
        ledger.STORE.mkdir()
        try:
            os.link(self.memory, self.report)
        except OSError:
            self.skipTest("No hardlink support on this filesystem")
        with self.assertRaises(ValueError):
            ledger.save(self.record)

    def test_reject_secrets_and_unsafe_markup(self):
        for value in ("token=example", "script\nline", "name@example.test",
                      "<!-- reviewed -->", "![click](file:///example)"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                ledger.save(dict(self.record, coverage=value))
        self.assertFalse(self.report.exists())

    def test_inbox_only_target_day_and_no_secret(self):
        (ledger.ROOT / "inbox.md").write_text(
            "2021-02-04 old\n2021-02-05 token=placeholder\nundated\n2021-02-06 next\n",
            encoding="utf-8",
        )
        result = ledger.inbox("2021-02-05")
        self.assertEqual(result["undated"], [3])
        self.assertEqual(result["lines"], [[2, "[已隐去]"]])


if __name__ == "__main__":
    unittest.main()
