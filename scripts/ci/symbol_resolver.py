"""Deterministic, dependency-free policy for resolving a broker's FX symbol."""
import math
import re

SAFE_NAME = re.compile(r"[A-Za-z0-9._#-]{1,63}\Z")


def eligible(symbol, base, quote):
    # MT5: FOREX=0, CFD=3, CFDLEVERAGE=4, FOREX_NO_LEVERAGE=5.
    # Only the explicit XAU/USD pair may use the supported CFD modes.
    modes = (0, 3, 4, 5) if (base, quote) == ("XAU", "USD") else (0, 5)
    # SYMBOL_TRADE_MODE_FULL=4; exclude custom, close-only and disabled symbols.
    return (
        symbol.currency_base == base
        and symbol.currency_profit == quote
        and not symbol.custom
        and symbol.trade_calc_mode in modes
        and symbol.trade_mode == 4
        and math.isfinite(symbol.trade_contract_size)
        and symbol.trade_contract_size > 0
        and SAFE_NAME.fullmatch(symbol.name) is not None
    )


def resolve_symbol(symbols, base, quote, preferred=None):
    candidates = sorted(
        (s for s in symbols if eligible(s, base, quote)), key=lambda s: s.name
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
