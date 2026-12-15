"""08C-01: causal trading-range recognition and descriptive feasibility."""
import math
from collections import Counter
from decimal import Decimal
from statistics import median

import market_structure as structure

STATES=("RANGE_LOW","RANGE_MID","RANGE_HIGH","OTHER")
RANGE=STATES[:3]
EDGES=("RANGE_LOW","RANGE_HIGH")
POLICY=dict(seconds=300,prior_bars=21,max_efficiency=.25,edge_fraction=.25,
            minimum_alternating_visits=3,horizon_bars=6,minimum_monthly_edges=30,
            minimum_path_fraction=.85,minimum_pooled_each_edge=30)


def zone(close,lo,hi):
    if close<=lo+(hi-lo)/4:
        return "RANGE_LOW"
    if close>=hi-(hi-lo)/4:
        return "RANGE_HIGH"
    return "RANGE_MID"


def classify(window):
    """State and prior range width; None denotes unavailable, never a range."""
    if len(window)!=POLICY["prior_bars"]+1:
        return None
    if any(b.t%300 or not all(math.isfinite(x) for x in (b.open,b.high,b.low,b.close))
           or not (0<b.low<=b.open<=b.high and b.low<=b.close<=b.high) for b in window):
        return None
    if any(b.t-a.t!=300 for a,b in zip(window,window[1:])):
        return None
    prior=window[:-1]
    lo=min(Decimal(str(b.low)) for b in prior)
    hi=max(Decimal(str(b.high)) for b in prior)
    closes=[Decimal(str(b.close)) for b in prior]
    path=sum(abs(b-a) for a,b in zip(closes,closes[1:]))
    if hi<=lo or not path or 4*abs(closes[-1]-closes[0])>path:
        return ("OTHER",None)
    last=None
    visits=0
    for close in closes:
        state=zone(close,lo,hi)
        if state in EDGES and state!=last:
            visits+=1
            last=state
    close=Decimal(str(window[-1].close))
    if visits<POLICY["minimum_alternating_visits"] or not lo<=close<=hi:
        return ("OTHER",None)
    return (zone(close,lo,hi),float(hi-lo))


def labels(bars):
    n=POLICY["prior_bars"]
    return [classify(bars[i-n:i+1]) if i>=n else None for i in range(len(bars))]


def study(minutes):
    bars,quotes,partial=structure.complete_bars(minutes,300)
    features=labels(bars)
    counts,eligible,retained=Counter(),Counter(),Counter()
    transitions={k:Counter() for k in STATES}
    ratios={k:[] for k in RANGE}
    zero=Counter()
    runs={"RANGE":[],"OTHER":[]}
    previous=None
    previous_group=None
    run=0
    endpoint=-1
    h=POLICY["horizon_bars"]
    for i,(bar,feature) in enumerate(zip(bars,features)):
        state=feature[0] if feature is not None else None
        group="RANGE" if state in RANGE else state
        adjacent=i>0 and bar.t-bars[i-1].t==300
        if previous is not None and state is not None and adjacent:
            transitions[previous][state]+=1
        if previous_group is not None and group==previous_group and adjacent:
            run+=1
        else:
            if previous_group is not None:
                runs[previous_group].append(run)
            run=1 if group is not None else 0
        previous,previous_group=state,group
        if state is None:
            continue
        counts[state]+=1
        if i+h>=len(bars) or bars[i+h].t-bar.t!=h*300:
            continue
        start,end=bar.t+300,bar.t+300+h*300
        a,z=quotes.get(start),quotes.get(end)
        if (a is None or z is None or not 0<=a.quote_msc-start*1000<60000
                or not 0<=z.quote_msc-end*1000<60000):
            continue
        eligible[state]+=1
        if a.quote_msc<endpoint:
            continue
        retained[state]+=1
        endpoint=z.quote_msc
        if state in RANGE:
            spread=Decimal(str(a.ask))-Decimal(str(a.bid))
            if spread<0 or not math.isfinite(a.ask) or not math.isfinite(a.bid):
                raise ValueError("Invalid audited entry quote")
            if spread==0:
                zero[state]+=1
            else:
                ratios[state].append(float(Decimal(str(feature[1]))/spread))
    if previous_group is not None:
        runs[previous_group].append(run)
    return dict(complete_bars=len(bars),partial_buckets=partial,counts=counts,
                eligible=eligible,retained=retained,transitions=transitions,
                ratios=ratios,zero=zero,runs=runs)


