"""Synthetic examples for point-in-time selection and rolling evaluation."""

import json
import unittest
from copy import deepcopy

from extensions.quant.vintages import as_of, evaluate


def observation(month, value, day=None, **overrides):
    return {
        "series": "demo",
        "period": f"2025-{month:02d}-01",
        "available_on": day or f"2025-{month:02d}-15",
        "value": value,
        "unit": "index",
        "source": "synthetic",
        **overrides,
    }


class VintageTests(unittest.TestCase):
    def setUp(self):
        self.rows = [observation(i, 10 * i) for i in range(1, 7)]
        self.cutoff = "2025-06-30"

    def test_as_of_includes_cutoff_day_and_excludes_later_revisions(self):
        revision = observation(1, 15, "2025-03-16")
        other = observation(2, -4, series="another", unit="percent")
        rows = [revision, other, *reversed(self.rows)]
        untouched = deepcopy(rows)
        self.assertEqual(as_of(rows, "2025-03-15"), [other, *self.rows[:3]])
        snapshot = as_of(rows, "2025-03-16", series="demo")
        self.assertEqual(snapshot, [revision, *self.rows[1:3]])
        snapshot[0]["value"] = 200
        self.assertEqual(rows, untouched)
        self.assertEqual(as_of(rows, "2024-12-01"), [])

    def test_known_errors_and_input_order(self):
        result = evaluate(reversed(self.rows), "demo", self.cutoff)
        self.assertEqual(result["status"], "ok")
        self.assertEqual(result["n"], 3)
        self.assertEqual(result["mae"], 20)
        self.assertEqual(result["naive_mae"], 10)
        self.assertTrue(result["limitations"])
        for forecast in result["predictions"]:
            self.assertLess(forecast["origin"], forecast["available_on"])
            self.assertEqual(len(forecast["training"]), 3)
            for row in forecast["training"]:
                self.assertLessEqual(row["available_on"], forecast["origin"])
                self.assertLess(row["period"], forecast["period"])
        json.dumps(result, allow_nan=False)

    def test_late_revision_updates_only_subsequent_origins(self):
        # March's revision arrives after the April forecast was issued in March.
        revised = [*self.rows, observation(3, 90, "2025-04-10")]
        base = evaluate(self.rows, "demo", self.cutoff)["predictions"]
        updated = evaluate(revised, "demo", self.cutoff)["predictions"]
        self.assertEqual(updated[0], base[0])
        self.assertEqual(updated[1]["forecast"], (20 + 90 + 40) / 3)
        self.assertEqual(updated[1]["naive"], 40)
        self.assertEqual(updated[1]["origin"], "2025-04-15")

    def test_score_uses_first_release_and_cutoff_not_later_truth(self):
        initial = evaluate(self.rows, "demo", "2025-04-15")
        revised = [*self.rows, observation(4, -50, "2025-04-17")]
        self.assertEqual(evaluate(revised, "demo", "2025-04-15"), initial)
        self.assertEqual(evaluate(revised, "demo", "2025-04-30")["predictions"],
                         initial["predictions"])
        self.assertEqual(as_of(revised, "2025-04-30")[-1]["value"], -50)

    def test_backfill_and_simultaneous_releases_cannot_rewrite_scores(self):
        rows = [observation(1, 1), observation(3, 3), observation(4, 4, "2025-05-15"),
                observation(5, 5)]
        late = observation(2, 50, "2025-06-10")
        expected = evaluate(rows, "demo", self.cutoff, window=1)
        self.assertEqual(expected, evaluate([late, *rows], "demo", self.cutoff, window=1))
        self.assertEqual([p["actual"] for p in expected["predictions"]], [3, 4])
        self.assertEqual(expected["mae"], expected["naive_mae"])

    def test_unavailable_is_explicit_and_serializable(self):
        for rows in ([], self.rows[:3], [observation(1, 1, series="other")]):
            score = evaluate(rows, "demo", self.cutoff)
            self.assertEqual(score["status"], "unavailable")
            self.assertTrue(score["reason"])
            self.assertEqual(score["n"], 0)
            self.assertIsNone(score["mae"])
            self.assertIsNone(score["naive_mae"])
            self.assertEqual(score["predictions"], [])
            json.dumps(score, allow_nan=False)

    def test_ambiguous_or_invalid_observations_fail_closed(self):
        for bad in (
            {"period": "2025-02-29"}, {"available_on": "20250115"},
            {"available_on": "2024-12-31"}, {"value": True},
            {"value": "10"}, {"value": float("inf")}, {"value": float("nan")},
            {"unit": ""}, {"source": None}, {"series": 7},
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                as_of([{**self.rows[0], **bad}], self.cutoff)
        with self.assertRaises(ValueError):
            evaluate([*self.rows, observation(2, 3)], "demo", self.cutoff)
        with self.assertRaises(ValueError):
            as_of([self.rows[0], observation(2, 3, unit="percent")], self.cutoff)
        for window in (0, -1, 1.5, True):
            with self.subTest(window=window), self.assertRaises(ValueError):
                evaluate(self.rows, "demo", self.cutoff, window=window)
        with self.assertRaises(ValueError):
            as_of([], "yesterday")
