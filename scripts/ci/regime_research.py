"""Frozen H4 price-location observation; no trading filters or promotion."""
import argparse
import csv
import random
from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import gold_research as gold
import walkforward as wf
import signal_context as ctx
from adx_research import validate_filter
from cost_audit import DEAL_FIELDS, FILL_FIELDS, actual_real_evidence, csv_rows, integer, number
from evaluation_report import load_json
from loss_analysis import positions, totals, groups
from symbol_comparison import resolution

WINDOWS = (
    ("regime-eval-01", "2025.11.03", "2025.12.27"),
    ("regime-eval-02", "2026.03.02", "2026.04.25"),
    ("regime-eval-03", "2026.06.29", "2026.08.29"),
)
POLICY = dict(lower=0.5, upper=1.5, minimum_per_window=15, minimum_pooled=60,
              availability=0.99, minimum_positive_improved_windows=2,
              bootstrap_replicates=10000, seed=20261214, max_undefined=0.05)
MODELS = ("generated", "real")


def specs(instrument):
    return [gold.instrument_spec(wf.spec(
        dict(id=name, role="fixed-regime-observation", **{"from": start, "to": end}),
        [wf.CONTROL, wf.BASELINE]), instrument, model)
        for model in MODELS for name, start, end in WINDOWS]


def filename(spec):
    return spec["windows"][0]["id"] + "-" + spec["tick_model"] + ".json"


def lock_object(instrument, commit):
    return dict(schema=1, source_commit=commit, instrument=instrument, policy=POLICY,
                specs=specs(instrument), automatic_promotion=False)


def prepare(root, instrument, commit):
    if any((root / p).exists() for p in ("specs", "experiment-lock.json", "runs")):
        raise ValueError("Regime experiment requires a fresh evidence directory")
    lock = lock_object(instrument, commit)
    wf.write_json(root/"experiment-lock.json", lock)
    for spec in lock["specs"]:
        wf.write_json(root/"specs"/filename(spec), spec)


def classify(context):
    if context["h4_status"] != "READY":
        return "unavailable", None
    atr = number(context["h4_atr14"])
    if atr <= 0:
        return "unavailable", None
    distance = abs(number(context["h4_close"]) - number(context["h4_ema20"])) / atr
    return ("middle" if Decimal("0.5") <= distance < Decimal("1.5") else "outside"), float(distance)


def join_positions(row, deals, fills, raw):
    trades = positions(row, deals, fills)
    entries = {integer(d["position"]): integer(d["ticket"]) for d in deals
               if d["entry"] == "DEAL_ENTRY_IN" and d["type"] in {"DEAL_TYPE_BUY", "DEAL_TYPE_SELL"}}
    confirmed = {integer(r["deal"]): r for r in raw if r["outcome"] == "CONFIRMED"}
    if set(entries.values()) != set(confirmed) or len(entries) != len(trades):
        raise ValueError("Incomplete confirmed position linkage")
    for trade in trades:
        context = confirmed[entries[trade["position"]]]
        group, distance = classify(context)
        trade.update(group=group, distance=distance, entry_deal=entries[trade["position"]],
                     h4_bar=context["h4_bar"], decision_time=integer(context["decision_time"]))
    return trades


def sample_groups(rows):
    return {g: [r for r in rows if r["group"] == g] for g in ("middle", "outside", "unavailable")}


def mean(rows):
    return sum(r["net_usd"] for r in rows)/len(rows) if rows else None