def summarize(studies):
    total=sum(s["complete_bars"] for s in studies)
    classified=sum(sum(s["counts"].values()) for s in studies)
    states={}
    for k in STATES:
        n=sum(s["counts"][k] for s in studies)
        eligible=sum(s["eligible"][k] for s in studies)
        retained=sum(s["retained"][k] for s in studies)
        transitions={j:sum(s["transitions"][k][j] for s in studies) for j in STATES}
        states[k]=dict(n=n,share=n/classified if classified else None,
                       eligible=eligible,retained=retained,
                       path_fraction=eligible/n if n else None,transitions=transitions)
        if k in RANGE:
            ratios=[v for s in studies for v in s["ratios"][k]]
            states[k].update(median_width_spread=median(ratios) if ratios else None,
                             undefined_width_spread=sum(s["zero"][k] for s in studies))
    run_summary={}
    for k in ("RANGE","OTHER"):
        lengths=[n for s in studies for n in s["runs"][k]]
        run_summary[k]=dict(observed_runs=len(lengths),median_bars=median(lengths) if lengths else None,
                            max_bars=max(lengths,default=None))
    edge_n=sum(states[k]["n"] for k in EDGES)
    range_n=sum(states[k]["n"] for k in RANGE)
    return dict(complete_bars=total,partial_buckets=sum(s["partial_buckets"] for s in studies),
                classified_bars=classified,unavailable_bars=total-classified,
                range_n=range_n,range_share=range_n/classified if classified else None,
                edge_n=edge_n,edge_retained=sum(states[k]["retained"] for k in EDGES),
                edge_path_fraction=sum(states[k]["eligible"] for k in EDGES)/edge_n if edge_n else None,
                states=states,runs=run_summary)


def checks(monthly,pooled):
    return dict(monthly_edges=all(v["edge_retained"]>=POLICY["minimum_monthly_edges"] for v in monthly.values()),
                monthly_availability=all((v["edge_path_fraction"] or 0)>=POLICY["minimum_path_fraction"]
                                         for v in monthly.values()),
                pooled_each_edge=all(pooled["states"][k]["retained"]>=POLICY["minimum_pooled_each_edge"]
                                     for k in EDGES))


def report(source,structural):
    gates=structural["data_gates"]
    meta=dict(schema=1,policy=POLICY,data_gates=gates,months_requested=list(structure.MONTHS),
              observed_development_only=True,ground_truth_available=False,
              returns_calculated=False,actual_trades=False,price_series_exported=False,automatic_promotion=False)
    if set(gates)!=set(structure.MONTHS):
        raise ValueError("Incomplete native data gates")
    if not all(g["pass_gate"] for g in gates.values()):
        return dict(**meta,status="DATA_INADEQUATE",monthly=None,pooled=None,checks=None)
    studies={m:study(source.minutes[m]) for m in structure.MONTHS}
    monthly={m:summarize([v]) for m,v in studies.items()}
    pooled=summarize(list(studies.values()))
    result=checks(monthly,pooled)
    return dict(**meta,status="FEASIBLE_FOR_EDGE_STUDY_ONLY" if all(result.values()) else "INCONCLUSIVE",
                monthly=monthly,pooled=pooled,checks=result)


def markdown(result):
    lines=["","## MVP-02E-08C-01 — trading-range recognition","",f"Status: **{result['status']}**.",
           "Descriptive causal proxy; no trades, returns or human ground truth."]
    if result["pooled"] is None:
        return lines+["All metrics suppressed because strict native gate failed."]
    def fmt(x):
        return "N/A" if x is None else f"{100*x:.2f}%"
    lines+=["","| Month | Range share | Low retained | High retained | Edge coverage |",
            "| --- | ---: | ---: | ---: | ---: |"]
    for m,v in [*result["monthly"].items(),("pooled",result["pooled"])]:
        lines.append(f"| {m} | {fmt(v['range_share'])} | {v['states']['RANGE_LOW']['retained']} | {v['states']['RANGE_HIGH']['retained']} | {fmt(v['edge_path_fraction'])} |")
    return lines+["","No automatic advancement. OTHER is not a trend label."]
