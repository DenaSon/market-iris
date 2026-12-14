import copy
import unittest
from types import SimpleNamespace
from symbol_resolver import resolve_symbol
from symbol_comparison import COMMON, SCENARIOS, quote_limits, specs, validate_rows


def symbol(name="XAUUSD_o", **kwargs):
    values = dict(name=name, currency_base="XAU", currency_profit="USD", custom=False,
                  trade_calc_mode=3, trade_mode=4, trade_contract_size=100)
    values.update(kwargs)
    return SimpleNamespace(**values)


def fixture(canonical="XAUUSD", point=0.01):
    r = dict(schema=1, canonical=canonical, symbol=canonical + "_o",
             server="LiteFinance-MT5-Demo", properties={"point": point})
    spec = specs(canonical, r)[0]
    w = spec["windows"][0]
    rows = []
    for case in SCENARIOS:
        active = bool(case["execution"])
        rows.append(dict(**COMMON, scenario=case["name"], execution_enabled=active,
                         canonical_symbol=canonical, symbol=r["symbol"], server=r["server"],
                         source_commit="fixture", window=w["id"], window_role=w["role"],
                         from_requested=w["from"], to_requested_exclusive=w["to"],
                         model="every_tick_generated", fast_ema=case["fast"], slow_ema=case["slow"],
                         spread_points=spec["spread_points"], deviation_points=spec["deviation_points"],
                         run_id=case["name"], compiler_version="6411", ticks=10000,
                         first_tick_server_time="2025-01-06 00:01:00",
                         last_tick_server_time="2025-01-31 23:00:00",
                         net_profit=-5 if active else 0, max_equity_drawdown_pct=1 if active else 0,
                         expectancy=-0.5 if active else 0, trades=10 if active else 0,
                         deals=20 if active else 0, profit_factor=0.8 if active else None))
    return rows, spec, r


class InstrumentTests(unittest.TestCase):
    def test_gold_cfd_and_leveraged_cfd(self):
        for mode in (0, 3, 4, 5):
            self.assertEqual(resolve_symbol([symbol(trade_calc_mode=mode)], "XAU", "USD").name, "XAUUSD_o")

    def test_reject_future_index_wrong_currency_and_custom(self):
        for bad in (symbol(trade_calc_mode=1), symbol(trade_calc_mode=2),
                    symbol(currency_profit="EUR"), symbol(custom=True)):
            with self.assertRaisesRegex(ValueError, "SYMBOL_NOT_FOUND"):
                resolve_symbol([bad], "XAU", "USD")

    def test_eur_cfd_still_rejected(self):
        with self.assertRaisesRegex(ValueError, "SYMBOL_NOT_FOUND"):
            resolve_symbol([symbol("EURUSD", currency_base="EUR")], "EUR", "USD")

    def test_ambiguous_gold_not_guessed(self):
        with self.assertRaisesRegex(ValueError, "AMBIGUOUS"):
            resolve_symbol([symbol("GOLD_a"), symbol("GOLD_b")], "XAU", "USD")

    def test_quote_units_and_risk_cap(self):
        self.assertEqual(quote_limits("EURUSD", 0.00001), (30, 10))
        self.assertEqual(quote_limits("XAUUSD", 0.01), (50, 10))
        self.assertEqual(quote_limits("XAUUSD", 0.001), (100, 30))
        self.assertEqual(quote_limits("XAUUSD", 0.1), (5, 1))

    def test_invalid_point_rejected(self):
        for point in (0, -0.01, float("nan"), 1):
            with self.assertRaises(ValueError):
                quote_limits("XAUUSD", point)

    def test_frozen_plan_three_windows_per_instrument(self):
        _, _, r = fixture()
        cases = specs("XAUUSD", r)
        self.assertEqual(len(cases), 3)
        self.assertEqual([x["tick_model"] for x in cases], ["generated", "generated", "real"])
        self.assertEqual(sum(len(x["scenarios"]) for x in cases) * 2, 18)

    def test_valid_negative_returns(self):
        rows, spec, r = fixture()
        self.assertEqual(len(validate_rows(rows, spec, r, "fixture")), 3)

    def test_wrong_symbol_or_settings_rejected(self):
        for key, value in (("canonical_symbol", "EURUSD"), ("symbol", "OTHER"),
                           ("spread_points", 999), ("risk_pct", 1), ("source_commit", "old")):
            rows, spec, r = fixture()
            rows[1][key] = value
            with self.assertRaisesRegex(ValueError, "settings"):
                validate_rows(rows, spec, r, "fixture")

    def test_no_trade_is_recorded_not_fabricated(self):
        rows, spec, r = fixture()
        rows[1].update(trades=0, deals=0, net_profit=0, expectancy=0)
        self.assertEqual(validate_rows(rows, spec, r, "fixture")[1]["trades"], 0)
        rows[1]["net_profit"] = 1
        with self.assertRaisesRegex(ValueError, "Unexpected activity"):
            validate_rows(rows, spec, r, "fixture")

    def test_control_cannot_trade(self):
        rows, spec, r = fixture()
        rows[0].update(trades=1, deals=2)
        with self.assertRaisesRegex(ValueError, "Unexpected activity"):
            validate_rows(rows, spec, r, "fixture")

    def test_mismatched_history_rejected(self):
        rows, spec, r = fixture()
        rows[1]["ticks"] += 1
        with self.assertRaisesRegex(ValueError, "history or compiler"):
            validate_rows(rows, spec, r, "fixture")

    def test_missing_and_repeated_runs_rejected(self):
        rows, spec, r = fixture()
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            validate_rows(rows[:2], spec, r, "fixture")
        rows[1]["run_id"] = rows[0]["run_id"]
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            validate_rows(rows, spec, r, "fixture")


if __name__ == "__main__":
    unittest.main()
