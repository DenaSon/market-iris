"""Frozen single-factor M15 breakout20 experiment. No selection or promotion."""
import argparse
import csv
from collections import Counter
from pathlib import Path
import gold_research as gold
import walkforward as wf
import signal_context as ctx
from cost_audit import DEAL_FIELDS, FILL_FIELDS, csv_rows, number, actual_real_evidence
from evaluation_report import load_json
from loss_analysis import positions, totals, groups
from symbol_comparison import resolution

CASES = [wf.CONTROL, wf.BASELINE, dict(name="breakout20",execution=1,fast=9,slow=21)]
WINDOWS = (
    ("breakout-eval-01","2024.01.08","2024.03.30","generated"),
    ("breakout-eval-02","2024.04.08","2024.06.29","generated"),
    ("breakout-eval-03","2024.07.08","2024.09.28","generated"),
    ("breakout-coverage","2026.11.02","2026.11.28","generated"),
    ("breakout-coverage","2026.11.02","2026.11.28","real"),
)
POLICY=dict(period=20,timeframe="M15",inclusive=True,minimum_per_window=15,minimum_total=60,
            minimum_profit_factor=1.30,maximum_equity_drawdown_pct=5,minimum_positive_improved_windows=2)
BLOCK_REASONS={"BREAKOUT_NOT_CONFIRMED","BREAKOUT_DATA_UNAVAILABLE"}


def specs(instrument):
    return [gold.instrument_spec(wf.spec(dict(id=name,role="observed-coverage-diagnostic" if name=="breakout-coverage" else "fixed-breakout-evaluation",
                **{"from":start,"to":end}),CASES),instrument,model) for name,start,end,model in WINDOWS]


def filename(spec):
    return spec["windows"][0]["id"]+"-"+spec["tick_model"]+".json"


def lock_object(instrument,commit):
    return dict(schema=1,source_commit=commit,instrument=instrument,policy=POLICY,specs=specs(instrument),
                discovery_artifacts=[16757373093,16757397845,16757247967],automatic_promotion=False)


def prepare(root,instrument,commit):
    if any((root/p).exists() for p in ("specs","experiment-lock.json","runs")):
        raise ValueError("Breakout experiment requires fresh evidence")
    lock=lock_object(instrument,commit)
    wf.write_json(root/"experiment-lock.json",lock)
    for spec in lock["specs"]:
        wf.write_json(root/"specs"/filename(spec),spec)


def validate_filter(rows,enabled):
    blocks=Counter()
    signature=[]
    for row in rows:
        ready=row["m15_status"]=="READY"
        action=row["action"]
        signature.append(tuple(row["m15_"+k] for k in ["status",*ctx.FEATURES]))
        reason=row["outcome_reason"]
        expected=None
        if enabled and action in {"BUY","SELL"}:
            if not ready:
                expected="BREAKOUT_DATA_UNAVAILABLE"
            else:
                close=number(row["m15_close"])
                edge=number(row["m15_prior_high20"] if action=="BUY" else row["m15_prior_low20"])
                if (action=="BUY" and close<edge) or (action=="SELL" and close>edge):
                    expected="BREAKOUT_NOT_CONFIRMED"
        if expected is not None:
            if row["outcome"]!="BLOCKED" or reason!=expected or row["deal"]!="0":
                raise ValueError("Breakout gate did not block rejected signal")
            blocks[expected]+=1
        elif reason in BLOCK_REASONS:
            raise ValueError("Unexpected breakout rejection")
        if reason in {"ADX_BELOW_THRESHOLD","ADX_DATA_UNAVAILABLE"}:
            raise ValueError("Unexpected ADX rejection")
    return dict(blocks),signature


def decision(pairs,real_verified,real_traded):
    if len(pairs)!=3:
        raise ValueError("Expected three evaluation windows")
    baseline=[p[0] for p in pairs]
    candidate=[p[1] for p in pairs]
    bt=[x for c in baseline for x in c["positions"]]
    ct=[x for c in candidate for x in c["positions"]]
    b,c=totals(bt),totals(ct)
    bdd=max(x["drawdown"] for x in baseline)
    cdd=max(x["drawdown"] for x in candidate)
    checks=dict(sample=all(len(x["positions"])>=POLICY["minimum_per_window"] for x in candidate)
                       and c["trades"]>=POLICY["minimum_total"] and all(x["positions"] for x in baseline),
                real_diagnostic=bool(real_verified and real_traded),
                positive_net=c["net_usd"]>0,
                improves_net=c["net_usd"]>b["net_usd"],
                positive_expectancy=c["expectancy_usd"] is not None and c["expectancy_usd"]>0,
                profit_factor=c["profit_factor"] is not None and c["profit_factor"]>=POLICY["minimum_profit_factor"],
                consistent_windows=sum(totals(x["positions"])["net_usd"]>0 and
                    totals(x["positions"])["net_usd"]>totals(y["positions"])["net_usd"] for y,x in pairs)>=POLICY["minimum_positive_improved_windows"],
                drawdown_ceiling=cdd<=POLICY["maximum_equity_drawdown_pct"],
                drawdown_vs_baseline=cdd<=bdd)
    verdict=("INCONCLUSIVE" if not checks["sample"] or not checks["real_diagnostic"] else
             "ADVANCE_TO_FURTHER_RESEARCH" if all(checks.values()) else "REJECT_ADVANCEMENT")
    return dict(verdict=verdict,checks=checks,baseline=b,candidate=c,baseline_worst_drawdown_pct=bdd,
                candidate_worst_drawdown_pct=cdd,production_accepted=False,automatic_promotion=False)


