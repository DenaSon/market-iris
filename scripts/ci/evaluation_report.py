"""CI-only evaluation evidence validation and reporting; no strategy selection."""
import argparse
import csv
import json
import math
from datetime import datetime
from pathlib import Path


def load_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def date(value):
    return datetime.strptime(value, "%Y.%m.%d")


def validate_plan(plan):
    if plan["schema"] != 1:
        raise ValueError("Invalid evaluation plan schema")
    windows = plan["windows"]
    if [w["id"] for w in windows] != ["development", "holdout-01", "holdout-02", "recent-coverage"]:
        raise ValueError("Unexpected evaluation windows")
    if [w["role"] for w in windows] != ["development", "historical-holdout", "historical-holdout", "data-coverage-diagnostic"]:
        raise ValueError("Unexpected evaluation roles")
    previous_end = None
    for w in windows:
        start, end = date(w["from"]), date(w["to"])
        if start >= end or (previous_end is not None and start < previous_end):
            raise ValueError("Overlapping or invalid windows")
        previous_end = end
    cases = plan["scenarios"]
    if [(c["name"], c["execution"], c["fast"], c["slow"]) for c in cases] != [
        ("signal-only", 0, 9, 21), ("baseline", 1, 9, 21), ("comparison", 1, 12, 26)
    ]:
        raise ValueError("Unexpected frozen candidate set")


def collect(plan, summaries, expected_commit, model="every_tick_generated"):
    validate_plan(plan)
    if model not in {"every_tick_generated", "every_tick_real_requested"}:
        raise ValueError("Invalid tick model")
    if set(summaries) != {w["id"] for w in plan["windows"]}:
        raise ValueError("Missing or unexpected window results")
    results = []
    reference_environment = None
    seen_run_ids = set()
    for window in plan["windows"]:
        rows = summaries[window["id"]]
        if len(rows) != len(plan["scenarios"]):
            raise ValueError("Incomplete matrix")
        if [r["scenario"] for r in rows] != [c["name"] for c in plan["scenarios"]]:
            raise ValueError("Missing or unexpected scenario")
        history = None
        for row, case in zip(rows, plan["scenarios"]):
            if (row["source_commit"] != expected_commit
                or row["window"] != window["id"] or row["window_role"] != window["role"]
                or row["from_requested"] != window["from"]
                or row["to_requested_exclusive"] != window["to"]
                or row["fast_ema"] != case["fast"] or row["slow_ema"] != case["slow"]
                or row["execution_enabled"] is not bool(case["execution"])):
                raise ValueError("Mismatched scenario evidence")
            if row["run_id"] in seen_run_ids:
                raise ValueError("Duplicate run ID")
            seen_run_ids.add(row["run_id"])
            for key, value in {
                "canonical_symbol": "EURUSD", "timeframe": "PERIOD_M15",
                "currency": "USD", "deposit": 10000, "leverage": 100,
                "model": model, "execution_mode": "no_delay",
                "risk_pct": 0.5, "daily_loss_pct": 2, "max_lots": 0.1,
                "stop_atr": 2, "reward_ratio": 2,
            }.items():
                if row[key] != value:
                    raise ValueError(f"Unexpected common setting: {key}")
            env = tuple(row[k] for k in ("server", "symbol", "compiler_version"))
            if reference_environment is None:
                reference_environment = env
            if env != reference_environment:
                raise ValueError("Environment differs across windows")
            coverage = tuple(row[k] for k in ("ticks", "first_tick_server_time", "last_tick_server_time"))
            if history is None:
                history = coverage
            if coverage != history or row["ticks"] < 1000:
                raise ValueError("History differs within window")
            for key in ("net_profit", "max_equity_drawdown_pct", "expectancy"):
                if not math.isfinite(row[key]):
                    raise ValueError(f"Nonfinite statistic: {key}")
            if row["max_equity_drawdown_pct"] < 0:
                raise ValueError("Negative drawdown")
            if not case["execution"] and (row["trades"] != 0 or row["deals"] != 0 or abs(row["net_profit"]) > 1e-6):
                raise ValueError("Control unexpectedly traded")
            if case["execution"] and (row["trades"] < 1 or row["deals"] < 2):
                raise ValueError("Execution path not exercised")
            results.append({**row, "return_pct": 100 * row["net_profit"] / row["deposit"]})
    return results


def markdown(rows):
    lines = [
        "# MarketIris — MVP-02A historical evaluation", "",
        "Frozen EMA candidates; independent $10,000 simulated starting balances.",
        "Historical holdouts are predeclared, not proof of unseen or future performance.",
        "The recent-coverage window is a data-availability diagnostic, not another holdout or selection criterion.",
        "Generated ticks, no execution delay; no automated candidate selection.",
        "", "| Window | Scenario | Trades | Net USD | Return % | Equity drawdown % | Profit factor |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for row in rows:
        pf = "N/A" if row["profit_factor"] is None else f'{row["profit_factor"]:.2f}'
        lines.append(
            f'| {row["window"]} | {row["scenario"]} | {row["trades"]} | '
            f'{row["net_profit"]:.2f} | {row["return_pct"]:.2f} | '
            f'{row["max_equity_drawdown_pct"]:.2f} | {pf} |'
        )
    lines += ["", "Do not sum drawdowns or treat independent windows as a continuous equity curve.",
              "Costs, real-tick quality, forward-demo and operational readiness require further validation.",
              "CI success indicates complete valid evidence, not profitability."]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--reports", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    plan = load_json(args.plan)
    summaries = {
        w["id"]: load_json(
            args.reports / ("backtests" if w["id"] == "development" else "evaluation/" + w["id"])
            / "summary.json"
        ) for w in plan["windows"]
    }
    rows = collect(plan, summaries, args.commit)
    output = args.reports / "evaluation"
    output.mkdir(parents=True, exist_ok=True)
    (output / "evaluation.json").write_text(json.dumps({
        "schema": 1, "source_commit": args.commit, "plan": plan,
        "selection_performed": False, "profitability_gate": False, "results": rows
    }, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    with (output / "evaluation.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (output / "evaluation.md").write_text(markdown(rows), encoding="utf-8")
    print(f"EVALUATION PASS windows={len(plan['windows'])} runs={len(rows)}")


if __name__ == "__main__":
    main()
