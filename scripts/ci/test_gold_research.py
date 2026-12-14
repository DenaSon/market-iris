import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import gold_research as gold
import walkforward as wf
from evaluation_report import load_json
from test_walkforward import rows_for

COMMIT = "gold-fixture"
PLAN = gold.research_plan()
INSTRUMENT = dict(schema=1, canonical="XAUUSD", symbol="XAUUSD_o",
                  server="LiteFinance-MT5-Demo", properties={"point": 0.01})


def fixture(spec):
    rows = rows_for(spec)
    real = spec["tick_model"] == "real"
    for r in rows:
        active = r["execution_enabled"]
        r.update(canonical_symbol="XAUUSD", symbol=INSTRUMENT["symbol"],
                 server=INSTRUMENT["server"], source_commit=COMMIT,
                 spread_points=spec["spread_points"], deviation_points=spec["deviation_points"],
                 model="every_tick_real_requested" if real else "every_tick_generated",
                 run_id=r["run_id"] + "-" + spec["tick_model"],
                 ticks=11000 if real else 10000,
                 profit_factor=1.5 if active else None, win_rate_pct=60 if active else None)
    return rows


def fake_audit(directory, row):
    real = row["model"] == "every_tick_real_requested"
    return dict(**row, commission_usd=-1 if row["trades"] else 0, swap_usd=0, fee_usd=0,
                real_tick_mode_confirmed=real, reported_real_tick_pct=10 if real else None,
                real_ticks_begin_date="2026.11.02" if real else None,
                real_tick_coverage="partial_or_warnings" if real else "generated_ticks")


class GoldResearchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        wf.write_json(self.root / "symbols" / "XAUUSD" / "symbol-resolution.json", INSTRUMENT)
        self.train = gold.training_specs(PLAN, INSTRUMENT)

    def save(self, spec, rows=None):
        wf.write_json(gold.run_dir(self.root, spec) / "summary.json",
                      fixture(spec) if rows is None else rows)

    def prepare_training(self):
        gold.prepare(self.root, PLAN, INSTRUMENT)
        for spec in self.train:
            self.save(spec)

    def finish_locked(self):
        gold.freeze(self.root, PLAN, INSTRUMENT, COMMIT)
        lock = load_json(self.root / "selection-lock.json")
        for spec in lock["evaluation_specs"] + lock["coverage_specs"]:
            self.save(spec)
        return lock

    def test_fixed_dates_exclude_previous_gold_comparison(self):
        self.assertEqual(len(gold.FROZEN_DATES), 5)
        self.assertEqual(PLAN["folds"][0]["train"]["from"], "2025.04.07")
        self.assertEqual(gold.COVERAGE["to"], "2026.11.28")

    def test_training_uses_actual_point_and_symbol(self):
        self.assertEqual(len(self.train), 2)
        for spec in self.train:
            self.assertEqual(len(spec["scenarios"]), 5)
            self.assertEqual((spec["canonical"], spec["symbol"]), ("XAUUSD", "XAUUSD_o"))
            self.assertEqual((spec["spread_points"], spec["deviation_points"]), (50, 10))

    def test_prepare_requires_fresh_output(self):
        gold.prepare(self.root, PLAN, INSTRUMENT)
        with self.assertRaisesRegex(ValueError, "fresh"):
            gold.prepare(self.root, PLAN, INSTRUMENT)

    def test_changed_training_spec_rejected(self):
        self.prepare_training()
        changed = copy.deepcopy(self.train[0])
        changed["spread_points"] += 1
        wf.write_json(self.root / "training-specs" / gold.filename(changed), changed)
        with self.assertRaisesRegex(ValueError, "differs"):
            gold.training_evidence(PLAN, self.root, INSTRUMENT, COMMIT)

    def test_no_trade_training_is_valid_but_ineligible(self):
        spec = self.train[0]
        rows = fixture(spec)
        rows[1].update(trades=0, deals=0, net_profit=0, expectancy=0)
        self.save(spec, rows)
        with patch("walkforward.audit_case", side_effect=fake_audit):
            validated = gold.load_matrix(self.root, spec, INSTRUMENT, COMMIT)
        self.assertEqual(validated[1]["trades"], 0)
        self.assertFalse(wf.eligible(validated[1], PLAN["eligibility"]))

    def test_wrong_symbol_or_spread_rejected(self):
        spec = self.train[0]
        for key, value in (("canonical_symbol", "EURUSD"), ("symbol", "OTHER"), ("spread_points", 99)):
            rows = fixture(spec)
            rows[1][key] = value
            self.save(spec, rows)
            with self.subTest(key=key):
                # The valid control row is audited before the altered row is
                # checked. Supply synthetic evidence only in this unit test.
                with patch("walkforward.audit_case", side_effect=fake_audit) as audit:
                    with self.assertRaisesRegex(ValueError, "evidence mismatch"):
                        gold.load_matrix(self.root, spec, INSTRUMENT, COMMIT)
                    audit.assert_called_once()
                    self.assertEqual(audit.call_args.args[1]["scenario"], "signal-only")

    def test_missing_native_audit_still_fails_closed(self):
        spec = self.train[0]
        self.save(spec)
        # No mock here: summaries alone must never pass the real audit.
        with self.assertRaises(FileNotFoundError) as error:
            gold.load_matrix(self.root, spec, INSTRUMENT, COMMIT)
        self.assertEqual(Path(error.exception.filename).name, "audit-deals.csv")

    def test_lock_does_not_read_forward_data(self):
        training = [fixture(s) for s in self.train]
        lock = gold.locked_selection(PLAN, training, COMMIT, {"summary": "hash"}, INSTRUMENT)
        self.assertEqual(len(lock["evaluation_specs"]), 3)
        self.assertEqual(len(lock["coverage_specs"]), 2)
        self.assertEqual(lock["decisions"][-1]["chosen"], "ema-15-35")
        self.assertEqual(lock["coverage_specs"][0]["scenarios"][2]["fast"], 15)
        self.assertEqual(sum(len(s["scenarios"]) for s in self.train + lock["evaluation_specs"] + lock["coverage_specs"]), 25)

    def test_no_eligible_candidate_is_signal_only(self):
        training = [fixture(s) for s in self.train]
        for rows in training:
            for r in rows[1:]:
                r["net_profit"] = -100
        lock = gold.locked_selection(PLAN, training, COMMIT, {}, INSTRUMENT)
        self.assertTrue(all(d["chosen"] is None for d in lock["decisions"]))
        self.assertTrue(all(s["scenarios"][2]["execution"] == 0
                            for s in lock["evaluation_specs"] + lock["coverage_specs"]))

    def test_premature_evaluation_blocked(self):
        self.prepare_training()
        self.save(gold.instrument_spec(wf.spec(PLAN["final"], [wf.CONTROL, wf.BASELINE, wf.BASELINE]), INSTRUMENT))
        with self.assertRaisesRegex(ValueError, "premature"):
            gold.freeze(self.root, PLAN, INSTRUMENT, COMMIT)

    def test_repeated_run_ids_and_environment_rejected(self):
        rows = fixture(self.train[0])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            gold.validate_combined([rows, rows])
        other = fixture(self.train[1])
        other[0]["compiler_version"] = "different"
        with self.assertRaisesRegex(ValueError, "environment"):
            gold.validate_combined([rows, other])

    @patch("walkforward.audit_case", side_effect=fake_audit)
    def test_complete_locked_report(self, _):
        self.prepare_training()
        self.finish_locked()
        gold.report(self.root, PLAN, INSTRUMENT, COMMIT)
        report = load_json(self.root / "gold-research.json")
        self.assertEqual(report["run_count"], 25)
        self.assertTrue(report["verified_real_replay_in_diagnostic"])
        self.assertEqual(report["selected_generated_trades"], 120)
        self.assertFalse(report["phase02_acceptance"])
        self.assertFalse(report["automatic_promotion"])
        self.assertFalse(report["full_real_tick_coverage_proven"])

    @patch("walkforward.audit_case", side_effect=fake_audit)
    def test_training_mutation_after_lock_rejected(self, _):
        self.prepare_training()
        self.finish_locked()
        rows = fixture(self.train[0])
        rows[1]["net_profit"] += 1
        self.save(self.train[0], rows)
        with self.assertRaisesRegex(ValueError, "lock or training evidence"):
            gold.report(self.root, PLAN, INSTRUMENT, COMMIT)

    def test_real_fallback_is_not_verified(self):
        self.prepare_training()
        def fallback(directory, row):
            result = fake_audit(directory, row)
            if result["real_tick_mode_confirmed"]:
                result.update(real_tick_coverage="generated_fallback_no_real_ticks", reported_real_tick_pct=0)
            return result
        with patch("walkforward.audit_case", side_effect=fallback):
            self.finish_locked()
            gold.report(self.root, PLAN, INSTRUMENT, COMMIT)
        report = load_json(self.root / "gold-research.json")
        self.assertFalse(report["verified_real_replay_in_diagnostic"])
        self.assertTrue(all(d["verified_net_difference_usd"] is None for d in report["coverage_diagnostic"]))


if __name__ == "__main__":
    unittest.main()
