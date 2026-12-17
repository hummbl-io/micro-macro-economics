import contextlib
import io
import json
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from unittest import TestCase

from extensions.quant.__main__ import main
from extensions.quant.model import observed, project
from extensions.quant.report import render


EXAMPLE = Path(__file__).resolve().parents[1] / "extensions" / "quant" / "example.json"


class QuantTests(TestCase):
    def setUp(self):
        self.plan = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        self.cash = {
            "period_end_utc": "2025-06-30T23:59:59.999999+00:00",
            "cash_at_beginning_cents": 400, "net_change_in_cash_cents": -125,
            "cash_at_end_cents": 275, "cash_inflows_cents": 100,
            "cash_outflows_cents": 225, "reconciled": True,
            "cash_history_observed": True, "reconciliation_difference_cents": 0,
            "unclassified_count": 2, "imbalanced_cash_journal_count": 0,
        }
        self.summary = {
            "version": 1, "completed_effects": 2, "used_effects": 0, "unknown_use_effects": 2,
            "measured_effects": 0, "unknown_time_effects": 2, "beneficiaries": [],
            "net_minutes_saved": None, "known_cost_effects": 2,
            "unknown_cost_effects": 0, "known_cost_usd_micros": 0,
        }

    def test_example(self):
        p = project(self.plan)
        local, capped, higher, slow = p["scenarios"]
        self.assertEqual((local["totals"]["units"], local["closing_cents"]), (65, 207500))
        self.assertEqual(local["recurring_break_even_units"], 5)
        self.assertEqual(capped["totals"]["metered_cents"], 72800)
        self.assertEqual(capped["weeks"][0]["extra_units_if_cap_removed"], 1)
        self.assertEqual(capped["weeks"][0]["saturation_cap_cents"], 6400)
        self.assertEqual(higher["weeks"][0]["binding"], ["review"])
        self.assertEqual(higher["weeks"][0]["extra_units_if_cap_removed"], 0)
        self.assertEqual(slow["first_breach_week"], 4)
        self.assertEqual(slow["reserve_gap_cents"], 87160)
        self.assertEqual(p["indexes"]["demand"]["score"]["n"], 3)

    def test_weekly_cash_reconciliation_and_limits(self):
        rng = Random(77)
        for _ in range(65):
            case = self.plan["scenarios"][1]
            lag = rng.randrange(18)
            case.update(collection_weeks=lag, weekly_metered_cap_cents=rng.randrange(20000),
                        machine_units=rng.randrange(30), review_minutes=rng.randrange(1, 150))
            self.plan["opening_cash_cents"] = rng.randrange(500000)
            result = project(self.plan)["scenarios"][1]
            cash = self.plan["opening_cash_cents"]
            rows = result["weeks"]
            for i, row in enumerate(rows):
                self.assertEqual(cash, row["opening_cents"])
                self.assertLessEqual(row["low_cents"], min(cash, row["closing_cents"]))
                self.assertLessEqual(row["metered_cents"], case["weekly_metered_cap_cents"])
                self.assertLessEqual(row["review_minutes"], self.plan["weekly_review_minutes"])
                self.assertLessEqual(row["units"], case["machine_units"])
                self.assertEqual(row["collected_cents"], rows[i-lag]["billed_cents"] if i >= lag else 0)
                cash += (row["prior_receipts_cents"] + row["collected_cents"]
                         - row["required_cents"] - row["direct_cents"] - row["metered_cents"])
                self.assertEqual(cash, row["closing_cents"])
            self.assertEqual(result["low_cents"], min(w["low_cents"] for w in rows))
            self.assertEqual(result["uncollected_cents"],
                             sum(w["billed_cents"] for w in rows[-lag:]) if lag else 0)

    def test_empty_authorization_and_unlimited_budget(self):
        self.plan["weekly_authorized_units"] = 0
        self.plan["scenarios"][1]["weekly_metered_cap_cents"] = 10**12
        for case in project(self.plan)["scenarios"]:
            self.assertEqual(case["totals"]["units"], 0)
            self.assertIn("authorized work", case["weeks"][0]["binding"])

    def test_no_cash_can_deliver_only_when_there_is_no_variable_cost(self):
        self.plan.update(opening_cash_cents=0, reserve_cents=0, weekly_owner_pay_cents=0,
                         weekly_fixed_cents=0, direct_unit_cents=0, commitments=[])
        self.plan["scenarios"][1].update(setup_cents=0, collection_weeks=0)
        local, paid, *_ = project(self.plan)["scenarios"]
        self.assertEqual(local["totals"]["units"], 65)
        self.assertEqual(paid["totals"]["units"], 0)
        self.assertIn("cash", paid["weeks"][0]["binding"])

    def test_cost_shock_rounds_up_and_cannot_imply_break_even(self):
        self.plan["direct_unit_cents"] = 10001
        self.plan["scenarios"][0].update(cost_bps=10001, price_cents=0)
        local = project(self.plan)["scenarios"][0]
        self.assertEqual(local["direct_unit_cents"], 10503)
        self.assertIsNone(local["recurring_break_even_units"])

    def test_future_observation_excluded(self):
        self.assertEqual(project(self.plan)["scenarios"][0]["weekly_demand"], 10)
        self.plan["cutoff"] = "2025-07-15"
        self.assertEqual(project(self.plan)["scenarios"][0]["weekly_demand"], 12)

    def test_reject_invalid_plan(self):
        for fields in [{"demand_anchor": 0}, {"weekly_review_minutes": False},
                       {"weekly_demand": 0.5}, {"scenarios": []}, {"observations": []},
                       {"commitments": [None]}, {"cutoff": "9999-12-31"},
                       {"scenarios": self.plan["scenarios"] * 2},
                       {"commitments": self.plan["commitments"] * 2}]:
            with self.subTest(fields=fields), self.assertRaises(ValueError):
                project(self.plan | fields)

    def test_ledger_boundaries(self):
        with self.assertRaises(ValueError):
            project(self.plan, self.cash)
        self.plan["kind"] = "planning"
        with self.assertRaises(ValueError):
            project(self.plan, self.cash)
        del self.plan["opening_cash_cents"]
        result = project(self.plan, self.cash)
        self.assertEqual(result["opening_cash_cents"], 275)
        self.assertEqual(result["unclassified_count"], 2)
        self.assertEqual(result["scenarios"][0]["first_breach_week"], 0)
        for key, value in [("reconciled", False), ("cash_history_observed", False),
                           ("imbalanced_cash_journal_count", 1),
                           ("cash_at_end_cents", 300), ("cash_inflows_cents", 0),
                           ("period_end_utc", "2025-06-30T00:00:00+00:00"),
                           ("period_end_utc", "2025-07-01T23:59:59.999999+00:00"),
                           ("reconciliation_difference_cents", 1)]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                project(self.plan, self.cash | {key: value})

    def test_observations_unknown_and_zero(self):
        result = observed(self.summary)
        self.assertIsNone(result["net_minutes_saved"])
        self.assertEqual(result["known_cost_usd_micros"], 0)
        self.assertIn("Unknown", render(result))
        for fields in ({"net_minutes_saved": 0}, {"known_cost_effects": 0},
                       {"unknown_use_effects": 1}, {"known_cost_usd_micros": -1}):
            with self.assertRaises(ValueError):
                observed(self.summary | fields)

    def test_private_report_redacts_aliases_and_preserves_loss(self):
        self.summary.update(beneficiaries=["b-0123456789abcdef"], used_effects=1, unknown_use_effects=1,
                            measured_effects=1, unknown_time_effects=1, net_minutes_saved=-7,
                            known_cost_usd_micros=1)
        result = observed(self.summary)
        self.assertNotIn("b-0123", str(result) + render(result))
        self.assertIn("-7 min", render(result))
        self.assertIn("$0.000001", render(result))

    def test_html_escapes_input(self):
        self.plan["offer"] = "<script>alert(1)</script>"
        self.plan["observations"][5]["source"] = '<img src="remote">'
        page = render(project(self.plan))
        self.assertNotIn("<script", page)
        self.assertNotIn("<img", page)
        self.assertIn("&lt;script&gt;", page)
        self.assertIn("default-src 'none'", page)

    def test_cli_no_overwrite_or_mixing(self):
        with TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()):
            target = Path(tmp) / "demo.html"
            main(["--html", str(target)])
            saved = target.read_bytes()
            for args in [["--html", str(target)], [str(EXAMPLE), "--benefits", str(EXAMPLE)],
                         ["--cash", str(EXAMPLE)]]:
                with self.assertRaises(SystemExit):
                    main(args)
            self.assertEqual(target.read_bytes(), saved)

    def test_cli_refuses_private_output_inside_worktree(self):
        with TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()):
            root = Path(tmp)
            (root / ".git").touch()
            summary = root / "summary.json"
            summary.write_text(json.dumps(self.summary), encoding="utf-8")
            with self.assertRaises(SystemExit):
                main(["--benefits", str(summary), "--html", str(root / "output.html")])
            self.assertFalse((root / "output.html").exists())
