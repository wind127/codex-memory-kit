"""Fictional shuffled judgements. No answers, messages or identifying data."""
from pathlib import Path
import runpy
import unittest

score = runpy.run_path(str(Path(__file__).resolve().parents[1] / "evals/recall/delivery.py"))["score"]


class DeliveryTests(unittest.TestCase):
    def test_alignment_and_conservative_disagreement(self):
        report = score([
            dict(order=["recall", "none", "context"], ratings=[["11", "00", "10"], ["10", "00", "10"]]),
            dict(order=["none", "context", "recall"], ratings=[["0", "0", "1"], ["0", "0", "1"]]),
        ])
        self.assertEqual(report["criteria_per_group"], 3)
        self.assertEqual(report["judgements_compared"], 9)
        self.assertEqual(report["disagreements"], 1)
        self.assertEqual(report["groups"]["none"]["met"], 0)
        self.assertEqual(report["groups"]["context"]["met"], 1)
        self.assertEqual(report["groups"]["recall"], dict(met=2, complete=1))

    def test_bad_key_width_nonbinary_or_additional_data(self):
        order = ["none", "context", "recall"]
        rating = ["10", "10", "11"]
        for extra in (dict(order=order[:2]), dict(order=["none"] * 3), dict(text="private"),
                      dict(ratings=[rating]), dict(ratings=[rating, ["00", "11", "1"]]),
                      dict(ratings=[rating, ["00", "11", "01x"]])):
            with self.assertRaises(ValueError):
                score([dict({"order": order, "ratings": [rating, rating]}, **extra)])
