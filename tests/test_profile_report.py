"""Synthetic-only integration tests for the offline summary CLI."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


REPORT = Path(__file__).resolve().parents[1] / "obsidian" / "profile_report.py"
CANARY = "not-for-the-report-297"


def event(text="写一篇读书笔记", **updates):
    return dict({"source": "other", "chat_id": CANARY, "turn_id": "unit-1", "role": "user",
                 "text": text, "timestamp": "2025-12-31T16:01:02Z"}, **updates)


def jsonl(rows):
    return ("\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n").encode()


class ProfileCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.home = self.root / "私有测试"
        self.home.mkdir()
        self.tool = self.home / REPORT.name
        shutil.copyfile(REPORT, self.tool)
        self.marker = self.home / "context.py"
        self.marker.write_text("raise AssertionError\n", encoding="utf-8")
        self.notes = self.home / "local" / "知识库" / "08-个人成长"
        self.notes.mkdir(parents=True)
        self.env = dict(os.environ, HOME=str(self.root), USERPROFILE=str(self.root))

    def invoke(self, *args, data=b"", ok=True):
        cmd = [sys.executable, "-I", "-B", "-X", "utf8", str(self.tool), *args]
        result = subprocess.run(cmd, input=data, capture_output=True, cwd=self.root,
                                env=self.env, timeout=15)
        out = result.stdout.decode()
        err = result.stderr.decode()
        self.assertNotIn(CANARY, out + err)
        self.assertNotIn("Traceback", err)
        self.assertEqual(result.returncode, 0 if ok else 2, err)
        return out

    def result(self, rows):
        return json.loads(self.invoke("--json", data=jsonl(rows)))

    def test_chronology_first_user_turn_and_cross_source_dedup(self):
        text = "整理图书目录的反向链接，优化新同学入门时用的阅读笔记索引。"
        rows = [
            event(text, source="codex", timestamp=None),
            event(text, timestamp="2025-01-01T16:00:01Z"),
            event("简历", turn_id="two", timestamp="2024-12-31T15:59:59Z"),
            event("简历", turn_id="two", timestamp=None),
            event("简历", source="claude", timestamp=None),
        ]
        got = self.result(rows)
        self.assertEqual(got, self.result(list(reversed(rows))))
        self.assertEqual(got["sources"], {"other": 1, "claude": 1})
        self.assertEqual(got["months"], {"2024-12": 1, "unknown": 1})
        self.assertEqual(got["messages"], 3)
        self.assertEqual(got["undated"], 1)
        self.assertEqual(got["topics"]["knowledge"], 1)
        self.assertEqual(got["topics"]["career"], 2)
        self.assertEqual(got["skipped"], {"duplicate_text": 1, "duplicate_id": 1})

    def test_timestamps_units_timezone_and_invalid(self):
        stamps = [0, 1704038400, 1704038400000, "2025-04-30T23:59:00-02:00",
                  "2025-12-31", "invalid", True, None]
        got = self.result([event(chat_id=str(i), timestamp=s) for i, s in enumerate(stamps)])
        self.assertEqual(got["months"], {"1970-01": 1, "2024-01": 2, "2025-05": 1, "unknown": 4})

    def test_no_role_or_context_leak_and_no_execution(self):
        rows = [event("论文", role=r) for r in ("assistant", "system", "developer", "tool", None)]
        rows += [event("论文", source=CANARY), event("> 论文"), event("# AGENTS.md instructions\n论文"),
                 event("<send_user_message_question_reply>面试"), event("<task_notification>论文"),
                 event("<automation>论文"), event("  "), event("[User attached 3 images; image contents were not included]"),
                 event("论文", chat_id=None), event("论文", turn_id={}), 0, {},
                 event("Files mentioned: 论文\n## My request:\n" + CANARY + " 请核对笔记")]
        got = self.result(rows)
        self.assertEqual(got["messages"], 1)
        self.assertEqual(got["topics"]["research"], 0)
        self.assertEqual(got["topics"]["knowledge"], 1)
        self.assertEqual(sum(got["skipped"].values()), len(rows)-1)
        self.assertEqual(list(self.notes.iterdir()), [])

    def test_empty_stdin_and_empty_apply(self):
        self.assertEqual(self.result([])["sessions"], 0)
        self.invoke("--apply", data=b"", ok=False)
        self.assertEqual(list(self.notes.iterdir()), [])

    def test_bad_json_private_input_and_too_long_lines_fail_without_writes(self):
        for bad in [CANARY.encode(), b"\xff", b"["*2000+b"]"*2000,
                    b" " * (2 * 1024 * 1024 + 1)]:
            with self.subTest(length=len(bad)):
                self.invoke("--apply", data=jsonl([event()]) + bad, ok=False)
                self.assertEqual(list(self.notes.iterdir()), [])

    def test_nested_metadata_and_overflow_reject_whole_batch_even_on_ignored_rows(self):
        for bad in (b'{"meta":' + b'[' * 512 + b']' * 512 + b'}',
                    b'{"timestamp":1e9999}', b'{"meta":[-1e9999]}'):
            with self.subTest(length=len(bad)):
                self.invoke("--apply", data=jsonl([event()]) + bad, ok=False)
                self.assertEqual(list(self.notes.iterdir()), [])

    def test_nesting_counts_containers_not_punctuation_in_user_text(self):
        good = b'{"meta":' + b'[' * 511 + b'1.25' + b']' * 511 + b'}'
        text = '记录阅读笔记 ' + ('["{}"]' * 600)
        data = jsonl([event(text)]) + good
        self.assertEqual(json.loads(self.invoke("--json", data=data))["messages"], 1)

    def test_ambiguous_role_and_invalid_json_constants_reject_entire_import(self):
        for raw in [b'{"role":"assistant","role":"user"}', b'{"timestamp":NaN}']:
            self.invoke("--apply", data=jsonl([event()]) + raw, ok=False)
        self.assertEqual(list(self.notes.iterdir()), [])

    def test_polysemy_and_mixed_language(self):
        neutral = ["我想开源节流，衣食住行如何省钱？", "笔记本电脑的电池能回收吗？",
                   "Where do I find my postal code?", "Ask a travel agent to resume the booking."]
        self.assertEqual(sum(self.result([event(s, chat_id=str(i)) for i, s in
                                         enumerate(neutral)])["topics"].values()), 0)
        self.assertEqual(self.result([event("用Python清洗模型微调数据")])["topics"]["ai"], 1)
        self.assertEqual(self.result([event("把Docker image的标签改一下")])["topics"]["media"], 0)

    def test_large_non_secret_and_pasted_content(self):
        text = "播客开头 " + "松" * 20000 + " 简历 " + "风" * 15000 + "去除杂音"
        summary = self.result([event(text)])
        self.assertEqual(summary["topics"]["career"], 0)
        self.assertEqual(summary["topics"]["media"], 1)

    def test_explicit_input_and_private_apply(self):
        sample = self.root / "input.ndjson"
        data = b"\xef\xbb\xbf" + jsonl([event("阅读笔记 " + CANARY)])
        sample.write_bytes(data)
        report = self.invoke("--input", str(sample))
        self.assertIn("1 个会话", report)
        self.assertEqual(list(self.notes.iterdir()), [])
        self.invoke("--input", str(sample), "--apply")
        [new] = self.notes.glob("*.md")
        self.assertEqual(report.splitlines(), new.read_text(encoding="utf-8").splitlines())
        self.assertEqual(sample.read_bytes(), data)
        self.assertEqual(self.marker.read_text(), "raise AssertionError\n")
        if os.name != "nt":
            self.assertEqual(new.stat().st_mode & 0o077, 0)

    def test_linked_input_and_marker_rejected(self):
        source = self.root / "outside.jsonl"
        source.write_bytes(jsonl([event()]))
        try:
            os.link(source, self.root / "inside.jsonl")
            os.link(self.marker, self.root / "linked")
        except OSError:
            self.skipTest("Hard links unavailable on this filesystem")
        self.invoke("--input", str(source), ok=False)
        self.invoke("--apply", data=jsonl([event()]), ok=False)
        self.assertEqual(list(self.notes.iterdir()), [])

    def test_chatgpt_active_branch_and_hidden_content(self):
        def node(parent, text, role="user", hidden=False):
            return {"parent": parent, "message": {"author": {"role": role},
                    "content": {"parts": [{"asset_pointer": CANARY}, text]},
                    "metadata": {"is_visually_hidden_from_conversation": hidden}}}
        mapping = {"a": node(None, "笔记"), "b": node("a", "简历", "assistant"),
                   "c": node("b", "论文"), "d": node("b", "面试", hidden=True),
                   "e": node("d", "小说")}
        def archive(head):
            return json.dumps([{"conversation_id": CANARY, "current_node": head,
                                "mapping": mapping}]).encode()
        flags = ("--format", "chatgpt", "--json")
        out = json.loads(self.invoke(*flags, data=archive("e")))
        self.assertEqual((out["sessions"], out["messages"]), (1, 2))
        self.assertEqual({k for k, v in out["topics"].items() if v}, {"knowledge", "creative"})
        self.invoke(*flags, data=archive("missing"), ok=False)
        mapping["a"]["parent"] = "b"
        self.invoke(*flags, data=archive("b"), ok=False)

    def test_codex_ignores_automation_child_threads_and_duplicate_response_items(self):
        def item(turn, text, parent=CANARY):
            return {"type": "event_msg", "payload": {"type": "item_completed",
                    "turn_id": turn, "thread_id": parent, "item": {"type": "UserMessage",
                    "id": turn, "content": [{"type": "text", "text": text}]}}}
        rows = [
            {"type": "session_meta", "payload": {"id": CANARY, "source": "cli"}},
            {"type": "event_msg", "payload": {"type": "task_started", "turn_id": "auto",
             "turn_attribution": {"turn_trigger": "heartbeat"}}},
            item("auto", "面试"), item("t1", "论文"), item("t2", "知识库", "unrelated"),
            {"type": "response_item", "payload": {"role": "user", "text": "论文"}},
        ]
        flags = ("--format", "codex", "--json")
        got = json.loads(self.invoke(*flags, data=jsonl(rows)))
        self.assertEqual(got["messages"], 1)
        self.assertEqual(sum(got["topics"].values()), 1)
        self.assertEqual(got["topics"]["research"], 1)
        rows[0]["payload"]["source"] = {"subagent": {"thread_spawn": {}}}
        self.invoke(*flags, data=jsonl(rows), ok=False)


if __name__ == "__main__":
    unittest.main()