def bootstrap(windows):
    # Include every calendar week in each frozen interval, even weeks without entries.
    clusters = []
    for (_, start, end), rows in zip(WINDOWS, windows):
        cursor, stop = wf.date(start), wf.date(end)
        weeks = {}
        while cursor < stop:
            weeks[cursor.date()] = [0.0, 0, 0.0, 0]
            cursor += timedelta(days=7)
        for r in rows:
            if r["group"] == "unavailable":
                continue
            day = datetime.strptime(r["server_entry"], "%Y-%m-%d %H:%M:%S").date()
            key = day - timedelta(days=day.weekday())
            index = 0 if r["group"] == "middle" else 2
            weeks[key][index] += r["net_usd"]
            weeks[key][index+1] += 1
        clusters.append(list(weeks.values()))
    rng = random.Random(POLICY["seed"])
    samples = []
    for _ in range(POLICY["bootstrap_replicates"]):
        sums = [0.0, 0, 0.0, 0]
        for weeks in clusters:
            for _ in weeks:
                selected = rng.choice(weeks)
                for i in range(4):
                    sums[i] += selected[i]
        if sums[1] and sums[3]:
            samples.append(sums[0]/sums[1]-sums[2]/sums[3])
    samples.sort()
    undefined = POLICY["bootstrap_replicates"]-len(samples)
    def quantile(p):
        if not samples:
            return None
        index = (len(samples)-1)*p
        lo = int(index)
        return samples[lo]+(samples[min(lo+1,len(samples)-1)]-samples[lo])*(index-lo)
    return dict(lower=quantile(.025), upper=quantile(.975), undefined=undefined,
                replicates=POLICY["bootstrap_replicates"], cluster="broker_calendar_week")


def decision(windows):
    if len(windows) != len(WINDOWS):
        raise ValueError("Expected three evaluation windows")
    grouped = [sample_groups(rows) for rows in windows]
    all_rows = [r for rows in windows for r in rows]
    pooled = sample_groups(all_rows)
    checks = dict(sample=all(len(g[k]) >= POLICY["minimum_per_window"]
                             for g in grouped for k in ("middle", "outside")) and
                         all(len(pooled[k]) >= POLICY["minimum_pooled"] for k in ("middle", "outside")),
                  availability=all(bool(rows) and (len(rows)-len(g["unavailable"]))/len(rows) >= POLICY["availability"]
                                   for rows,g in zip(windows,grouped)))
    m, o = mean(pooled["middle"]), mean(pooled["outside"])
    interval = bootstrap(windows) if checks["sample"] and checks["availability"] else None
    checks["bootstrap_defined"] = bool(interval and interval["undefined"]/interval["replicates"] <= POLICY["max_undefined"])
    checks["positive_middle"] = m is not None and m > 0
    checks["better_middle"] = m is not None and o is not None and m > o
    checks["lower_ci_positive"] = bool(interval and interval["lower"] is not None and interval["lower"] > 0)
    checks["consistent_windows"] = sum(bool(g["middle"] and g["outside"] and mean(g["middle"]) > 0 and
                                          mean(g["middle"]) > mean(g["outside"])) for g in grouped) >= POLICY["minimum_positive_improved_windows"]
    verdict = ("INCONCLUSIVE" if not all(checks[k] for k in ("sample","availability","bootstrap_defined")) else
               "ADVANCE_TO_FURTHER_RESEARCH" if all(checks.values()) else "REJECT_ADVANCEMENT")
    return dict(verdict=verdict, checks=checks, expectancy_difference=None if m is None or o is None else m-o,
                bootstrap=interval, automatic_promotion=False, production_accepted=False)


def load_model(root, plan, instrument, commit):
    matrices, windows, records = [], [], []
    for spec in plan:
        matrix = gold.load_matrix(root,spec,instrument,commit)
        matrices.append(matrix)
        signature = reference_h4 = None
        for row in matrix:
            if row["research_adx"] is not False:
                raise ValueError("Unexpected active ADX research filter")
            directory = gold.run_dir(root,spec)/row["scenario"]
            with (directory/"native-statistics.csv").open(encoding="utf-8-sig",newline="") as stream:
                native = list(csv.DictReader(stream,delimiter=";"))
            if len(native)!=1 or native[0]["run_id"]!=row["run_id"] or native[0]["research_adx"]!="0":
                raise ValueError("Unexpected native ADX input")
            raw = csv_rows(directory/"signal-context.csv",ctx.FIELDS)
            fills = csv_rows(directory/"audit-fills.csv",FILL_FIELDS)
            counts = csv_rows(directory/"signal-context-counts.csv",ctx.COUNTS)
            context, sig = ctx.validate(row,raw,counts,fills)
            validate_filter(raw,False)
            h4 = [tuple(r["h4_"+k] for k in ["status",*ctx.FEATURES]) for r in raw]
            if signature is None:
                signature, reference_h4 = sig,h4
            elif signature != sig or reference_h4 != h4:
                raise ValueError("Matched raw signals or H4 features differ")
            if context["outcomes"].get("UNRESOLVED",0):
                raise ValueError("Unresolved order outcome")
            trades = join_positions(row,csv_rows(directory/"audit-deals.csv",DEAL_FIELDS),fills,raw)
            if row["scenario"] == "baseline":
                windows.append(trades)
                records.append(dict(window=row["window"], baseline=gold.metrics(row),context=context,
                                    groups=groups(trades,["group"]), by_side=groups(trades,["group","side"])))
    if len(gold.validate_combined(matrices))!=6:
        raise ValueError("Expected six unique native runs per model")
    return matrices, windows, records


