"""Frozen, small cross-instrument research matrix; no tuning or live orders."""
import argparse
import csv
import json
import math
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

from cost_audit import audit_case, actual_real_evidence
from evaluation_report import load_json
from symbol_resolver import SAFE_NAME, eligible

SYMBOLS = ("EURUSD", "XAUUSD")
SCENARIOS = [
    dict(name="signal-only", execution=0, fast=9, slow=21),
    dict(name="baseline", execution=1, fast=9, slow=21),
    dict(name="comparison", execution=1, fast=12, slow=26),
]
WINDOWS = (
    (dict(id="compare-historical", role="instrument-development-comparison", **{"from": "2025.01.06", "to": "2025.02.01"}), "generated"),
    (dict(id="compare-recent", role="instrument-data-coverage-diagnostic", **{"from": "2026.12.07", "to": "2026.12.12"}), "generated"),
    (dict(id="compare-recent", role="instrument-data-coverage-diagnostic", **{"from": "2026.12.07", "to": "2026.12.12"}), "real"),
)
# Quote-price guardrails are frozen research inputs, not optimized or equivalent
# spread burdens. Stay inside existing EA configuration limits (100/30 points).
LIMITS = {"EURUSD": ("0.00030", "0.00010"), "XAUUSD": ("0.50", "0.10")}
COMMON = dict(timeframe="PERIOD_M15", currency="USD", deposit=10000, leverage=100,
              execution_mode="no_delay", risk_pct=0.5, daily_loss_pct=2,
              max_lots=0.1, stop_atr=2, reward_ratio=2)


def quote_limits(canonical, point):
    p = Decimal(str(point))
    if not p.is_finite() or p <= 0:
        raise ValueError("Invalid point")
    spread, deviation = (Decimal(v) for v in LIMITS[canonical])
    s, d = min(100, int(spread / p)), min(30, int(deviation / p))
    if s < 1:
        raise ValueError("Price guardrail smaller than one broker point")
    return s, d


def resolution(root, canonical):
    r = load_json(root / "symbols" / canonical / "symbol-resolution.json")
    if (r["schema"] != 1 or r["canonical"] != canonical or
            not SAFE_NAME.fullmatch(r["symbol"]) or r["server"] != "LiteFinance-MT5-Demo"):
        raise ValueError("Mismatched symbol resolution")
    p = r["properties"]
    for key in ("point", "tick_size", "contract_size", "volume_min", "volume_max", "volume_step"):
        if not math.isfinite(p[key]) or p[key] <= 0:
            raise ValueError("Invalid contract property: " + key)
    if p["volume_max"] < p["volume_min"]:
        raise ValueError("Invalid volume range")
    # Revalidate the actual catalog identity with the same resolver policy.
    # The report must not silently accept a different contract or a stale alias.
    identity = r["identity"]
    instrument = SimpleNamespace(
        name=r["symbol"], currency_base=identity["currency_base"],
        currency_profit=identity["currency_profit"],
        custom=identity["custom"], trade_mode=identity["trade_mode"],
        trade_calc_mode=p["calc_mode"], trade_contract_size=p["contract_size"],
    )
    if not eligible(instrument, canonical[:3], canonical[3:], server=r["server"]):
        raise ValueError("Unexpected symbol identity or calculation mode")
    return r


def specs(canonical, r):
    point = r["properties"]["point"]
    spread, deviation = quote_limits(canonical, point)
    return [
        dict(schema=1, canonical=canonical, symbol=r["symbol"], tick_model=model,
             spread_points=spread, deviation_points=deviation,
             windows=[window], scenarios=SCENARIOS)
        for window, model in WINDOWS
    ]


