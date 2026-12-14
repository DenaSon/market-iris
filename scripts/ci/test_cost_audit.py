import copy
import unittest
from cost_audit import audit_execution, history_evidence, actual_real_evidence, require_recent_coverage


def deal(ticket, kind, entry="", price="0", profit="0", commission="0", swap="0", fee="0"):
    return dict(ticket=str(ticket), type=kind, entry=entry, symbol="EURUSD_o",
                price=price, volume="0.1" if kind in {"DEAL_TYPE_BUY", "DEAL_TYPE_SELL"} else "0",
                profit=profit, commission=commission, swap=swap, fee=fee)


def fixture():
    row = dict(run_id="r", deposit=10000, net_profit=7.5, deals=2, execution_enabled=True,
               symbol="EURUSD_o", ticks=1000, model="every_tick_real_requested",
               from_requested="2025.01.06", to_requested_exclusive="2025.02.01")
    deals = [
        deal(1, "DEAL_TYPE_BALANCE", profit="10000"),
        deal(2, "DEAL_TYPE_BUY", "DEAL_ENTRY_IN", "1.10012", commission="-0.5", fee="-0.1"),
        deal(3, "DEAL_TYPE_SELL", "DEAL_ENTRY_OUT", "1.10112", profit="10", swap="-1.4"),
        deal(4, "DEAL_TYPE_COMMISSION", profit="-0.5"),
    ]
    fills = [dict(deal="2", side="buy", requested="1.10010", bid="1.10000", ask="1.10010", point="0.00001")]
    quotes = dict(run_id="r", spread_samples="990", invalid_quotes="10",
                  spread_sum_points="9900", spread_max_points="20", fill_count="1")
    return row, deals, fills, quotes


HTML = "<table><tr><td>History Quality:</td><td>100%</td></tr><tr><td>Bars:</td><td>96</td><td>Ticks:</td><td>1000</td></tr></table>"
JOURNAL = "Tester\tEURUSD_o,M15 (Demo): generating based on real ticks\nTicks\tEURUSD_o: real ticks begin from 2025.01.01 00:00:00"


