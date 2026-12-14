"""Preregistered single-factor H1 ADX25 experiment; no parameter selection."""
import argparse
import csv
from pathlib import Path
from collections import Counter

import gold_research as gold
import walkforward as wf
import signal_context as ctx
from cost_audit import (FILL_FIELDS, DEAL_FIELDS, csv_rows, number, actual_real_evidence)
from evaluation_report import load_json
from loss_analysis import positions, totals, groups
from symbol_comparison import resolution

CASES = [wf.CONTROL, wf.BASELINE, dict(name="adx25", execution=1, fast=9, slow=21)]
WINDOWS = (
    ("adx-eval-01", "2026.01.05", "2026.02.28", "generated"),
    ("adx-eval-02", "2026.05.04", "2026.06.27", "generated"),
    ("adx-eval-03", "2026.09.07", "2026.10.31", "generated"),
    ("adx-coverage", "2026.11.30", "2026.12.05", "generated"),
    ("adx-coverage", "2026.11.30", "2026.12.05", "real"),
)
POLICY = dict(threshold=25, period=14, timeframe="H1", warmup_bars=70,
              minimum_trades_per_evaluation=15, minimum_total_evaluation_trades=60,
              minimum_profit_factor=1.30, maximum_equity_drawdown_pct=5,
              minimum_improved_windows=2, minimum_positive_windows=2)
BLOCK_REASONS = {"ADX_BELOW_THRESHOLD", "ADX_DATA_UNAVAILABLE"}


def specs(instrument):
    return [gold.instrument_spec(wf.spec(
        dict(id=name, role="fixed-adx-diagnostic" if name == "adx-coverage" else "fixed-adx-evaluation",
             **{"from": start, "to": end}), CASES), instrument, model)
            for name, start, end, model in WINDOWS]


def filename(spec):
    return spec["windows"][0]["id"] + "-" + spec["tick_model"] + ".json"


def lock_object(instrument, commit):
    return dict(schema=1, source_commit=commit, instrument=instrument, policy=POLICY,
                specs=specs(instrument), training_source_run=49269621197,
                automatic_promotion=False)


def prepare(root, instrument, commit):
    if any((root / p).exists() for p in ("specs", "experiment-lock.json", "runs")):
        raise ValueError("ADX experiment must begin with a fresh evidence directory")
    lock = lock_object(instrument, commit)
    wf.write_json(root / "experiment-lock.json", lock)
    for spec in lock["specs"]:
        wf.write_json(root / "specs" / filename(spec), spec)
    print("ADX EXPERIMENT LOCKED: fixed policy and five matched matrices before evaluation")


def validate_filter(rows, enabled):
    """Use exactly the serialized closed H1 snapshot used by native filter."""
    counts = Counter()
    h1 = []
    for r in rows:
        ready = r["h1_status"] == "READY"
        adx = number(r["h1_adx14"]) if ready else None
        h1.append(tuple(r["h1_" + k] for k in ["status", *ctx.FEATURES]))
        reason = r["outcome_reason"]
        expected = ("ADX_DATA_UNAVAILABLE" if not ready else
                    "ADX_BELOW_THRESHOLD" if adx < POLICY["threshold"] else None)
        must_block = enabled and r["action"] != "NONE" and expected is not None
        if must_block:
            if r["outcome"] != "BLOCKED" or reason != expected or r["deal"] != "0":
                raise ValueError("ADX gate did not block a weak or unavailable signal")
            counts[expected] += 1
        elif reason in BLOCK_REASONS:
            raise ValueError("Unexpected ADX rejection in eligible or unfiltered case")
    return dict(counts), h1


def decision(evaluations, coverage_verified, coverage_traded):
    if len(evaluations) != 3:
        raise ValueError("Expected three evaluation windows")
    base = [pair[0] for pair in evaluations]
    cand = [pair[1] for pair in evaluations]
    bnet = sum(r["net_profit"] for r in base)
    cnet = sum(r["net_profit"] for r in cand)
    trades = sum(r["trades"] for r in cand)
    gross_gain = sum(r["gross_profit"] for r in cand)
    gross_loss = -sum(r["gross_loss"] for r in cand)
    pf = gross_gain / gross_loss if gross_loss > 0 else None
    bdd = max(r["max_equity_drawdown_pct"] for r in base)
    cdd = max(r["max_equity_drawdown_pct"] for r in cand)
    checks = dict(sample=all(b["trades"] > 0 and c["trades"] >= POLICY["minimum_trades_per_evaluation"]
                             for b,c in evaluations) and trades >= POLICY["minimum_total_evaluation_trades"],
                  real_diagnostic=coverage_verified and coverage_traded,
                  positive_net=cnet > 0, improves_net=cnet > bnet,
                  profit_factor=pf is not None and pf >= POLICY["minimum_profit_factor"],
                  improved_windows=sum(c["net_profit"] > b["net_profit"] for b,c in evaluations) >= POLICY["minimum_improved_windows"],
                  positive_windows=sum(c["net_profit"] > 0 for c in cand) >= POLICY["minimum_positive_windows"],
                  drawdown_ceiling=cdd <= POLICY["maximum_equity_drawdown_pct"],
                  drawdown_vs_baseline=cdd <= bdd)
    verdict = ("INCONCLUSIVE" if not checks["sample"] or not checks["real_diagnostic"] else
               "ADVANCE_TO_FURTHER_RESEARCH" if all(checks.values()) else "REJECT_ADVANCEMENT")
    return dict(verdict=verdict, checks=checks, baseline_net_usd=bnet, candidate_net_usd=cnet,
                candidate_trades=trades, candidate_gross_profit_factor=pf,
                baseline_worst_drawdown_pct=bdd, candidate_worst_drawdown_pct=cdd,
                production_accepted=False, automatic_promotion=False)


