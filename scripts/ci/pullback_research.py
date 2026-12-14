"""05B: fixed, signal-only pullback event replication, not a trading strategy."""
import argparse
import csv
import random
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from statistics import fmean

import gold_research as gold
import walkforward as wf
import signal_context as ctx
from cost_audit import FILL_FIELDS, actual_real_evidence, csv_rows, integer, number
from evaluation_report import load_json
from symbol_comparison import resolution

PRIMARY = (
    ("pullback-eval-01","2022.01.03","2022.04.02"),
    ("pullback-eval-02","2022.04.04","2022.07.02"),
    ("pullback-eval-03","2022.07.04","2022.10.01"),
    ("pullback-eval-04","2022.10.03","2022.12.31"),
    ("pullback-eval-05","2023.01.09","2023.04.01"),
    ("pullback-eval-06","2023.04.03","2023.07.01"),
    ("pullback-eval-07","2023.07.03","2023.09.30"),
    ("pullback-eval-08","2023.10.02","2023.12.30"),
)
COVERAGE=("pullback-coverage","2026.11.02","2026.11.28")
POLICY=dict(period=20,horizon=8,minimum_per_window=8,minimum_total=100,
            minimum_positive_windows=6,minimum_bar_availability=.95,
            minimum_event_availability=.85,bootstrap_replicates=10000,
            seed=20261214,max_undefined=.05,spread_stress_multiplier=2)


def specs(instrument):
    windows=[(*w,"generated") for w in PRIMARY]+[(*COVERAGE,m) for m in ("generated","real")]
    return [gold.instrument_spec(wf.spec(dict(id=name,role="observed-coverage-diagnostic" if name==COVERAGE[0]
                    else "fixed-pullback-observation",**{"from":start,"to":end}),[wf.CONTROL]),instrument,model)
            for name,start,end,model in windows]


def filename(spec):
    return spec["windows"][0]["id"]+"-"+spec["tick_model"]+".json"


def lock_object(instrument,commit):
    return dict(schema=1,source_commit=commit,policy=POLICY,instrument=instrument,
                specs=specs(instrument),discovery_pr=19,automatic_promotion=False)


def prepare(root,instrument,commit):
    if any((root/p).exists() for p in ("specs","experiment-lock.json","runs")):
        raise ValueError("Pullback study requires fresh evidence")
    lock=lock_object(instrument,commit)
    wf.write_json(root/"experiment-lock.json",lock)
    for spec in lock["specs"]:
        wf.write_json(root/"specs"/filename(spec),spec)


def break_side(close,high,low):
    return 1 if close>=high and close>low else -1 if close<=low and close<high else 0


def parse_bars(rows):
    bars=[]
    for row in rows:
        t=integer(row["bar_time"])
        if row["m15_status"]!="READY" or integer(row["m15_bar"])!=t:
            raise ValueError("Missing or stale M15 feature")
        if bars and t<=bars[-1]["t"]:
            raise ValueError("Unordered M15 history")
        bar=dict(t=t,decision=integer(row["decision_time"]),action=row["action"],
                 **{k:number(row["m15_"+k]) for k in ("open","high","low","close","atr14","prior_high20","prior_low20")})
        if bar["decision"]<t+900 or not 0<bar["low"]<=bar["open"]<=bar["high"] or not bar["low"]<=bar["close"]<=bar["high"]:
            raise ValueError("Invalid closed bar")
        ready=row["quote_status"]=="READY"
        bar["bid"]=number(row["bid"]) if ready else None
        bar["ask"]=number(row["ask"]) if ready else None
        bar["valid"]=bool(ready and bar["atr14"]>0 and 0<bar["bid"]<=bar["ask"] and bar["decision"]==t+900)
        i=len(bars)
        if i>=20:
            prior=bars[-20:]
            hi=max(x["high"] for x in prior)
            lo=min(x["low"] for x in prior)
            if abs(hi-bar["prior_high20"])>Decimal("0.00000001") or abs(lo-bar["prior_low20"])>Decimal("0.00000001"):
                raise ValueError("Native prior-range reconstruction mismatch")
            bar["break"]=break_side(bar["close"],bar["prior_high20"],bar["prior_low20"])
        else:
            bar["break"]=None
        bar["fresh"]=bar["break"] if i and bar["break"] and bars[-1]["break"] is not None and bar["break"]!=bars[-1]["break"] and t-bars[-1]["t"]==900 else 0
        bars.append(bar)
    return bars


def pullback_side(bars,i):
    if i<2 or bars[i]["break"] is None:
        return 0
    a,b,c=bars[i-2:i+1]
    if b["t"]-a["t"]!=900 or c["t"]-b["t"]!=900:
        return 0
    if a["fresh"]==1 and a["prior_high20"]<=b["close"]<a["close"] and c["close"]>=b["high"]:
        return 1
    if a["fresh"]==-1 and a["prior_low20"]>=b["close"]>a["close"] and c["close"]<=b["low"]:
        return -1
    return 0