class CostAuditTests(unittest.TestCase):
    def test_signed_cost_reconciliation(self):
        r = audit_execution(*fixture())
        self.assertEqual(r["net_reconciled_usd"], 7.5)
        self.assertEqual(r["commission_usd"], -1.0)
        self.assertEqual(r["fee_usd"], -0.1)
        self.assertEqual(r["swap_usd"], -1.4)
        self.assertEqual(r["mean_entry_slippage_points_signed"], 2)
        self.assertEqual(r["mean_tick_spread_points"], 10)

    def test_sell_slippage_sign(self):
        row, deals, fills, quotes = fixture()
        deals[1].update(type="DEAL_TYPE_SELL", price="1.09998")
        deals[2].update(type="DEAL_TYPE_BUY")
        fills[0].update(side="sell", requested="1.10000")
        self.assertEqual(audit_execution(row, deals, fills, quotes)["mean_entry_slippage_points_signed"], 2)

    def test_negative_slippage_is_favorable(self):
        row, deals, fills, quotes = fixture()
        deals[1]["price"] = "1.10009"
        self.assertEqual(audit_execution(row, deals, fills, quotes)["mean_entry_slippage_points_signed"], -1)

    def test_control_no_fills(self):
        row, deals, fills, quotes = fixture()
        row.update(net_profit=0, deals=0, execution_enabled=False)
        quotes["fill_count"] = "0"
        r = audit_execution(row, deals[:1], [], quotes)
        self.assertIsNone(r["mean_entry_slippage_points_signed"])
        self.assertEqual(r["net_reconciled_usd"], 0)

    def test_balance_not_counted_as_profit(self):
        row, deals, fills, quotes = fixture()
        self.assertEqual(audit_execution(row, deals[1:], fills, quotes)["net_reconciled_usd"], 7.5)

    def test_unexpected_cash_operation(self):
        row, deals, fills, quotes = fixture()
        deals.append(deal(5, "DEAL_TYPE_BALANCE", profit="500"))
        with self.assertRaisesRegex(ValueError, "balance operation"):
            audit_execution(row, deals, fills, quotes)

    def test_missing_fee_rejected(self):
        row, deals, fills, quotes = fixture()
        deals[1]["fee"] = "0"
        with self.assertRaisesRegex(ValueError, "Native net profit"):
            audit_execution(row, deals, fills, quotes)

    def test_missing_entry_rejected(self):
        row, deals, fills, quotes = fixture()
        with self.assertRaisesRegex(ValueError, "Incomplete entry"):
            audit_execution(row, deals, [], quotes)

    def test_duplicate_deal_rejected(self):
        row, deals, fills, quotes = fixture()
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            audit_execution(row, deals + [deals[1]], fills, quotes)

    def test_missing_quotes_rejected(self):
        row, deals, fills, quotes = fixture()
        quotes["invalid_quotes"] = "0"
        with self.assertRaisesRegex(ValueError, "quote sampling"):
            audit_execution(row, deals, fills, quotes)

    def test_real_mode_not_full_coverage(self):
        row = fixture()[0]
        r = history_evidence(HTML, JOURNAL, row)
        self.assertTrue(r["real_tick_mode_confirmed"])
        self.assertIsNone(r["real_tick_fraction"])
        self.assertEqual(r["real_tick_coverage"], "availability_indicated_not_full_coverage_proven")

    def test_late_ticks_and_fallback_warning(self):
        row = fixture()[0]
        r = history_evidence(HTML, JOURNAL.replace("2025.01.01", "2025.01.15") + "\nEURUSD_o: real ticks absent for 4 minute bars", row)
        self.assertEqual(r["real_tick_coverage"], "partial_or_warnings")

    def test_reject_missing_real_mode(self):
        with self.assertRaisesRegex(ValueError, "mode not confirmed"):
            history_evidence(HTML, "", fixture()[0])

    def test_reject_no_real_history(self):
        with self.assertRaisesRegex(ValueError, "No native evidence"):
            history_evidence(HTML, JOURNAL.replace("2025.01.01", "2025.03.01"), fixture()[0])

    def test_reject_zero_real_ticks(self):
        with self.assertRaisesRegex(ValueError, "No real ticks"):
            history_evidence(HTML.replace("100%", "0% real ticks"), JOURNAL, fixture()[0])

    def test_hundred_percent_label_not_zero(self):
        r = history_evidence(HTML.replace("100%", "100% real ticks"), JOURNAL, fixture()[0])
        self.assertEqual(r["history_quality_pct"], 100)
        self.assertIsNone(r["real_tick_fraction"])

    def test_report_tick_count_mismatch(self):
        with self.assertRaisesRegex(ValueError, "tick count mismatch"):
            history_evidence(HTML.replace("1000", "999"), JOURNAL, fixture()[0])

    def test_generated_mode(self):
        row = copy.deepcopy(fixture()[0])
        row["model"] = "every_tick_generated"
        self.assertEqual(history_evidence(HTML, "", row)["real_tick_coverage"], "generated_ticks")

    def test_explicit_full_fallback_is_not_real_comparison(self):
        row = fixture()[0]
        journal = (
            "Tester\tEURUSD_o,M15 (Demo): generating based on real ticks\n"
            "Ticks\tEURUSD_o : 2025.01.06 00:00 - 2025.02.01 00:00  no real ticks, every tick generation used"
        )
        result = history_evidence(HTML.replace("100%", "0% real ticks"), journal, row)
        self.assertEqual(result["real_tick_coverage"], "generated_fallback_no_real_ticks")
        self.assertFalse(actual_real_evidence(row, {**row, **result}))

    def test_full_fallback_conflicting_positive_report_rejected(self):
        journal = JOURNAL + "\nEURUSD_o : 2025.01.06 00:00 - 2025.02.01 00:00 no real ticks, every tick generation used"
        with self.assertRaisesRegex(ValueError, "Contradictory"):
            history_evidence(HTML.replace("100%", "50% real ticks"), journal, fixture()[0])

    def test_other_symbol_fallback_not_accepted(self):
        journal = "Tester\tEURUSD_o,M15 (Demo): generating based on real ticks\nGBPUSD : 2025.01.06 00:00 - 2025.02.01 00:00 no real ticks, every tick generation used"
        with self.assertRaisesRegex(ValueError, "No native evidence"):
            history_evidence(HTML, journal, fixture()[0])

    def test_documented_ticks_data_begins_supported(self):
        row = fixture()[0]
        evidence = history_evidence(HTML, JOURNAL.replace("real ticks begin from", "ticks data begins from"), row)
        self.assertEqual(evidence["real_ticks_begin_date"], "2025.01.01")

    def test_same_tick_count_and_start_date_not_sufficient(self):
        row = fixture()[0]
        result = history_evidence(HTML, JOURNAL, row)
        self.assertFalse(actual_real_evidence(row, {**row, **result}))
        self.assertTrue(actual_real_evidence({**row, "ticks": 999}, {**row, **result}))

    def test_explicit_positive_native_label_is_evidence(self):
        row = fixture()[0]
        result = history_evidence(HTML.replace("100%", "95% real ticks"), JOURNAL, row)
        self.assertTrue(actual_real_evidence(row, {**row, **result}))

    def test_recent_gate_requires_all_three_verified_scenarios(self):
        rows = [dict(window="recent-coverage", scenario=s, actual_real_tick_evidence=True)
                for s in ("signal-only", "baseline", "comparison")]
        self.assertTrue(require_recent_coverage(rows))
        self.assertFalse(require_recent_coverage(rows[:2]))
        rows[0]["actual_real_tick_evidence"] = False
        self.assertFalse(require_recent_coverage(rows))


if __name__ == "__main__":
    unittest.main()