def report(root, instrument, commit):
    lock = load_json(root/"experiment-lock.json")
    if lock != lock_object(instrument, commit):
        raise ValueError("ADX preregistration differs from frozen protocol")
    plan = lock["specs"]
    if {p.name for p in (root/"specs").glob("*.json")} != {filename(s) for s in plan}:
        raise ValueError("Missing or unexpected ADX specs")
    if set((root/"runs").rglob("summary.json")) != {gold.run_dir(root,s)/"summary.json" for s in plan}:
        raise ValueError("Unexpected or missing ADX native matrices")
    matrices, entries = [], []
    for spec in plan:
        if load_json(root/"specs"/filename(spec)) != spec:
            raise ValueError("ADX spec changed")
        matrix = gold.load_matrix(root,spec,instrument,commit)
        matrices.append(matrix)
        signature = reference_h1 = None
        cases = []
        for row in matrix:
            enabled = row["scenario"] == "adx25"
            if row["research_adx"] is not enabled:
                raise ValueError("Native filter input mismatch")
            directory = gold.run_dir(root,spec)/row["scenario"]
            with (directory/"native-statistics.csv").open(encoding="utf-8-sig",newline="") as stream:
                native_rows = list(csv.DictReader(stream,delimiter=";"))
            if (len(native_rows) != 1 or native_rows[0]["run_id"] != row["run_id"] or
                    native_rows[0]["research_adx"] != str(int(enabled))):
                raise ValueError("Native filter echo differs from scenario")
            raw = csv_rows(directory/"signal-context.csv",ctx.FIELDS)
            fills = csv_rows(directory/"audit-fills.csv",FILL_FIELDS)
            counts = csv_rows(directory/"signal-context-counts.csv",ctx.COUNTS)
            context, sig = ctx.validate(row,raw,counts,fills)
            rejections,h1 = validate_filter(raw,enabled)
            if signature is None:
                signature,reference_h1 = sig,h1
            elif signature != sig or reference_h1 != h1:
                raise ValueError("Raw signals or closed H1 features differ across matched cases")
            if context["outcomes"].get("UNRESOLVED",0):
                raise ValueError("Unresolved order outcome in experiment")
            trade_rows = positions(row,csv_rows(directory/"audit-deals.csv",DEAL_FIELDS),fills)
            cases.append(dict(scenario=row["scenario"], metrics=gold.metrics(row),
                              context=context, adx_rejections=rejections,
                              position_totals=totals(trade_rows), by_side=groups(trade_rows,["side"])))
        entries.append(dict(window=spec["windows"][0], model=spec["tick_model"], cases=cases))
    if len(gold.validate_combined(matrices)) != 15:
        raise ValueError("Expected 15 unique native runs")
    real = all(actual_real_evidence(g,r) for g,r in zip(matrices[-2],matrices[-1]))
    traded = all(r["trades"] > 0 for m in matrices[-2:] for r in m[1:])
    result = decision([m[1:] for m in matrices[:3]],real,traded)
    wf.write_json(root/"adx-research.json",dict(schema=1,source_commit=commit,
                  policy=POLICY,native_runs=15,verified_real_diagnostic=real,
                  full_real_tick_coverage_proven=False,decision=result,matrices=entries))
    lines = ["# MVP-02E-03B — H1 ADX25 fixed experiment", "",
             "15 audited native runs; no tuning. Independent USD 10,000 accounts, not compounded.",
             "Three generated evaluation intervals; matched short real-mode diagnostic separately.",
             f"Research verdict: **{result['verdict']}**. No production acceptance or automatic promotion.",
             "", "| Window/model | Case | Trades | Net USD | PF | Equity DD % | ADX blocks |",
             "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for entry in entries:
        for case in entry["cases"]:
            if case["scenario"] == "signal-only":
                continue
            m = case["metrics"]
            pf = "N/A" if m["profit_factor"] is None else f'{m["profit_factor"]:.3f}'
            lines.append(f'| {entry["window"]["id"]}/{entry["model"]} | {case["scenario"]} | {m["trades"]} | {m["net_usd"]:.2f} | {pf} | {m["equity_drawdown_pct"]:.2f} | {sum(case["adx_rejections"].values())} |')
    lines += ["", "## Frozen screening checks", "", "| Criterion | Passed |", "| --- | --- |"]
    lines += [f"| {k} | {v} |" for k,v in result["checks"].items()]
    lines += ["", "Historical real-tick completeness, parameter sensitivity, execution stress and prospective demo remain outstanding."]
    (root/"adx-research.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(f"ADX EXPERIMENT EVIDENCE PASS: 15 native runs; verdict={result['verdict']}; actual_real_diagnostic={real}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("stage",choices=("prepare","report"))
    parser.add_argument("--reports",required=True,type=Path)
    parser.add_argument("--commit",required=True)
    args = parser.parse_args()
    instrument = resolution(args.reports,gold.CANONICAL)
    if args.stage == "prepare":
        prepare(args.reports,instrument,args.commit)
    else:
        report(args.reports,instrument,args.commit)


if __name__ == "__main__":
    main()