def spec_name(spec):
    return spec["windows"][0]["id"] + "-" + spec["tick_model"] + ".json"


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def validate_rows(rows, spec, r, commit, directory=None):
    if len(rows) != 3 or [row["scenario"] for row in rows] != [c["name"] for c in SCENARIOS]:
        raise ValueError("Incomplete instrument matrix")
    w = spec["windows"][0]
    history = None
    compiler = None
    seen = set()
    result = []
    for row, case in zip(rows, SCENARIOS):
        model = "every_tick_generated" if spec["tick_model"] == "generated" else "every_tick_real_requested"
        expected = dict(**COMMON, canonical_symbol=spec["canonical"], symbol=spec["symbol"],
                        server=r["server"], source_commit=commit, window=w["id"], window_role=w["role"],
                        from_requested=w["from"], to_requested_exclusive=w["to"], model=model,
                        fast_ema=case["fast"], slow_ema=case["slow"],
                        spread_points=spec["spread_points"], deviation_points=spec["deviation_points"])
        if any(row[key] != value for key, value in expected.items()) or row["execution_enabled"] is not bool(case["execution"]):
            raise ValueError("Unexpected instrument settings or stale evidence")
        if row["run_id"] in seen:
            raise ValueError("Duplicate run ID")
        seen.add(row["run_id"])
        cov = tuple(row[k] for k in ("ticks", "first_tick_server_time", "last_tick_server_time"))
        if history is None:
            history = cov
            compiler = row["compiler_version"]
        if history != cov or compiler != row["compiler_version"] or cov[0] < 1000:
            raise ValueError("Inconsistent history or compiler within instrument")
        start, end = [datetime.strptime(w[k], "%Y.%m.%d") for k in ("from", "to")]
        first, last = [datetime.strptime(value, "%Y-%m-%d %H:%M:%S") for value in cov[1:]]
        if not (start <= first < last <= end and (first-start).total_seconds() <= 86400 and (end-last).total_seconds() <= 172800):
            raise ValueError("Incomplete history coverage")
        if not all(math.isfinite(row[k]) for k in ("net_profit", "max_equity_drawdown_pct", "expectancy")) or row["max_equity_drawdown_pct"] < 0:
            raise ValueError("Invalid statistics")
        if row["trades"] < 0 or row["deals"] < 0 or (row["trades"] > 0 and row["deals"] < 2):
            raise ValueError("Invalid trade counts")
        if (not case["execution"] or row["trades"] == 0) and (row["trades"] or row["deals"] or abs(row["net_profit"]) > 1e-6):
            raise ValueError("Unexpected activity without completed trades")
        if directory is not None:
            row = audit_case(directory / case["name"], row)
        result.append(row)
    return result


