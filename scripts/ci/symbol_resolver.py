"""Deterministic, dependency-free policy for resolving a broker's research instrument."""
import math
import re

SAFE_NAME = re.compile(r"[A-Za-z0-9._#-]{1,63}\Z")


# ENUM_SYMBOL_CALC_MODE values used by MT5.
FX_MODES = (0, 5)       # FOREX, FOREX_NO_LEVERAGE
GOLD_MODES = (0, 2, 4, 5)  # FOREX, CFD, CFDLEVERAGE, FOREX_NO_LEVERAGE


def eligible(symbol, base, quote, *, server=None):
    gold = (base, quote) == ("XAU", "USD")
    # Run 4 verified this exact alias on this exact demo server. Its broker
    # metadata declares USD/USD rather than XAU/USD. Do not generalize this
    # exception to other aliases, servers, calculation modes or contract sizes.
    litefinance_gold = (
        gold and server == "LiteFinance-MT5-Demo"
        and symbol.name == "XAUUSD_o"
        and symbol.currency_base == "USD"
        and symbol.currency_profit == "USD"
        and symbol.trade_calc_mode == 2
        and symbol.trade_contract_size == 100
    )
    return (
        ((symbol.currency_base == base and symbol.currency_profit == quote)
         or litefinance_gold)
        and not symbol.custom
        and symbol.trade_calc_mode in (GOLD_MODES if gold else FX_MODES)
        and symbol.trade_mode == 4
        and math.isfinite(symbol.trade_contract_size)
        and symbol.trade_contract_size > 0
        and SAFE_NAME.fullmatch(symbol.name) is not None
    )


def resolve_symbol(symbols, base, quote, preferred=None, *, server=None):
    candidates = sorted(
        (s for s in symbols if eligible(s, base, quote, server=server)), key=lambda s: s.name
    )
    if not candidates:
        raise ValueError("SYMBOL_NOT_FOUND")
    if len({s.name for s in candidates}) != len(candidates):
        raise ValueError("SYMBOL_CATALOG_DUPLICATE")
    if preferred:
        exact = [s for s in candidates if s.name == preferred]
        if len(exact) != 1:
            raise ValueError("SYMBOL_OVERRIDE_NOT_ELIGIBLE")
        return exact[0]
    exact = [s for s in candidates if s.name == base + quote]
    if len(exact) == 1:
        return exact[0]
    if len(candidates) == 1:
        return candidates[0]
    raise ValueError("SYMBOL_AMBIGUOUS: configure an exact verified SymbolOverride")