def report(root,instrument,commit):
    lock=load_json(root/"experiment-lock.json")
    if lock!=lock_object(instrument,commit):
        raise ValueError("Breakout preregistration differs from frozen protocol")
    plan=lock["specs"]
    if {p.name for p in (root/"specs").glob("*.json")}!={filename(s) for s in plan}:
        raise ValueError("Unexpected or missing breakout specs")
    if set((root/"runs").rglob("summary.json"))!={gold.run_dir(root,s)/"summary.json" for s in plan}:
        raise ValueError("Unexpected or missing breakout matrices")
    matrices,entries,pairs=[],[],[]
    for spec in plan:
        if load_json(root/"specs"/filename(spec))!=spec:
            raise ValueError("Breakout spec changed")
        matrix=gold.load_matrix(root,spec,instrument,commit)
        matrices.append(matrix)
        signature=reference=None
        cases=[]
        for row in matrix:
            enabled=row["scenario"]=="breakout20"
            if row["research_breakout"] is not enabled or row["research_adx"] is not False:
                raise ValueError("Native research filter input mismatch")
            directory=gold.run_dir(root,spec)/row["scenario"]
            with (directory/"native-statistics.csv").open(encoding="utf-8-sig",newline="") as stream:
                native=list(csv.DictReader(stream,delimiter=";"))
            if len(native)!=1 or native[0]["run_id"]!=row["run_id"] or native[0]["research_breakout"]!=str(int(enabled)) or native[0]["research_adx"]!="0":
                raise ValueError("Native filter echo differs from scenario")
            raw=csv_rows(directory/"signal-context.csv",ctx.FIELDS)
            fills=csv_rows(directory/"audit-fills.csv",FILL_FIELDS)
            counts=csv_rows(directory/"signal-context-counts.csv",ctx.COUNTS)
            context,sig=ctx.validate(row,raw,counts,fills)
            rejections,features=validate_filter(raw,enabled)
            if signature is None:
                signature,reference=sig,features
            elif signature!=sig or reference!=features:
                raise ValueError("Raw signals or closed M15 features differ")
            if context["outcomes"].get("UNRESOLVED",0):
                raise ValueError("Unresolved order outcome")
            trade_rows=positions(row,csv_rows(directory/"audit-deals.csv",DEAL_FIELDS),fills)
            cases.append(dict(scenario=row["scenario"],metrics=gold.metrics(row),context=context,
                              breakout_rejections=rejections,position_totals=totals(trade_rows),
                              by_side=groups(trade_rows,["side"]),positions=trade_rows,drawdown=row["max_equity_drawdown_pct"]))
        pairs.append(cases[1:])
        entries.append(dict(window=spec["windows"][0],model=spec["tick_model"],cases=cases))
    if len(gold.validate_combined(matrices))!=15:
        raise ValueError("Expected 15 unique native runs")
    real=all(actual_real_evidence(g,r) for g,r in zip(matrices[-2],matrices[-1]))
    traded=all(r["trades"]>0 for m in matrices[-2:] for r in m[1:])
    result=decision(pairs[:3],real,traded)
    wf.write_json(root/"breakout-research.json",dict(schema=1,source_commit=commit,policy=POLICY,
        native_runs=15,verified_real_diagnostic=real,diagnostic_previously_observed=True,
        full_real_tick_coverage_proven=False,decision=result,matrices=entries))
    lines=["# MVP-02E-04B — fixed breakout20", "", "15 audited native cases; no tuning or automatic promotion.",
           "Three new historical evaluation windows; observed matched real diagnostic excluded from primary metrics.",
           f"Research verdict: **{result['verdict']}**.","",
           "| Window/model | Case | Trades | Net USD | After-cost PF | Equity DD % |",
           "| --- | --- | ---: | ---: | ---: | ---: |"]
    for entry in entries:
        for case in entry["cases"][1:]:
            m=case["position_totals"]
            pf="N/A" if m["profit_factor"] is None else f'{m["profit_factor"]:.3f}'
            lines.append(f'| {entry["window"]["id"]}/{entry["model"]} | {case["scenario"]} | {m["trades"]} | {m["net_usd"]:.2f} | {pf} | {case["drawdown"]:.2f} |')
    lines+=["","## Frozen checks","",*[f"- {k}: {v}" for k,v in result["checks"].items()],
            "","Historical real-tick completeness, parameter sensitivity, execution stress and prospective demo remain outstanding."]
    (root/"breakout-research.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(f"BREAKOUT EVIDENCE PASS: 15 native runs; verdict={result['verdict']}; actual_real_diagnostic={real}")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("stage",choices=("prepare","report"))
    parser.add_argument("--reports",required=True,type=Path)
    parser.add_argument("--commit",required=True)
    args=parser.parse_args()
    instrument=resolution(args.reports,gold.CANONICAL)
    if args.stage=="prepare":
        prepare(args.reports,instrument,args.commit)
    else:
        report(args.reports,instrument,args.commit)


if __name__=="__main__":
    main()
