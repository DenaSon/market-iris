"""CI-only, read-only MT5 catalog discovery. No trading API calls."""
import argparse
import json
import math
import sys
import time
from pathlib import Path
from symbol_resolver import eligible, resolve_symbol


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--terminal", required=True, type=Path)
    parser.add_argument("--login", required=True, type=int)
    parser.add_argument("--server", required=True)
    parser.add_argument("--reports", required=True, type=Path)
    parser.add_argument("--preferred", default=None)
    parser.add_argument("--canonical", choices=("EURUSD", "XAUUSD"), default="EURUSD")
    args = parser.parse_args()
    base, quote = args.canonical[:3], args.canonical[3:]
    import MetaTrader5 as mt5

    # Attach only to the already authenticated, isolated portable terminal.
    # Do not supply a password to the adapter or change the account.
    if not mt5.initialize(str(args.terminal), portable=True, timeout=30000):
        raise RuntimeError(f"MT5_IPC_INITIALIZE_FAILED code={mt5.last_error()[0]}")
    try:
        account = mt5.account_info()
        terminal = mt5.terminal_info()
        if (
            account is None or terminal is None or not terminal.connected
            or account.login != args.login or account.server != args.server
            or account.trade_mode != 0 or account.trade_allowed
            or Path(terminal.path).resolve() != args.terminal.parent.resolve()
            or Path(terminal.data_path).resolve() != args.terminal.parent.resolve()
        ):
            raise RuntimeError("SYMBOL_DISCOVERY_ACCOUNT_NOT_VERIFIED")
        if not terminal.commondata_path or not terminal.data_path:
            raise RuntimeError("SYMBOL_DISCOVERY_PATH_MISSING")
        symbols = None
        for _ in range(10):
            symbols = mt5.symbols_get()
            if symbols:
                break
            time.sleep(1)
        if not symbols:
            raise RuntimeError(f"SYMBOL_CATALOG_UNAVAILABLE code={mt5.last_error()[0]}")
        matches = [
            s for s in symbols if
            (s.currency_base == base and s.currency_profit == quote)
            or args.canonical in s.name.upper()
        ]
        # Evidence only; do not dump account details, paths other than the two
        # terminal data roots, or any broker credentials.
        catalog = {
            "server": args.server,
            "canonical": args.canonical,
            "total_symbols": len(symbols),
            "matches": [
                {"name": s.name, "base": s.currency_base, "quote": s.currency_profit,
                 "custom": s.custom, "trade_mode": s.trade_mode,
                 "calc_mode": s.trade_calc_mode, "contract_size": s.trade_contract_size,
                 "eligible": eligible(s, base, quote, server=args.server)}
                for s in sorted(matches, key=lambda s: s.name)
            ],
        }
        write_json(args.reports / "symbol-catalog.json", catalog)
        print(f"SYMBOL CATALOG total={len(symbols)} pair_matches={len(matches)}", flush=True)
        for candidate in catalog["matches"]:
            print("SYMBOL CANDIDATE " + json.dumps(candidate), flush=True)
        chosen = resolve_symbol(symbols, base, quote, args.preferred, server=args.server)
        if not mt5.symbol_select(chosen.name, True):
            raise RuntimeError(f"SYMBOL_SELECT_FAILED code={mt5.last_error()[0]}")
        confirmed = mt5.symbol_info(chosen.name)
        if confirmed is None or not confirmed.select or not eligible(confirmed, base, quote, server=args.server):
            raise RuntimeError("SYMBOL_SELECTION_NOT_CONFIRMED")
        account = mt5.account_info()
        terminal = mt5.terminal_info()
        if (
            account is None or terminal is None or not terminal.connected
            or account.login != args.login or account.server != args.server
            or account.trade_mode != 0 or account.trade_allowed
            or Path(terminal.data_path).resolve() != args.terminal.parent.resolve()
        ):
            raise RuntimeError("SYMBOL_DISCOVERY_SESSION_CHANGED")
        properties = {
            "point": confirmed.point, "digits": confirmed.digits,
            "tick_size": confirmed.trade_tick_size,
            "tick_value_profit": confirmed.trade_tick_value_profit,
            "tick_value_loss": confirmed.trade_tick_value_loss,
            "contract_size": confirmed.trade_contract_size,
            "volume_min": confirmed.volume_min, "volume_max": confirmed.volume_max,
            "volume_step": confirmed.volume_step, "calc_mode": confirmed.trade_calc_mode,
            "stops_level": confirmed.trade_stops_level, "filling_mode": confirmed.filling_mode,
            "execution_mode": confirmed.trade_exemode, "order_mode": confirmed.order_mode,
        }
        if any(not math.isfinite(value) for value in properties.values()):
            raise RuntimeError("NONFINITE_SYMBOL_PROPERTIES")
        if any(properties[key] <= 0 for key in ("point", "tick_size", "contract_size", "volume_min", "volume_max", "volume_step")):
            raise RuntimeError("INVALID_SYMBOL_PROPERTIES")
        write_json(args.reports / "symbol-resolution.json", {
            "schema": 1, "canonical": args.canonical, "symbol": chosen.name,
            "server": args.server, "common_path": terminal.commondata_path,
            "data_path": terminal.data_path, "properties": properties,
            "identity": {
                "currency_base": confirmed.currency_base,
                "currency_profit": confirmed.currency_profit,
                "custom": confirmed.custom, "trade_mode": confirmed.trade_mode,
            },
        })
        print(f"SYMBOL RESOLUTION PASS canonical={args.canonical} actual={chosen.name}", flush=True)
    finally:
        mt5.shutdown()


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError) as exc:
        print(str(exc), file=sys.stderr, flush=True)
        sys.exit(1)
