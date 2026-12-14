import copy
import unittest
from pathlib import Path
from evaluation_report import collect, load_json, markdown, validate_plan

PLAN = load_json(Path(__file__).with_name("evaluation-plan.json"))
COMMIT = "test-commit"


def fixture():
    summaries = {}
    for w in PLAN["windows"]:
        rows = []
        for c in PLAN["scenarios"]:
            enabled = bool(c["execution"])
            rows.append(dict(
                scenario=c["name"], window=w["id"], window_role=w["role"],
                source_commit=COMMIT, run_id=w["id"] + "-" + c["name"],
                from_requested=w["from"], to_requested_exclusive=w["to"],
                fast_ema=c["fast"], slow_ema=c["slow"], execution_enabled=enabled,
                canonical_symbol="EURUSD", symbol="EURUSD_o", server="Demo",
                compiler_version="6411", timeframe="PERIOD_M15", currency="USD",
                deposit=10000, leverage=100, model="every_tick_generated",
                execution_mode="no_delay", risk_pct=0.5, daily_loss_pct=2,
                max_lots=0.1, stop_atr=2, reward_ratio=2, ticks=10000,
                first_tick_server_time=w["from"], last_tick_server_time=w["to"],
                net_profit=-100 if enabled else 0, max_equity_drawdown_pct=2 if enabled else 0,
                expectancy=-10 if enabled else 0, trades=10 if enabled else 0,
                deals=20 if enabled else 0, profit_factor=0.8 if enabled else None,
            ))
        summaries[w["id"]] = rows
    return summaries


class EvaluationTests(unittest.TestCase):
    def test_valid_plan(self):
        validate_plan(PLAN)

    def test_complete_negative_results_are_valid(self):
        rows = collect(PLAN, fixture(), COMMIT)
        self.assertEqual(len(rows), 12)
        self.assertEqual(rows[1]["return_pct"], -1)
        self.assertIn("CI success", markdown(rows))

    def test_overlapping_windows(self):
        plan = copy.deepcopy(PLAN)
        plan["windows"][1]["from"] = plan["windows"][0]["from"]
        with self.assertRaisesRegex(ValueError, "Overlapping"):
            validate_plan(plan)

    def test_changed_candidate(self):
        plan = copy.deepcopy(PLAN)
        plan["scenarios"][2]["fast"] = 10
        with self.assertRaisesRegex(ValueError, "frozen"):
            validate_plan(plan)

    def test_missing_window(self):
        rows = fixture()
        del rows["holdout-02"]
        with self.assertRaisesRegex(ValueError, "window"):
            collect(PLAN, rows, COMMIT)

    def test_duplicate_run(self):
        rows = fixture()
        rows["holdout-01"][0]["run_id"] = rows["development"][0]["run_id"]
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            collect(PLAN, rows, COMMIT)

    def test_mismatched_history(self):
        rows = fixture()
        rows["holdout-01"][1]["ticks"] += 1
        with self.assertRaisesRegex(ValueError, "History"):
            collect(PLAN, rows, COMMIT)

    def test_mismatched_commit(self):
        rows = fixture()
        rows["holdout-02"][0]["source_commit"] = "old"
        with self.assertRaisesRegex(ValueError, "scenario evidence"):
            collect(PLAN, rows, COMMIT)

    def test_changed_environment(self):
        rows = fixture()
        rows["holdout-02"][0]["symbol"] = "EURUSD"
        with self.assertRaisesRegex(ValueError, "Environment"):
            collect(PLAN, rows, COMMIT)

    def test_control_trade_rejected(self):
        rows = fixture()
        rows["development"][0]["trades"] = 1
        with self.assertRaisesRegex(ValueError, "Control"):
            collect(PLAN, rows, COMMIT)

    def test_nonfinite_metric_rejected(self):
        rows = fixture()
        rows["holdout-01"][1]["net_profit"] = float("nan")
        with self.assertRaisesRegex(ValueError, "Nonfinite"):
            collect(PLAN, rows, COMMIT)


if __name__ == "__main__":
    unittest.main()