def response(bars,i,side,horizon):
    j=i+horizon
    if j>=len(bars) or not bars[i]["valid"] or not bars[j]["valid"]:
        return None
    if any(bars[k]["t"]-bars[k-1]["t"]!=900 for k in range(i+1,j+1)):
        return None
    a,z=bars[i],bars[j]
    atr=a["atr14"]
    raw=side*(z["bid"]-a["bid"])/atr
    net=(z["bid"]-a["ask"] if side==1 else a["bid"]-z["ask"])/atr
    span=bars[i+1:j+1]
    favorable=(max(x["high"] for x in span)-a["bid"] if side==1 else a["bid"]-min(x["low"] for x in span))/atr
    adverse=(a["bid"]-min(x["low"] for x in span) if side==1 else max(x["high"] for x in span)-a["bid"])/atr
    return dict(t=a["t"],entry=a["decision"],end=z["decision"],side="buy" if side==1 else "sell",
                net=float(net),raw=float(raw),stress=float(raw-2*(raw-net)),
                mfe=float(max(0,favorable)),mae=float(max(0,adverse)))


def nonoverlap(rows):
    retained=[]
    for row in sorted(rows,key=lambda x:x["entry"]):
        if not retained or row["entry"]>=retained[-1]["end"]:
            retained.append(row)
    return retained


def metrics(rows):
    def avg(key):
        return fmean(r[key] for r in rows) if rows else None
    return dict(n=len(rows),mean_atr=avg("net"),raw_mean_atr=avg("raw"),double_spread_mean_atr=avg("stress"),
                positive_share=sum(r["net"]>0 for r in rows)/len(rows) if rows else None,
                mfe_bid_atr=avg("mfe"),mae_bid_atr=avg("mae"))


def study(rows):
    bars=parse_bars(rows)
    events={kind:{h:[] for h in (4,8,16)} for kind in ("pullback","ema")}
    counts=dict(pullback=0,ema=0)
    for i,bar in enumerate(bars):
        if bar["break"] is None:
            continue
        sides=dict(pullback=pullback_side(bars,i),ema={"BUY":1,"SELL":-1,"NONE":0}[bar["action"]])
        for kind,side in sides.items():
            if not side:
                continue
            counts[kind]+=1
            for h in (4,8,16):
                event=response(bars,i,side,h)
                if event is not None:
                    events[kind][h].append(event)
    return dict(bars=len(bars),eligible_bars=sum(b["valid"] for b in bars),
                gaps=sum(b["t"]-a["t"]!=900 for a,b in zip(bars,bars[1:])),
                reconstructed=max(0,len(bars)-20),pattern_counts=counts,
                horizons={kind:{str(h):metrics(data) for h,data in hs.items()} for kind,hs in events.items()},
                all_primary=events["pullback"][8],primary=nonoverlap(events["pullback"][8]),
                ema=nonoverlap(events["ema"][8]))


def bootstrap(windows):
    # All calendar weeks, including zero-event weeks, within each fixed window.
    clusters=[]
    for (_,start,end),rows in zip(PRIMARY,windows):
        cursor=wf.date(start).date()
        stop=wf.date(end).date()
        weeks={}
        while cursor<stop:
            weeks[cursor]=[0.,0]
            cursor+=timedelta(days=7)
        for row in rows:
            day=datetime.fromtimestamp(row["t"],timezone.utc).date()
            key=day-timedelta(days=day.weekday())
            weeks[key][0]+=row["net"]
            weeks[key][1]+=1
        clusters.append(list(weeks.values()))
    rng=random.Random(POLICY["seed"])
    samples=[]
    for _ in range(POLICY["bootstrap_replicates"]):
        total,count=0.,0
        for weeks in clusters:
            for _ in weeks:
                n,k=rng.choice(weeks)
                total+=n
                count+=k
        if count:
            samples.append(total/count)
    samples.sort()
    def quantile(p):
        if not samples:
            return None
        idx=(len(samples)-1)*p
        lo=int(idx)
        return samples[lo]+(samples[min(lo+1,len(samples)-1)]-samples[lo])*(idx-lo)
    return dict(lower=quantile(.025),upper=quantile(.975),
                undefined=POLICY["bootstrap_replicates"]-len(samples),replicates=POLICY["bootstrap_replicates"])


