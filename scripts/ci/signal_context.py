"""Validate complete evaluated-bar telemetry; never select or enable a strategy."""
import argparse
import csv
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import gold_research as gold
import walkforward as wf
from cost_audit import FILL_FIELDS, csv_rows, integer, number
from evaluation_report import load_json
from symbol_comparison import resolution

BASE = ["run_id", "bar_time", "decision_time", "signal_id", "action", "signal_reason",
        "outcome", "outcome_reason", "deal", "quote_status", "bid", "ask",
        "fast_ema", "slow_ema", "signal_atr"]
FEATURES = ["bar", "open", "high", "low", "close", "ema20", "ema20_previous", "atr14",
            "adx14", "plus_di", "minus_di", "prior_high20", "prior_low20"]
PERIODS = {"m15": 900, "h1": 3600, "h4": 14400}
FIELDS = BASE + [f"{tf}_{field}" for tf in PERIODS for field in ["status", *FEATURES]]
COUNTS = ["run_id", "rows", "buy", "sell", "none", "pending_warnings"]
REASONS = {"BUY": "BULLISH_EMA_CROSS", "SELL": "BEARISH_EMA_CROSS", "NONE": "NO_EMA_CROSS"}


def feature(row, tf, asof, bar):
    status = row[tf + "_status"]
    raw = {k: row[tf + "_" + k] for k in FEATURES}
    if status == "UNAVAILABLE":
        if any(raw.values()) or tf == "m15":
            raise ValueError("Invalid missing context or missing M15 features")
        return False
    if status != "READY":
        raise ValueError("Unknown feature availability")
    timestamp = integer(raw.pop("bar"))
    if timestamp <= 0 or timestamp + PERIODS[tf] > asof or (tf == "m15" and timestamp != bar):
        raise ValueError("Unclosed, future or wrong feature bar")
    f = {k: number(v) for k, v in raw.items()}
    if not (0 < f["low"] <= f["open"] <= f["high"] and
            f["low"] <= f["close"] <= f["high"] and
            0 < f["prior_low20"] <= f["prior_high20"] and
            f["ema20"] > 0 and f["ema20_previous"] > 0 and f["atr14"] >= 0 and
            all(0 <= f[k] <= number("100.00000001") for k in ("adx14", "plus_di", "minus_di"))):
        raise ValueError("Invalid context feature values")
    return True


def validate(native, rows, counts, fills):
    if len(counts) != 1 or counts[0]["run_id"] != native["run_id"]:
        raise ValueError("Missing or stale native context counts")
    manifest = counts[0]
    if not rows or len(rows) != integer(manifest["rows"]):
        raise ValueError("Incomplete context rows")
    observed = Counter()
    outcomes = Counter()
    blocked = Counter()
    availability = Counter()
    joined = set()
    by_fill = {integer(f["deal"]): f for f in fills}
    if len(by_fill) != len(fills):
        raise ValueError("Duplicate fill ticket")
    first_tick, last_tick = [int(datetime.strptime(native[k], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).timestamp())
                             for k in ("first_tick_server_time", "last_tick_server_time")]
    previous = 0
    signature = []
    for r in rows:
        bar, asof = integer(r["bar_time"]), integer(r["decision_time"])
        if r["run_id"] != native["run_id"] or bar <= previous or bar + 900 > asof or not first_tick <= asof <= last_tick:
            raise ValueError("Stale, duplicate, unordered or forming signal bar")
        previous = bar
        expected_id = (f'{native["symbol"]}:PERIOD_M15:{bar}:ema-cross-v1:'
                       f'{native["fast_ema"]}:{native["slow_ema"]}:14')
        if r["signal_id"] != expected_id:
            raise ValueError("Signal identity mismatch")
        action, outcome, why = r["action"], r["outcome"], r["outcome_reason"]
        if action not in REASONS or r["signal_reason"] != REASONS[action]:
            raise ValueError("Signal action/reason mismatch")
        fast, slow, atr = [number(r[k]) for k in ("fast_ema", "slow_ema", "signal_atr")]
        # Rounded research serialization can make extremely close averages equal.
        if min(fast, slow) <= 0 or atr < 0 or (action == "BUY" and fast < slow) or (action == "SELL" and fast > slow):
            raise ValueError("Invalid signal indicators")
        observed[action] += 1
        outcomes[outcome] += 1
        ticket = integer(r["deal"])
        if action == "NONE":
            allowed = {"NO_SIGNAL"}
        elif not native["execution_enabled"]:
            allowed = {"SIGNAL_ONLY"}
        else:
            allowed = {"BLOCKED", "CONFIRMED", "UNRESOLVED"}
        if outcome not in allowed:
            raise ValueError("Unexpected or unfinished signal outcome")
        if outcome in {"BLOCKED", "UNRESOLVED"}:
            if not why:
                raise ValueError("Missing execution rejection reason")
            if outcome == "BLOCKED":
                blocked[why] += 1
        elif why:
            raise ValueError("Unexpected execution reason")
        if (outcome == "CONFIRMED" and not ticket) or (outcome not in {"CONFIRMED", "UNRESOLVED"} and ticket):
            raise ValueError("Invalid outcome deal reference")
        if ticket:
            if ticket not in by_fill or ticket in joined or by_fill[ticket]["side"] != action.lower():
                raise ValueError("Wrong or repeated signal/entry fill link")
            joined.add(ticket)
        if r["quote_status"] == "READY":
            bid, ask = number(r["bid"]), number(r["ask"])
            if bid <= 0 or ask < bid:
                raise ValueError("Invalid decision quote")
            availability["quote"] += 1
        elif r["quote_status"] != "UNAVAILABLE" or r["bid"] or r["ask"]:
            raise ValueError("Invalid missing quote")
        for tf in PERIODS:
            if feature(r, tf, asof, bar):
                availability[tf] += 1
        signature.append((bar, asof, action, r["signal_reason"], fast, slow, atr))
    if joined != set(by_fill):
        raise ValueError("Entry fill missing from signal context")
    if any(observed[k.upper()] != integer(manifest[k]) for k in ("buy", "sell", "none")):
        raise ValueError("Native signal counts differ")
    if not availability["h1"] or not availability["h4"]:
        raise ValueError("No usable higher-timeframe context in run")
    return dict(run_id=native["run_id"], window=native["window"], model=native["model"],
                scenario=native["scenario"], rows=len(rows), actions=dict(observed),
                outcomes=dict(outcomes), blocked_reasons=dict(blocked),
                entry_fills=len(joined), ready=dict(availability),
                pending_warnings=integer(manifest["pending_warnings"])), signature