def report(root,instrument,commit,model):
    lock = load_json(root/"experiment-lock.json")
    if lock != lock_object(instrument,commit):
        raise ValueError("Regime preregistration differs from frozen protocol")
    plan = lock["specs"]
    if {p.name for p in (root/"specs").glob("*.json")} != {filename(s) for s in plan}:
        raise ValueError("Unexpected or missing regime specs")
    for spec in plan:
        if load_json(root/"specs"/filename(spec)) != spec:
            raise ValueError("Regime specification changed")
    current = [s for s in plan if s["tick_model"]==model]
    expected = {gold.run_dir(root,s)/"summary.json" for s in plan if model=="real" or s["tick_model"]=="generated"}
    if set((root/"runs").rglob("summary.json"))!=expected:
        raise ValueError("Unexpected or missing native matrices")
    matrices, windows, records = load_model(root,current,instrument,commit)
    rows = [r for w in windows for r in w]
    result = dict(schema=1,source_commit=commit,policy=POLICY,model=model,native_runs=6,
                  windows=records,pooled=groups(rows,["group"]),by_side=groups(rows,["group","side"]),
                  full_real_tick_coverage_proven=False,automatic_promotion=False)
    if model=="generated":
        result["decision"]=decision(windows)
    else:
        generated,_,_=load_model(root,[s for s in plan if s["tick_model"]=="generated"],instrument,commit)
        gold.validate_combined(generated+matrices)
        result["real_replay_by_window"]={WINDOWS[i][0]:all(actual_real_evidence(g,r) for g,r in zip(gm,rm))
                                         for i,(gm,rm) in enumerate(zip(generated,matrices))}
        result["diagnostic_only"]=True
    wf.write_json(root/f"regime-{model}.json",result)
    if rows:
        with (root/f"regime-{model}-positions.csv").open("w",encoding="utf-8",newline="") as stream:
            writer=csv.DictWriter(stream,fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    lines=["# H4 price-location observation", "", f"Model: {model}; six native runs; no trading filter.",
           "", "| Window | Group | Trades | Net USD | Expectancy USD |", "| --- | --- | ---: | ---: | ---: |"]
    for entry in records:
        for g in entry["groups"]:
            lines.append(f'| {entry["window"]} | {g["group"]} | {g["trades"]} | {g["net_usd"]:.2f} | {g["expectancy_usd"]:.2f} |')
    if model=="generated":
        lines += ["",f"Research verdict: **{result['decision']['verdict']}**.",
                  *[f"- {k}: {v}" for k,v in result["decision"]["checks"].items()]]
    else:
        lines += ["","Real replay evidence (diagnostic only):", *[f"- {k}: {v}" for k,v in result["real_replay_by_window"].items()]]
    lines += ["","No automatic promotion. Real and generated results are not independent samples."]
    (root/"regime-research.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    (root/f"regime-{model}.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(f"REGIME EVIDENCE PASS: {model}; six native runs")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("stage",choices=("prepare","report"))
    parser.add_argument("--reports",required=True,type=Path)
    parser.add_argument("--commit",required=True)
    parser.add_argument("--model",choices=MODELS,default="generated")
    args=parser.parse_args()
    instrument=resolution(args.reports,gold.CANONICAL)
    if args.stage=="prepare":
        prepare(args.reports,instrument,args.commit)
    else:
        report(args.reports,instrument,args.commit,args.model)


if __name__=="__main__":
    main()
