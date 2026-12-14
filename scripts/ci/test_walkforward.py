import copy
import unittest
from pathlib import Path
from walkforward import (
    BASELINE, COMMON, choose, decision_specs, lock_object, training_specs,
    validate_plan, validate_rows,
)
from evaluation_report import load_json

PLAN = load_json(Path(__file__).with_name("walkforward-plan.json"))
COMMIT = "test-commit"


def rows_for(run_spec):
    w = run_spec["windows"][0]
    rows = []
    for i, case in enumerate(run_spec["scenarios"]):
        active = bool(case["execution"])
        rows.append(dict(
            **COMMON, source_commit=COMMIT, window=w["id"], window_role=w["role"],
            from_requested=w["from"], to_requested_exclusive=w["to"],
            scenario=case["name"], fast_ema=case["fast"], slow_ema=case["slow"],
            execution_enabled=active, run_id=w["id"] + "-" + case["name"],
            server="Demo", symbol="EURUSD_o", compiler_version="6411",
            ticks=10000, first_tick_server_time=w["from"].replace(".", "-") + " 01:00:00",
            last_tick_server_time=w["to"].replace(".", "-") + " 00:00:00",
            trades=40 if active else 0, deals=80 if active else 0,
            net_profit=100 * i if active else 0,
            max_equity_drawdown_pct=2 if active else 0, expectancy=2 if active else 0,
        ))
    return rows


class WalkForwardTests(unittest.TestCase):
    def setUp(self):
        self.specs = training_specs(PLAN)
        self.training = [rows_for(s) for s in self.specs]

    def test_plan_valid(self):
        validate_plan(PLAN)
        self.assertEqual(len(self.specs), 2)
        self.assertEqual(len(self.specs[0]["scenarios"]), 5)

    def test_reject_overlapping_intervals(self):
        plan = copy.deepcopy(PLAN)
        plan["folds"][0]["forward"]["from"] = plan["folds"][0]["train"]["from"]
        with self.assertRaisesRegex(ValueError, "Overlapping"):
            validate_plan(plan)

    def test_reject_changed_candidates(self):
        plan = copy.deepcopy(PLAN)
        plan["candidates"][0]["fast"] = 6
        with self.assertRaisesRegex(ValueError, "candidate"):
            validate_plan(plan)

    def test_reject_changed_policy(self):
        plan = copy.deepcopy(PLAN)
        plan["eligibility"]["minimum_trades"] = 1
        with self.assertRaisesRegex(ValueError, "eligibility"):
            validate_plan(plan)

    def test_complete_native_summary(self):
        self.assertEqual(len(validate_rows(self.training[0], self.specs[0], COMMIT)), 5)

    def test_missing_matrix(self):
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            validate_rows(self.training[0][:-1], self.specs[0], COMMIT)

    def test_wrong_commit_rejected(self):
        self.training[0][1]["source_commit"] = "stale"
        with self.assertRaisesRegex(ValueError, "evidence mismatch"):
            validate_rows(self.training[0], self.specs[0], COMMIT)

    def test_wrong_history_rejected(self):
        self.training[0][1]["ticks"] += 1
        with self.assertRaisesRegex(ValueError, "history or environment"):
            validate_rows(self.training[0], self.specs[0], COMMIT)

    def test_control_cannot_trade(self):
        self.training[0][0]["trades"] = 1
        with self.assertRaisesRegex(ValueError, "Inactive"):
            validate_rows(self.training[0], self.specs[0], COMMIT)

    def test_highest_eligible_net(self):
        self.assertEqual(choose([self.training[0]], PLAN)["chosen"], "ema-15-35")

    def test_drawdown_and_minimum_trades_filters(self):
        self.training[0][4]["max_equity_drawdown_pct"] = 5.01
        self.training[0][3]["trades"] = 19
        self.assertEqual(choose([self.training[0]], PLAN)["chosen"], "ema-9-21")

    def test_negative_net_never_eligible(self):
        for row in self.training[0][1:]:
            row["net_profit"] = -10
        result = choose([self.training[0]], PLAN)
        self.assertIsNone(result["chosen"])
        self.assertTrue(all(not r["eligible"] for r in result["ranking"]))

    def test_tie_break_lower_drawdown_then_ema(self):
        for row in self.training[0][1:]:
            row["net_profit"] = 100
        self.training[0][1]["max_equity_drawdown_pct"] = 3
        self.assertEqual(choose([self.training[0]], PLAN)["chosen"], "ema-9-21")

    def test_final_candidate_must_pass_both_training_windows(self):
        self.training[1][4]["net_profit"] = -1
        self.assertEqual(choose(self.training, PLAN)["chosen"], "ema-12-26")

    def test_no_trade_selection_keeps_control(self):
        specs = decision_specs(PLAN, [{"chosen": None}] * 3)
        for s in specs:
            self.assertEqual(s["scenarios"][1], BASELINE)
            self.assertEqual(s["scenarios"][2]["execution"], 0)

    def test_lock_deterministic_and_bound_to_hash(self):
        a = lock_object(PLAN, self.training, COMMIT, {"summary": "abc"})
        b = lock_object(PLAN, self.training, COMMIT, {"summary": "abc"})
        self.assertEqual(a, b)
        self.assertNotEqual(a, lock_object(PLAN, self.training, COMMIT, {"summary": "changed"}))
        self.assertFalse(a["automatic_promotion"])
        self.assertEqual([s["windows"][0]["id"] for s in a["evaluation_specs"]],
                         ["wf-forward-01", "wf-forward-02", "wf-final"])

    def test_fold_one_selection_independent_of_later_training(self):
        a = lock_object(PLAN, self.training, COMMIT, {})
        self.training[1][4]["net_profit"] = -1000
        b = lock_object(PLAN, self.training, COMMIT, {})
        self.assertEqual(a["decisions"][0], b["decisions"][0])
        self.assertNotEqual(a["decisions"][1], b["decisions"][1])


if __name__ == "__main__":
    unittest.main()
