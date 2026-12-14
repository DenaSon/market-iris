"""Read-only, post-hoc loss diagnosis from audited gold research artifacts."""
import argparse
import csv
from collections import defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import gold_research as gold
import walkforward as wf
from cost_audit import (DEAL_FIELDS, FILL_FIELDS, TRADE_TYPES, ZERO, close_enough,
                        csv_rows, integer, number)
from evaluation_report import load_json
from symbol_comparison import resolution


def positions(row, deals, fills):
    """Flat-only EA: one full entry and one full exit per position.
    Unsupported deal structures fail rather than silently misattribute P/L.
    The existing cost audit must be run before this reconstruction.
    """
    grouped = defaultdict(list)
    fill_map = {integer(f["deal"]): f for f in fills}
    if len(fill_map) != len(fills):
        raise ValueError("Duplicate entry fill")
    for deal in deals:
        if deal["type"] in TRADE_TYPES:
            pid = integer(deal["position"])
            if pid == 0:
                raise ValueError("Invalid position identifier")
            grouped[pid].append(deal)
        elif deal["type"] != "DEAL_TYPE_BALANCE":
            raise ValueError("Non-position cash flows cannot be attributed")
    if len(grouped) != integer(row["trades"]):
        raise ValueError("Position count differs from native completed trades")
    result = []
    used = set()
    for pid, ds in sorted(grouped.items()):
        entries = [d for d in ds if d["entry"] == "DEAL_ENTRY_IN"]
        exits = [d for d in ds if d["entry"] == "DEAL_ENTRY_OUT"]
        if len(ds) != 2 or len(entries) != 1 or len(exits) != 1:
            raise ValueError("Unsupported partial, reversed or close-by position")
        a, b = entries[0], exits[0]
        if (a["symbol"] != row["symbol"] or b["symbol"] != row["symbol"]
                or a["type"] == b["type"] or number(a["volume"]) != number(b["volume"])
                or number(a["volume"]) <= ZERO):
            raise ValueError("Position symbol, side or volume mismatch")
        start, end = integer(a["time_msc"]), integer(b["time_msc"])
        if start <= 0 or end < start:
            raise ValueError("Invalid position chronology")
        entry = integer(a["ticket"])
        if entry not in fill_map or entry in used:
            raise ValueError("Missing or repeated position entry fill")
        used.add(entry)
        f = fill_map[entry]
        side = "buy" if a["type"] == "DEAL_TYPE_BUY" else "sell"
        if f["side"] != side:
            raise ValueError("Position entry side mismatch")
        point = number(f["point"])
        spread = number(f["ask"]) - number(f["bid"])
        if point <= ZERO or spread < ZERO:
            raise ValueError("Invalid entry quote")
        price_profit = sum((number(d["profit"]) for d in ds), ZERO)
        costs = {k: sum((number(d[k]) for d in ds), ZERO)
                 for k in ("commission", "swap", "fee")}
        net = price_profit + sum(costs.values(), ZERO)
        # Native tester timestamps use the broker's simulated server clock.
        # UTC here decodes the numeric calendar representation, not a timezone conversion.
        clock = datetime.fromtimestamp(start / 1000, tz=timezone.utc)
        holding = Decimal(end - start) / Decimal(3600000)
        slip = (number(a["price"]) - number(f["requested"])) * (1 if side == "buy" else -1)
        result.append(dict(run_id=row["run_id"], window=row["window"], model=row["model"],
                           scenario=row["scenario"], ema=f'{row["fast_ema"]}/{row["slow_ema"]}',
                           position=pid, side=side, server_entry=clock.strftime("%Y-%m-%d %H:%M:%S"),
                           server_hour=clock.hour, entry_bucket=f"{clock.hour//6*6:02d}-{clock.hour//6*6+5:02d}",
                           holding_hours=float(holding),
                           holding_bucket=("0-1h" if holding < 1 else "1-4h" if holding < 4
                                           else "4-12h" if holding < 12 else "12h+"),
                           exit_reason=b["reason"], volume=float(number(a["volume"])),
                           entry_spread_price=float(spread), entry_slippage_points=float(slip / point),
                           price_profit_usd=float(price_profit), commission_usd=float(costs["commission"]),
                           swap_usd=float(costs["swap"]), fee_usd=float(costs["fee"]), net_usd=float(net)))
    if used != set(fill_map):
        raise ValueError("Unmatched entry fill")
    close_enough(sum((number(r["net_usd"]) for r in result), ZERO),
                 number(row["net_profit"]), "Position net profit")
    return result


def totals(rows):
    nets = [number(r["net_usd"]) for r in rows]
    wins = [n for n in nets if n > 0]
    losses = [n for n in nets if n < 0]
    net = sum(nets, ZERO)
    cost = sum((number(r[k]) for r in rows for k in ("commission_usd", "swap_usd", "fee_usd")), ZERO)
    return dict(trades=len(rows), wins=len(wins), losses=len(losses),
                breakeven=len(rows)-len(wins)-len(losses),
                win_rate_pct=round(100*len(wins)/len(rows), 4) if rows else None,
                net_usd=float(net), explicit_costs_usd=float(cost),
                price_profit_usd=float(sum((number(r["price_profit_usd"]) for r in rows), ZERO)),
                profit_factor=float(sum(wins, ZERO)/-sum(losses, ZERO)) if losses else None,
                expectancy_usd=float(net/len(rows)) if rows else None)


def groups(rows, keys):
    buckets = defaultdict(list)
    for r in rows:
        buckets[tuple(r[k] for k in keys)].append(r)
    return [dict(**dict(zip(keys, key)), **totals(buckets[key])) for key in sorted(buckets)]