def decision(studies,real_verified):
    if len(studies)!=len(PRIMARY):
        raise ValueError("Expected eight frozen primary windows")
    windows=[s["primary"] for s in studies]
    rows=[r for w in windows for r in w]
    ema=[r for s in studies for r in s["ema"]]
    result=metrics(rows)
    comparator=metrics(ema)
    checks=dict(sample=len(rows)>=POLICY["minimum_total"] and all(len(w)>=POLICY["minimum_per_window"] for w in windows),
        bar_availability=all(s["bars"] and s["eligible_bars"]/s["bars"]>=POLICY["minimum_bar_availability"] for s in studies),
        event_availability=all(s["pattern_counts"]["pullback"] and len(s["all_primary"])/s["pattern_counts"]["pullback"]>=POLICY["minimum_event_availability"] for s in studies),
        real_diagnostic=bool(real_verified),ema_available=all(s["ema"] for s in studies))
    interval=bootstrap(windows) if checks["sample"] else None
    checks["bootstrap_defined"]=bool(interval and interval["undefined"]/interval["replicates"]<=POLICY["max_undefined"])
    adequate=all(checks.values())
    mean=result["mean_atr"]
    stress=result["double_spread_mean_atr"]
    checks.update(positive=mean is not None and mean>0,
        better_than_ema=mean is not None and comparator["mean_atr"] is not None and mean>comparator["mean_atr"],
        spread_robust=stress is not None and stress>0,
        stable=sum(bool(w and metrics(w)["mean_atr"]>0) for w in windows)>=POLICY["minimum_positive_windows"],
        lower_ci_positive=bool(interval and interval["lower"] is not None and interval["lower"]>0))
    verdict="INCONCLUSIVE" if not adequate else "ADVANCE_TO_NATIVE_CANDIDATE_RESEARCH" if all(checks.values()) else "REJECT_ADVANCEMENT"
    return dict(verdict=verdict,checks={k:bool(v) for k,v in checks.items()},primary=result,ema=comparator,
                all_overlapping=metrics([r for s in studies for r in s["all_primary"]]),
                by_side={side:metrics([r for r in rows if r["side"]==side]) for side in ("buy","sell")},
                bootstrap=interval,automatic_promotion=False,production_accepted=False)


def report(root,instrument,commit):
    lock=load_json(root/"experiment-lock.json")
    if lock!=lock_object(instrument,commit):
        raise ValueError("Pullback preregistration differs from frozen protocol")
    plan=lock["specs"]
    if {p.name for p in (root/"specs").glob("*.json")}!={filename(s) for s in plan}:
        raise ValueError("Unexpected or missing observation specifications")
    if set((root/"runs").rglob("summary.json"))!={gold.run_dir(root,s)/"summary.json" for s in plan}:
        raise ValueError("Incomplete observation matrices")
    matrices,studies=[],[]
    for spec in plan:
        if load_json(root/"specs"/filename(spec))!=spec:
            raise ValueError("Observation spec changed")
        matrix=gold.load_matrix(root,spec,instrument,commit)
        matrices.append(matrix)
        row=matrix[0]
        if row["execution_enabled"] or row["research_adx"] or row["research_breakout"] or row["trades"] or row["deals"]:
            raise ValueError("Unexpected execution or filter in observation")
        directory=gold.run_dir(root,spec)/"signal-only"
        with (directory/"native-statistics.csv").open(encoding="utf-8-sig",newline="") as stream:
            native=list(csv.DictReader(stream,delimiter=";"))
        if len(native)!=1 or native[0]["run_id"]!=row["run_id"] or any(native[0][k]!="0" for k in ("execution","research_adx","research_breakout")):
            raise ValueError("Native signal-only echo mismatch")
        raw=csv_rows(directory/"signal-context.csv",ctx.FIELDS)
        fills=csv_rows(directory/"audit-fills.csv",FILL_FIELDS)
        counts=csv_rows(directory/"signal-context-counts.csv",ctx.COUNTS)
        evidence,_=ctx.validate(row,raw,counts,fills)
        if fills or evidence["entry_fills"]:
            raise ValueError("Observation must never trade")
        record=study(raw)
        record.update(window=spec["windows"][0]["id"],model=spec["tick_model"],run_id=row["run_id"])
        studies.append(record)
    if len(gold.validate_combined(matrices))!=10:
        raise ValueError("Expected ten unique signal-only native runs")
    real=actual_real_evidence(matrices[-2][0],matrices[-1][0])
    result=decision(studies[:8],real)
    payload=dict(schema=1,source_commit=commit,policy=POLICY,decision=result,studies=studies,
                 verified_real_diagnostic=real,diagnostic_previously_observed=True,
                 full_real_tick_coverage_proven=False,automatic_promotion=False)
    wf.write_json(root/"pullback-research.json",payload)
    lines=["# MVP-02E-05B — pullback observation","","No trades; eight fixed generated windows and observed matched real diagnostic.",
           f"Verdict: **{result['verdict']}**.","",
           "| Window/model | Bars | Non-overlapping pullbacks | Mean ATR after spread |",
           "| --- | ---: | ---: | ---: |"]
    for s in studies:
        m=metrics(s["primary"])
        val="N/A" if m["mean_atr"] is None else f'{m["mean_atr"]:.4f}'
        lines.append(f'| {s["window"]}/{s["model"]} | {s["bars"]} | {m["n"]} | {val} |')
    lines+=["","## Frozen checks","",*[f"- {k}: {v}" for k,v in result["checks"].items()],
            "","Quote response only; no commissions, swaps, stops, execution, account equity or profitability inference."]
    (root/"pullback-research.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    print(f"PULLBACK OBSERVATION EVIDENCE PASS: verdict={result['verdict']}; actual_real_diagnostic={real}")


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
