import unittest
from types import SimpleNamespace
from symbol_resolver import resolve_symbol


def symbol(name="EURUSD", **overrides):
    fields = dict(
        name=name, currency_base="EUR", currency_profit="USD", custom=False,
        trade_calc_mode=0, trade_mode=4, trade_contract_size=100000,
    )
    fields.update(overrides)
    return SimpleNamespace(**fields)


class SymbolResolverTests(unittest.TestCase):
    def resolve(self, *symbols, preferred=None):
        return resolve_symbol(symbols, "EUR", "USD", preferred).name

    def test_exact(self):
        self.assertEqual(self.resolve(symbol("EURUSD")), "EURUSD")

    def test_suffix(self):
        self.assertEqual(self.resolve(symbol("EURUSD.ecn")), "EURUSD.ecn")

    def test_prefix(self):
        self.assertEqual(self.resolve(symbol("fx_EURUSD")), "fx_EURUSD")

    def test_exact_over_suffix(self):
        self.assertEqual(self.resolve(symbol("EURUSD.ecn"), symbol()), "EURUSD")

    def test_ambiguous(self):
        with self.assertRaisesRegex(ValueError, "SYMBOL_AMBIGUOUS"):
            self.resolve(symbol("EURUSD.a"), symbol("EURUSD.b"))

    def test_explicit_override(self):
        self.assertEqual(self.resolve(symbol(), symbol("EURUSD.b"), preferred="EURUSD.b"), "EURUSD.b")

    def test_invalid_override(self):
        with self.assertRaisesRegex(ValueError, "SYMBOL_OVERRIDE_NOT_ELIGIBLE"):
            self.resolve(symbol(), preferred="EURUSD.b")

    def test_wrong_currency(self):
        with self.assertRaisesRegex(ValueError, "SYMBOL_NOT_FOUND"):
            self.resolve(symbol(currency_profit="JPY"))

    def test_reject_custom_disabled_and_cfd(self):
        with self.assertRaisesRegex(ValueError, "SYMBOL_NOT_FOUND"):
            self.resolve(symbol(custom=True), symbol(trade_mode=0), symbol(trade_calc_mode=1))

    def test_reject_unsafe_name(self):
        with self.assertRaisesRegex(ValueError, "SYMBOL_NOT_FOUND"):
            self.resolve(symbol("EURUSD\nLogin=123"))

    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError, "SYMBOL_CATALOG_DUPLICATE"):
            self.resolve(symbol(), symbol())

    def test_no_leverage_forex(self):
        self.assertEqual(self.resolve(symbol("EURUSD.n", trade_calc_mode=5)), "EURUSD.n")

    def test_empty(self):
        with self.assertRaisesRegex(ValueError, "SYMBOL_NOT_FOUND"):
            self.resolve()


if __name__ == "__main__":
    unittest.main()