def report(root, out, commit):
    instrument = resolution(root, gold.CANONICAL)
    plan = gold.research_plan()
    lock = load_json(root / "selection-lock.json")
    training, hashes = gold.training_evidence(plan, root, instrument, commit)
    if lock != gold.locked_selection(plan, training, commit, hashes, instrument):
        raise ValueError("Gold selection lock changed")
    evaluation, coverage = lock["evaluation_specs"], lock["coverage_specs"]
    gold.require_specs(root / "evaluation-specs", evaluation)
    gold.require_specs(root / "coverage-specs", coverage)
    all_specs = gold.training_specs(plan, instrument) + evaluation + coverage
    if set((root / "runs").rglob("summary.json")) != {gold.run_dir(root, s)/"summary.json" for s in all_specs}:
        raise ValueError("Incomplete or unexpected native matrices")
    matrices = training + [gold.load_matrix(root, s, instrument, commit) for s in evaluation + coverage]
    native = gold.validate_combined(matrices)
    if len(native) != 25:
        raise ValueError("Expected 25 native gold runs")
    records = []
    parity_pairs = 0
    for spec, matrix in zip(all_specs, matrices):
        signatures = {}
        for row in matrix:
            directory = gold.run_dir(root, spec) / row["scenario"]
            item, signature = validate(row, csv_rows(directory/"signal-context.csv", FIELDS),
                                       csv_rows(directory/"signal-context-counts.csv", COUNTS),
                                       csv_rows(directory/"audit-fills.csv", FILL_FIELDS))
            key = row["fast_ema"], row["slow_ema"]
            # Inactive controls and active cases with identical parameters must
            # produce the exact same signals on the same history.
            if key in signatures:
                if signatures[key] != signature:
                    raise ValueError("Signal parity failed for identical EMA settings")
                parity_pairs += 1
            else:
                signatures[key] = signature
            records.append(item)
    if parity_pairs < 7:
        raise ValueError("Missing matched signal-only parity cases")
    if out.resolve() == root.resolve() or out.resolve().is_relative_to(root.resolve()):
        raise ValueError("Context output must be separate from native evidence")
    out.mkdir(parents=True, exist_ok=True)
    total = sum(r["rows"] for r in records)
    ready = {k: sum(r["ready"].get(k, 0) for r in records) for k in ["m15", "h1", "h4", "quote"]}
    outcomes = Counter()
    for r in records:
        outcomes.update(r["outcomes"])
    wf.write_json(out/"signal-context-summary.json",
                  dict(schema=1, source_commit=commit, native_runs=25, evaluated_bars=total,
                       overlapping_runs=True, context_ready=ready, outcomes=dict(outcomes),
                       matched_signal_parity_pairs=parity_pairs, runs=records,
                       filter_enabled=False, automatic_strategy_selection=False))
    lines = ["# MVP-02E-03A — observational signal context", "",
             f"25 audited gold runs; {total} evaluated-bar records (overlapping runs, not independent samples).",
             f"Matched identical-EMA signal parity comparisons: {parity_pairs}.",
             "No strategy filters applied. Closed bars only. Missing higher-timeframe data is explicitly unavailable.",
             "Pending warnings count distinct consecutive warning events; they are not a count of all missing candles.", "",
             "| Context | Ready rows | Total rows |", "| --- | ---: | ---: |"]
    for k, v in ready.items():
        lines.append(f"| {k} | {v} | {total} |")
    lines += ["", "| Outcome | Count |", "| --- | ---: |"]
    for k, v in sorted(outcomes.items()):
        lines.append(f"| {k} | {v} |")
    lines += ["", "All actual entry fills are linked to one observed signal. Rejected entries retain native reasons.",
              "These are telemetry checks, not a financial acceptance gate."]
    (out/"signal-context-summary.md").write_text("\n".join(lines)+"\n", encoding="utf-8")
    print(f"SIGNAL CONTEXT PASS: 25 native runs; {total} evaluated bars; {parity_pairs} matched parity checks")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--reports", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    report(args.reports, args.out, args.commit)


if __name__ == "__main__":
    main()