def summarize(root, commit):
    rows = []
    seen = set()
    compiler = None
    resolutions = {canonical: resolution(root, canonical) for canonical in SYMBOLS}
    if len({r["symbol"] for r in resolutions.values()}) != 2:
        raise ValueError("Resolved instruments are not distinct")
    for canonical, r in resolutions.items():
        p = r["properties"]
        for spec in specs(canonical, r):
            expected_path = root / "specs" / canonical / spec_name(spec)
            if load_json(expected_path) != spec:
                raise ValueError("Frozen comparison spec differs")
            w = spec["windows"][0]
            directory = root / "runs" / canonical / spec["tick_model"] / w["id"]
            for row in validate_rows(load_json(directory / "summary.json"), spec, r, commit, directory):
                if row["run_id"] in seen:
                    raise ValueError("Run ID repeated across instruments")
                seen.add(row["run_id"])
                if compiler is None:
                    compiler = row["compiler_version"]
                if row["compiler_version"] != compiler:
                    raise ValueError("Compiler differs across instruments")
                mean_spread_price = row["mean_tick_spread_points"] * p["point"]
                rows.append(dict(**row, return_pct=100 * row["net_profit"] / row["deposit"],
                                 point=p["point"], contract_size=p["contract_size"],
                                 volume_min=p["volume_min"], volume_step=p["volume_step"],
                                 spread_limit_quote_price=spec["spread_points"] * p["point"],
                                 deviation_limit_quote_price=spec["deviation_points"] * p["point"],
                                 mean_spread_quote_price=mean_spread_price,
                                 estimated_spread_usd_at_min_lot=mean_spread_price * p["contract_size"] * p["volume_min"]))
    if len(rows) != 18:
        raise ValueError("Expected 18 unique native runs")
    by_key = {(r["canonical_symbol"], r["window"], r["model"], r["scenario"]): r for r in rows}
    coverage = {}
    for canonical in SYMBOLS:
        coverage[canonical] = all(
            actual_real_evidence(by_key[canonical, "compare-recent", "every_tick_generated", c["name"]],
                                 by_key[canonical, "compare-recent", "every_tick_real_requested", c["name"]])
            for c in SCENARIOS
        )
    pairs = []
    for window, model in WINDOWS:
        model_name = "every_tick_generated" if model == "generated" else "every_tick_real_requested"
        for case in SCENARIOS[1:]:
            eur, gold = (by_key[s, window["id"], model_name, case["name"]] for s in SYMBOLS)
            valid = model == "generated" or all(coverage.values())
            exercised = eur["trades"] > 0 and gold["trades"] > 0
            pairs.append(dict(window=window["id"], model=model_name, scenario=case["name"],
                              eur_net_usd=eur["net_profit"], gold_net_usd=gold["net_profit"],
                              gold_minus_eur_usd=gold["net_profit"] - eur["net_profit"] if valid and exercised else None,
                              eur_trades=eur["trades"], gold_trades=gold["trades"],
                              eur_profit_factor=eur["profit_factor"], gold_profit_factor=gold["profit_factor"],
                              eur_drawdown_pct=eur["max_equity_drawdown_pct"], gold_drawdown_pct=gold["max_equity_drawdown_pct"],
                              real_comparison_verified=valid if model == "real" else None,
                              both_execution_paths_exercised=exercised))
    # No automatic winner. A no-trade result or missing real replay is a research blocker.
    ready = all(coverage.values()) and all(p["both_execution_paths_exercised"] for p in pairs)
    write_json(root / "comparison.json", dict(schema=1, source_commit=commit, runs=rows, pairs=pairs,
               recent_real_evidence=coverage, comparison_ready=ready, automatic_selection=False,
               full_real_tick_coverage_proven=False, profitable_strategy_proven=False,
               symbol_properties={s:r["properties"] for s,r in resolutions.items()}))
    for filename, records in (("runs.csv", rows), ("comparison.csv", pairs)):
        with (root / filename).open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=list(records[0]))
            writer.writeheader()
            writer.writerows(records)
    lines = ["# MVP-02E-00 — EUR/USD vs XAU/USD", "",
             "Matched dates and strategy settings; independent USD 10,000 deposits, 0.5% risk ceiling, no delay.",
             "Instrument-specific quote-price guardrails and native lot limits can produce different realized exposure.",
             "Generated history and the short recent diagnostic are not an independent profitability study.",
             "A missing delta means insufficient comparable execution/data evidence, not zero difference.", "",
             f"Recent verified real-mode evidence: EURUSD={coverage['EURUSD']}; XAUUSD={coverage['XAUUSD']}.",
             f"Comparison readiness: {'PASS' if ready else 'BLOCKED'}; no automatic winner.", "",
             "| Window | Model | EMA case | EUR net USD | XAU net USD | Delta USD | EUR trades | XAU trades | EUR DD % | XAU DD % |",
             "| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for p in pairs:
        delta = "N/A" if p["gold_minus_eur_usd"] is None else f'{p["gold_minus_eur_usd"]:.2f}'
        lines.append(f'| {p["window"]} | {p["model"]} | {p["scenario"]} | {p["eur_net_usd"]:.2f} | {p["gold_net_usd"]:.2f} | {delta} | {p["eur_trades"]} | {p["gold_trades"]} | {p["eur_drawdown_pct"]:.2f} | {p["gold_drawdown_pct"]:.2f} |')
    lines += ["", "| Symbol | Point | Contract size | Min lot | Step | Max spread (price) | Deviation (price) |",
              "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for s, r in resolutions.items():
        p = r["properties"]
        spread, dev = quote_limits(s, p["point"])
        lines.append(f'| {s} ({r["symbol"]}) | {p["point"]} | {p["contract_size"]} | {p["volume_min"]} | {p["volume_step"]} | {spread*p["point"]:.8g} | {dev*p["point"]:.8g} |')
    (root / "comparison.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("SYMBOL COMPARISON EVIDENCE PASS: 18 native runs; costs reconciled")
    if not ready:
        raise SystemExit("SYMBOL_COMPARISON_BLOCKED: insufficient actual real replay or completed trades; no instrument selected")
    print("SYMBOL COMPARISON PASS: both instruments exercised; verified recent real-mode evidence; owner review required")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stage", choices=("prepare", "report"))
    parser.add_argument("--reports", type=Path, required=True)
    parser.add_argument("--canonical", choices=SYMBOLS)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    if args.stage == "prepare":
        if not args.canonical:
            raise ValueError("Missing canonical symbol")
        r = resolution(args.reports, args.canonical)
        for spec in specs(args.canonical, r):
            write_json(args.reports / "specs" / args.canonical / spec_name(spec), spec)
    else:
        summarize(args.reports, args.commit)


if __name__ == "__main__":
    main()