def cohorts(rows, verified_real):
    # Keep training, forward/final, and coverage models separate. Never pool
    # baseline and selected or double count the same interval in two tick models.
    result = {}
    for case in ("baseline", "selected"):
        hist = [r for r in rows if r["scenario"] == case and r["window"] != "gold-coverage"
                and r["model"] == "every_tick_generated"]
        diagnostic = [r for r in rows if r["scenario"] == case and r["window"] == "gold-coverage"
                      and r["model"] == "every_tick_real_requested"]
        generated = [r for r in rows if r["scenario"] == case and r["window"] == "gold-coverage"
                     and r["model"] == "every_tick_generated"]
        result[case+"_historical_evaluation"] = hist
        result[case+"_diagnostic_generated"] = generated
        result[case+"_diagnostic_real_requested"] = diagnostic
        # A descriptive sum, not a continuous account, and not an independent
        # holdout after reviewing these results.
        if verified_real:
            result[case+"_descriptive_nonoverlapping"] = hist + diagnostic
    result["training"] = [r for r in rows if r["window"].startswith("wf-train-")]
    return result


def load_evidence(root, commit):
    instrument = resolution(root, gold.CANONICAL)
    plan = gold.research_plan()
    lock = load_json(root / "selection-lock.json")
    training, hashes = gold.training_evidence(plan, root, instrument, commit)
    if lock != gold.locked_selection(plan, training, commit, hashes, instrument):
        raise ValueError("Gold training lock differs")
    evaluation, coverage = lock["evaluation_specs"], lock["coverage_specs"]
    gold.require_specs(root / "evaluation-specs", evaluation)
    gold.require_specs(root / "coverage-specs", coverage)
    all_specs = gold.training_specs(plan, instrument) + evaluation + coverage
    if set((root / "runs").rglob("summary.json")) != {gold.run_dir(root, s)/"summary.json" for s in all_specs}:
        raise ValueError("Unexpected or incomplete native run directories")
    matrices = training + [gold.load_matrix(root, s, instrument, commit) for s in evaluation + coverage]
    native = gold.validate_combined(matrices)
    if len(native) != 25:
        raise ValueError("Expected 25 audited native runs")
    verified = all(gold.actual_real_evidence(g, r) for g, r in zip(*matrices[-2:]))
    rows = []
    for spec, matrix in zip(all_specs, matrices):
        for row in matrix:
            directory = gold.run_dir(root, spec) / row["scenario"]
            rows.extend(positions(row, csv_rows(directory/"audit-deals.csv", DEAL_FIELDS),
                                  csv_rows(directory/"audit-fills.csv", FILL_FIELDS)))
    return rows, verified


def report(root, out, commit):
    if out.resolve() == root.resolve() or out.resolve().is_relative_to(root.resolve()):
        raise ValueError("Use a separate output directory; native evidence is read-only")
    rows, verified = load_evidence(root, commit)
    out.mkdir(parents=True, exist_ok=True)
    data = {}
    for name, subset in cohorts(rows, verified).items():
        data[name] = dict(totals=totals(subset), by_window=groups(subset, ["window", "model", "ema"]),
                          by_side=groups(subset, ["side"]), by_window_side=groups(subset, ["window", "side"]),
                          by_entry_hour=groups(subset, ["entry_bucket"]),
                          by_holding=groups(subset, ["holding_bucket"]),
                          by_exit_reason=groups(subset, ["exit_reason"]))
    wf.write_json(out/"loss-analysis.json", dict(schema=1, source_commit=commit,
                  audited_native_runs=25, reconstructed_positions=len(rows), verified_real_diagnostic=verified,
                  independent_trade_sample=False, post_hoc=True, automatic_filter_selection=False,
                  cohorts=data))
    if not rows:
        raise ValueError("No positions available for diagnosis")
    with (out/"positions.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    lines = ["# Gold loss diagnosis", "", f"Source commit: {commit}.",
             f"25 audited runs, {len(rows)} reconstructed positions (overlapping strategies and models).",
             "Separate cohorts; no pooled independent sample or compounded equity.",
             "Entry hours are broker server time; holding time is known only after exit.",
             "Native log tails are insufficient for complete rejected-signal or market-regime counts.",
             "Spread and slippage are embedded in executed prices; never deduct them again.", "",
             "| Cohort | Trades | Wins | Losses | Net USD | Signed explicit costs USD |",
             "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for name, group in data.items():
        t = group["totals"]
        lines.append(f'| {name} | {t["trades"]} | {t["wins"]} | {t["losses"]} | {t["net_usd"]:.2f} | {t["explicit_costs_usd"]:.2f} |')
    for name in ("baseline_descriptive_nonoverlapping", "selected_descriptive_nonoverlapping"):
        if name not in data:
            continue
        lines += ["", f"## {name}"]
        for dimension in ("by_side", "by_window_side", "by_entry_hour", "by_holding", "by_exit_reason"):
            lines += ["", f"### {dimension}", "", "| Group | Trades | Wins | Net USD |",
                      "| --- | ---: | ---: | ---: |"]
            for item in data[name][dimension]:
                label = " / ".join(str(item[k]) for k in item if k not in totals([]))
                lines.append(f'| {label} | {item["trades"]} | {item["wins"]} | {item["net_usd"]:.2f} |')
    lines += ["", "Post-hoc observations generate hypotheses only. No risk, strategy or production changes.",
              "Retain the baseline and validate any proposed filter on new reserved intervals."]
    (out/"loss-analysis.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
    print(f"LOSS DIAGNOSIS PASS: 25 audited runs; {len(rows)} reconstructed positions")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reports", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--commit", required=True, help="Native source commit from the artifact, not the current branch")
    args = parser.parse_args()
    report(args.reports, args.out, args.commit)


if __name__ == "__main__":
    main()
