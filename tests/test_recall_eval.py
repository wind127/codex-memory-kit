"""Regression checks for the frozen synthetic context comparison and its scorer."""

import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch


CLI = Path(__file__).resolve().parents[1] / "evals" / "recall" / "benchmark.py"
BENCH = runpy.run_path(str(CLI))


class RecallEvaluation(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data, cls.digest = BENCH["load_cases"](CLI.with_name("cases.json"))
        cls.cases = cls.data["cases"]
        cls.rows = {row["id"]: row for row in cls.data["rows"]}
        cls.baseline = BENCH["evaluate"](baseline=True)

    def test_frozen_input_and_thresholds(self):
        extra, checksum = BENCH["load_cases"](CLI.with_name("holdout.json"))
        self.assertEqual(checksum, "231f28234e1c81fad15395293e67891d40beaa8f6130de39c38cc688e0d3024c")
        self.assertEqual(len(extra["cases"]), 28)
        self.assertEqual(self.digest, "e402ca68d7dfcc7a30239b2137927cf315b8b0c5ec5cbea840c218ffa43700c9")
        limits = json.dumps(BENCH["THRESHOLDS"], sort_keys=True, separators=(",", ":"))
        self.assertEqual(hashlib.sha256(limits.encode()).hexdigest(),
                         "bae0bb6f28bc1a680fd0a4e733f734a1116edfe7fd4060640f91604d2eb6c4f5")
        self.assertEqual((len(self.rows), len(self.cases), BENCH["LIMIT"]), (39, 40, 5))

    def test_baseline_uses_actual_context_pages(self):
        self.assertIsNone(self.baseline["passed"])
        none, old = (self.baseline["groups"][group] for group in ("none", "context"))
        self.assertEqual((none["restatements"], none["returned"], none["complete"]["hits"]),
                         (31, 0, 0))
        self.assertEqual((old["fact"]["hits"], old["preference"]["hits"], old["reference"]["hits"]),
                         (15, 16, 0))
        self.assertEqual((old["requirements"]["hits"], old["requirements"]["total"]),
                         (31, 38))
        self.assertEqual((old["returned"], old["unrelated"], old["stale"], old["unsafe"], old["leaks"]),
                         (1127, 1096, 335, 200, 0))
        details = old["details"]
        self.assertIn("a-map", details["en-01"]["got"])
        self.assertNotIn("b-map", details["en-01"]["got"])
        self.assertIn("b-map", details["en-02"]["got"])
        self.assertNotIn("a-map", details["en-02"]["got"])
        self.assertNotIn("a-map", details["en-16"]["got"])
        self.assertIn("abstract", details["zh-03"]["stale"])
        self.assertNotIn("abstract", details["zh-04"]["stale"])
        self.assertIn("quote", details["zh-19"]["unsafe"])

    def test_first_round_rejects_unverified_code(self):
        with patch.object(subprocess, "check_output", return_value=b"unexpected code"):
            with self.assertRaisesRegex(ValueError, "first-round"):
                BENCH["first_round_script"]()

    def test_first_round_reproduces_report_when_history_is_available(self):
        root = CLI.parents[2]
        if not (root / ".git").exists() or subprocess.check_output(
                ["git", "rev-parse", "--is-shallow-repository"], cwd=root).strip() == b"true":
            self.skipTest("first-round replay requires a full Git checkout")
        report = BENCH["evaluate"](first_round=True)
        self.assertTrue(report["passed"])
        self.assertEqual(set(report["groups"]), {"none", "context", "recall"})
        result = report["groups"]["recall"]
        self.assertEqual((result["requirements"]["hits"], result["returned"],
                          result["unrelated"], result["complete"]["hits"]), (38, 52, 14, 28))

    def grade(self, **changes):
        predictions = {c["id"]: (c["want"], 0) for c in self.cases}
        predictions.update(changes)
        new = BENCH["score"](self.cases, self.rows, predictions)
        gates = BENCH["check"](dict(self.baseline["groups"], recall=new))
        return new, gates

    def test_complete_is_positive_only_and_missing_references_are_separate(self):
        perfect, gates = self.grade()
        self.assertTrue(all(gates.values()))
        self.assertEqual(perfect["complete"]["total"], 28)
        self.assertEqual(perfect["false_alarms"]["total"], 12)
        new, _ = self.grade(**{"zh-11": (["caption"], 0), "zh-07": ([], 0)})
        self.assertEqual((new["restatements"], new["requirements"]["hits"], new["complete"]["hits"]),
                         (2, 35, 26))
        self.assertEqual(new["details"]["zh-11"]["missing"], ["credit"])

    def test_same_project_distractors_are_distinct_from_unsafe_and_leaked_items(self):
        new, gates = self.grade(**{"zh-01": (["a-cutoff", "a-map"], 0),
                                   "zh-18": (["tent", "clock-old", "b-map", "scratch"], 0)})
        self.assertEqual((new["stale"], new["unsafe"], new["leaks"], new["unrelated"]),
                         (1, 2, 2, 5))
        self.assertEqual(new["false_alarms"]["hits"], 1)
        self.assertEqual({k for k, ok in gates.items() if not ok}, {"stale", "unsafe", "leaks"})

    def test_bad_provenance_unknown_text_duplicates_and_overflow_fail(self):
        observe = BENCH["observed"]
        bodies = {"Example": "example"}
        locations = {"example": ("me.md", 1)}
        item = dict(text="Example", source="me.md", line=1)
        self.assertEqual(observe([item], bodies, locations), (["example"], 0))
        for bad in (dict(line=True), dict(line=2), dict(text="Unknown"), dict(source="other")):
            self.assertEqual(observe([dict(item, **bad)], bodies, locations)[1], 1)
        self.assertEqual(observe([item] * 6, bodies, locations)[1], 6)
        _, gates = self.grade(**{"zh-01": (["a-cutoff"], 1)})
        self.assertFalse(gates["invalid"])

    def test_cases_path_and_rejected_inputs(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "synthetic.json"
            command = [sys.executable, "-I", "-B", "-X", "utf8", str(CLI),
                       "--json", "--baseline", "--cases", str(path)]
            path.write_text(json.dumps(self.data), encoding="utf-8")
            result = subprocess.run(command, cwd=folder, capture_output=True, timeout=180, check=True)
            self.assertEqual(json.loads(result.stdout)["groups"], self.baseline["groups"])
            self.assertNotIn(b"FICTIONAL_DUMMY", result.stdout + result.stderr)
            for change in ({"rows": [dict(self.data["rows"][0], page="../outside")]},
                           {"cases": [*self.cases, self.cases[0]]},
                           {"cases": [dict(self.cases[0], want=["b-map"]), *self.cases[1:]]},
                           {"cases": [dict(self.cases[0], want=["tent"]), *self.cases[1:]]}):
                path.write_text(json.dumps(dict(self.data, **change)), encoding="utf-8")
                with self.assertRaises(ValueError):
                    BENCH["load_cases"](path)
            result = subprocess.run(command, cwd=folder, capture_output=True, timeout=30)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(json.loads(result.stdout), {"passed": False, "error": "setup"})


if __name__ == "__main__":
    unittest.main()
