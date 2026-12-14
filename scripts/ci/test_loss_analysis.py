import copy
import unittest

import loss_analysis as loss


def fixture():
    row = dict(run_id="native-fixture", window="wf-forward-01",
               model="every_tick_generated", scenario="baseline",
               fast_ema=9, slow_ema=21, symbol="XAUUSD_o", trades=1, net_profit=-40.3)
    entry = dict(ticket="2", position="2", symbol="XAUUSD_o",
                 type="DEAL_TYPE_BUY", entry="DEAL_ENTRY_IN", reason="DEAL_REASON_EXPERT",
                 time_msc="1748822400000", volume="0.03", price="3300.22",
                 profit="0", commission="-0.15", swap="0", fee="0")
    exit = dict(entry, ticket="3", type="DEAL_TYPE_SELL", entry="DEAL_ENTRY_OUT",
                reason="DEAL_REASON_SL", time_msc="1748826000000", price="3286.88",
                profit="-40.02", commission="-0.13")
    fill = dict(deal="2", side="buy", bid="3300", ask="3300.22",
                requested="3300.22", point="0.01")
    return row, [entry, exit], [fill]


class LossDiagnosisTests(unittest.TestCase):
    def test_pair_reconstruction_signed_costs(self):
        rows = loss.positions(*fixture())
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["net_usd"], -40.3)
        self.assertEqual(rows[0]["commission_usd"], -0.28)
        self.assertEqual(rows[0]["holding_hours"], 1)
        self.assertEqual(rows[0]["holding_bucket"], "1-4h")
        self.assertEqual(rows[0]["entry_spread_price"], 0.22)
        self.assertEqual(rows[0]["entry_slippage_points"], 0)
        self.assertEqual(rows[0]["side"], "buy")

    def test_sell_adverse_entry_slippage(self):
        row, deals, fills = fixture()
        deals[0].update(type="DEAL_TYPE_SELL", price="3299.99")
        deals[1]["type"] = "DEAL_TYPE_BUY"
        fills[0].update(side="sell", requested="3300")
        result = loss.positions(row, deals, fills)[0]
        self.assertEqual(result["side"], "sell")
        self.assertEqual(result["entry_slippage_points"], 1)

    def test_partial_or_missing_exit_rejected(self):
        row, deals, fills = fixture()
        for d in (deals[:1], deals+[dict(deals[1], ticket="4")]):
            with self.assertRaisesRegex(ValueError, "Unsupported partial"):
                loss.positions(row, d, fills)

    def test_volume_and_side_mismatch(self):
        for changes in ({"volume":"0.02"}, {"type":"DEAL_TYPE_BUY"}, {"symbol":"OTHER"}):
            row, deals, fills = fixture()
            deals[1].update(changes)
            with self.assertRaisesRegex(ValueError, "symbol, side or volume"):
                loss.positions(row, deals, fills)

    def test_missing_and_duplicate_fill(self):
        row, deals, fills = fixture()
        with self.assertRaisesRegex(ValueError, "Missing or repeated"):
            loss.positions(row, deals, [])
        with self.assertRaisesRegex(ValueError, "Duplicate entry fill"):
            loss.positions(row, deals, fills+fills)

    def test_net_mismatch_rejected(self):
        row, deals, fills = fixture()
        row["net_profit"] = -30
        with self.assertRaisesRegex(ValueError, "Position net profit mismatch"):
            loss.positions(row, deals, fills)

    def test_unknown_cashflow_rejected(self):
        row, deals, fills = fixture()
        deals.append(dict(deals[0], type="DEAL_TYPE_COMMISSION", ticket="4"))
        with self.assertRaisesRegex(ValueError, "Non-position cash flows"):
            loss.positions(row, deals, fills)

    def test_invalid_chronology(self):
        row, deals, fills = fixture()
        deals[1]["time_msc"] = "1"
        with self.assertRaisesRegex(ValueError, "chronology"):
            loss.positions(row, deals, fills)

    def test_zero_trade_control_and_undefined_profit_factor(self):
        row, _, _ = fixture()
        row.update(trades=0, net_profit=0)
        self.assertEqual(loss.positions(row, [], []), [])
        t = loss.totals([])
        self.assertEqual(t["trades"], 0)
        self.assertIsNone(t["profit_factor"])
        self.assertIsNone(t["win_rate_pct"])

    def test_totals_and_grouping(self):
        a = loss.positions(*fixture())[0]
        b = dict(a, side="sell", net_usd=80.6, price_profit_usd=80.88)
        t = loss.totals([a,b])
        self.assertEqual(t["wins"], 1)
        self.assertEqual(t["losses"], 1)
        self.assertEqual(t["net_usd"], 40.3)
        self.assertEqual(t["profit_factor"], 2)
        self.assertEqual(len(loss.groups([a,b], ["side"])), 2)

    def test_separate_models_and_strategy_cohorts(self):
        a = loss.positions(*fixture())[0]
        real = dict(a, window="gold-coverage", model="every_tick_real_requested")
        generated = dict(real, model="every_tick_generated")
        selected = dict(a, scenario="selected")
        data = loss.cohorts([a,real,generated,selected], True)
        self.assertEqual(len(data["baseline_descriptive_nonoverlapping"]), 2)
        self.assertEqual(len(data["selected_descriptive_nonoverlapping"]), 1)
        self.assertEqual(len(data["baseline_diagnostic_generated"]), 1)
        self.assertNotIn("baseline_descriptive_nonoverlapping", loss.cohorts([a,real], False))


if __name__ == "__main__":
    unittest.main()
