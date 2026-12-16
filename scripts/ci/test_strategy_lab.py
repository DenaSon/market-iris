import json
import tempfile
import unittest
from pathlib import Path

import strategy_lab as lab


def trade(net, dd=2):
    return dict(trades=2, net_usd=net, equity_drawdown_pct=dd)


def paths(counts=(30, 30, 30, 29)):
    months = {}
    for month, n in zip(lab.MONTHS, counts):
        row = dict(retained=n, detected=40, path_available=34,
                   mean_barrier_r=.1, mean_horizon_r=.05, mean_difference_r=.05)
        months[month] = dict(families=dict(ema=row))
    return dict(status="DESCRIPTIVE_COMPLETE", months_requested=list(lab.MONTHS),
                monthly=dict(M15=months), policy=dict(horizon_seconds=7200,
                minimum_retained_month=30, minimum_path_fraction=.85),
                pooled=dict(M15=dict(ema=dict(retained=sum(counts), mean_barrier_r=.1,
                                               mean_horizon_r=.05, mean_difference_r=.05))),
                decisions=dict(ema=dict(adequacy=dict(M15=min(counts) >= 30))))


def window(key):
    return {"id":key, "from":"2025.01.01", "to":"2025.01.31"}


def matrix(name):
    candidate = "adx25" if name == "adx" else "breakout20"
    cases = [dict(scenario=k, metrics=trade(v)) for k, v in
             (("baseline",-4), (candidate,-2), ("signal-only",0))]
    rows = [dict(window=window(f"{name}-eval-{i:02}"), cases=cases, model="generated")
            for i in range(1,4)]
    rows.append(dict(window=window(name+"-coverage"), model="real", cases=[]))
    decision = dict(checks=dict(positive_net=False), verdict="REJECT_ADVANCEMENT",
                    candidate_worst_drawdown_pct=2)
    if name == "adx":
        decision.update(candidate_net_usd=-6, baseline_net_usd=-12, candidate_trades=6)
    else:
        decision.update(candidate=dict(net_usd=-6, trades=6), baseline=dict(net_usd=-12))
    return dict(matrices=rows, decision=decision)


class StrategyLabTests(unittest.TestCase):
    def test_matched_only_and_no_promotion(self):
        for name in ("adx", "breakout"):
            row = lab.matched(name, matrix(name))
            self.assertEqual(row["candidate"]["net_usd"], -6)
            self.assertEqual(row["delta_usd"], 6)
            self.assertEqual(row["candidate"]["worst_equity_dd_pct"], 2)
            self.assertEqual(row["verdict"], "REJECT_ADVANCEMENT")

    def test_mixed_models_or_duplicate_windows(self):
        r = matrix("adx")
        r["matrices"][0]["model"] = "real"
        with self.assertRaises(ValueError):
            lab.matched("adx", r)
        r = matrix("adx")
        r["matrices"][1] = r["matrices"][0]
        with self.assertRaises(ValueError):
            lab.matched("adx", r)

    def test_exit_evidence_boundaries(self):
        p = paths()
        summary = lab.exit_screen(p)
        self.assertEqual(summary["verdict"], "INCONCLUSIVE")
        self.assertEqual(summary["months"]["2026-11"]["failed"], ["count"])
        p["monthly"]["M15"]["2026-10"]["families"]["ema"]["path_available"] = 33
        self.assertEqual(lab.exit_screen(p)["months"]["2026-10"]["failed"], ["availability"])
        self.assertEqual(lab.exit_screen(paths((30,)*4))["verdict"], "DESCRIPTIVE")

    def test_weighted_exit_check(self):
        p = paths((30, 30, 30, 10))
        p["monthly"]["M15"]["2026-11"]["families"]["ema"].update(mean_barrier_r=.2, mean_difference_r=.15)
        with self.assertRaises(ValueError):
            lab.exit_screen(p)
        p["pooled"]["M15"]["ema"].update(mean_barrier_r=.11, mean_difference_r=.06)
        self.assertAlmostEqual(lab.exit_screen(p)["delta_r"], .06)

    def test_block_bad_totals_and_nonfinite(self):
        for value in (float("nan"), -9):
            r = matrix("breakout")
            r["decision"]["candidate"]["net_usd"] = value
            with self.assertRaises(ValueError):
                lab.matched("breakout", r)

    def test_native_data_gap(self):
        self.assertEqual(lab.decision(dict(status="DATA_INADEQUATE",decision=None))["verdict"],
                         "INCONCLUSIVE")

    def test_full_bundle_no_raw_exports_or_cross_revision(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            def write(path, data, sha="a"*40):
                target = root/path
                target.parent.mkdir(parents=True, exist_ok=True)
                payload = dict(data, schema=1, source_commit=sha, private_marker="NO_EXPORT",
                               symbol="XAUUSD_o", actual_trades=False, observed_development_only=True)
                target.write_text(json.dumps(payload), encoding="utf-8")
            windows = [dict(window=window(k), baseline=trade(-4), selected=trade(-5))
                       for k in ("wf-forward-01", "wf-forward-02", "wf-final")]
            write("mql5-gold-research/gold-research.json", dict(generated_forward_and_final=windows,
                  sum_independent_selected_net_usd=-15, selected_generated_trades=6))
            for key in ("adx","breakout"):
                write(f"mql5-{key}-research/{key}-research.json", matrix(key))
            studies = [dict(window=f"pullback-eval-{i:02}", model="generated", primary=[{}])
                       for i in range(1,9)]
            d = dict(primary=dict(n=8), checks=dict(sample=False), verdict="INCONCLUSIVE")
            write("mql5-pullback-research/pullback-research.json", dict(decision=d,studies=studies))
            for key in ("tight-channel-direction", "trading-range-edge"):
                write(lab.AUDIT+key+".json", dict(decision=d))
            path = lab.AUDIT+"timeframe-comparison.json"
            with self.assertRaises(FileNotFoundError):
                lab.build(root, "a"*40)
            write(path, paths(), "b"*40)
            with self.assertRaisesRegex(ValueError, "Mixed evidence"):
                lab.build(root, "a"*40)
            write(path, paths())
            result = lab.build(root, "a"*40)
            self.assertEqual(len(result["input_sha256"]), 7)
            self.assertFalse(result["automatic_promotion"])
            self.assertNotIn("NO_EXPORT", json.dumps(result))
            self.assertIn("INCONCLUSIVE", lab.render(result))
