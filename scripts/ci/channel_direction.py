"""08B-02: conditional direction of existing channel states, not trades."""
import math
from collections import Counter
from datetime import date, timedelta
from statistics import fmean, median

import market_structure as structure
import tight_channel as tc

POLICY = dict(horizon_bars=6, bootstrap_seed=20261215, replicates=10000,
              minimum_monthly_oriented=30, minimum_direction=30,
              minimum_positive_months=3, max_undefined_fraction=.05,
              normalization="same_12_bar_full_range")


def response(window, a, z):
    """Both executable-side responses to the same fixed horizon, spread included."""
    side = (window[-1].close > window[0].close) - (window[-1].close < window[0].close)
    scale = max(b.high for b in window)-min(b.low for b in window)
    if not side or scale<=0:
        return None
    if not all(math.isfinite(x) for x in (a.bid,a.ask,z.bid,z.ask)) or not (0<a.bid<=a.ask and 0<z.bid<=z.ask):
        raise ValueError("Invalid audited endpoint quote")
    raw = side*(z.bid-a.bid)/scale
    continuation = (z.bid-a.ask if side==1 else a.bid-z.ask)/scale
    reversal = (a.bid-z.ask if side==1 else z.bid-a.ask)/scale
    return dict(raw=raw,continuation=continuation,reversal=reversal,
                continuation_stress=2*continuation-raw,
                reversal_stress=2*reversal+raw)


def study(minutes, original):
    bars, quotes, partial = structure.complete_bars(minutes,300)
    states = tc.labels(bars)
    h = POLICY["horizon_bars"]
    retained,eligible,rows=Counter(),Counter(),[]
    endpoint=-1
    for i,(bar,state) in enumerate(zip(bars,states)):
        if state is None or i+h>=len(bars) or bars[i+h].t-bar.t!=h*300:
            continue
        start,end=bar.t+300,bar.t+300+h*300
        a,z=quotes.get(start),quotes.get(end)
        if (a is None or z is None or
                not 0<=a.quote_msc-start*1000<60000 or
                not 0<=z.quote_msc-end*1000<60000):
            continue
        eligible[state]+=1
        if a.quote_msc<endpoint:
            continue
        retained[state]+=1
        endpoint=z.quote_msc
        value=response(bars[i-11:i+1],a,z)
        rows.append(dict(state=state,t=bar.t,value=value))
    if (len(bars)!=original["complete_bars"] or partial!=original["partial_buckets"]
            or any(retained[k]!=original["states"][k]["retained"] or
                   eligible[k]!=original["states"][k]["eligible"] for k in tc.STATES)):
        raise ValueError("30-minute sample inventory mismatch")
    return rows


def summary(rows):
    selected=[r["value"] for r in rows if r["value"] is not None]
    n=len(selected)
    result=dict(retained=len(rows),oriented=n,unoriented=len(rows)-n)
    for k in ("raw","continuation","reversal","continuation_stress","reversal_stress"):
        values=[x[k] for x in selected]
        result["mean_"+k]=fmean(values) if n else None
        if k in ("continuation","reversal"):
            result["median_"+k]=median(values) if n else None
            result["positive_share_"+k]=sum(x>0 for x in values)/n if n else None
    return result


def summarize(rows):
    return {k:summary([r for r in rows if r["state"] in (tc.NARROW if k=="TIGHT" else (k,))])
            for k in (*tc.STATES,"TIGHT")}


def week_index(t):
    return (t//86400+3)//7


def bootstrap(studies):
    import numpy as np
    rng=np.random.default_rng(POLICY["bootstrap_seed"])
    n=POLICY["replicates"]
    total=np.zeros((n,4))
    for month in structure.MONTHS:
        left=date.fromisoformat(month+"-01")
        right=(left.replace(day=28)+timedelta(days=4)).replace(day=1)
        epoch=date(1970,1,1)
        lo=week_index((left-epoch).days*86400)
        hi=week_index((right-epoch).days*86400-1)
        clusters=np.zeros((hi-lo+1,4))
        for row in studies[month]:
            if row["value"] is None:
                continue
            j=0 if row["state"] in tc.NARROW else 2
            w=week_index(row["t"])-lo
            if not 0<=w<len(clusters):
                raise ValueError("Sample outside frozen month")
            clusters[w,j:j+2]+=[row["value"]["continuation"],1]
        total+=clusters[rng.integers(0,len(clusters),size=(n,len(clusters)))].sum(axis=1)
    good=total[:,1]>0
    both=good&(total[:,3]>0)
    mean=total[good,0]/total[good,1]
    difference=total[both,0]/total[both,1]-total[both,2]/total[both,3]
    out={}
    for k,x in (("mean",mean),("difference",difference)):
        defined=len(x)>0 and (n-len(x))/n<=POLICY["max_undefined_fraction"]
        out[k]=dict(undefined=n-len(x),defined=defined,
                    lower=float(np.quantile(x,.05)) if defined else None,
                    interval95=np.quantile(x,[.025,.975]).tolist() if defined else None)
    return out


def decision(monthly,pooled,boot,feasible):
    adequate=dict(original_feasibility=feasible,
                  monthly_tight=all(v["TIGHT"]["oriented"]>=POLICY["minimum_monthly_oriented"] for v in monthly.values()),
                  monthly_other=all(v["OTHER"]["oriented"]>=POLICY["minimum_monthly_oriented"] for v in monthly.values()),
                  pooled_directions=all(pooled[k]["oriented"]>=POLICY["minimum_direction"] for k in tc.NARROW),
                  bootstrap=all(x["defined"] for x in boot.values()))
    if not all(adequate.values()):
        return dict(adequacy=adequate,checks=None,verdict="INCONCLUSIVE")
    tight,other=pooled["TIGHT"],pooled["OTHER"]
    key="mean_continuation"
    checks=dict(pooled_positive=tight[key]>0,pooled_better_reference=tight[key]>other[key],
                pooled_better_reversal=tight[key]>tight["mean_reversal"],
                positive_directions=all(pooled[k][key]>0 for k in tc.NARROW),
                positive_stress_directions=all(pooled[k]["mean_continuation_stress"]>0 for k in tc.NARROW),
                positive_months=sum(v["TIGHT"][key]>0 for v in monthly.values())>=POLICY["minimum_positive_months"],
                better_months=sum(v["TIGHT"][key]>v["OTHER"][key] for v in monthly.values())>=POLICY["minimum_positive_months"],
                lower_bounds=all(v["lower"]>0 for v in boot.values()))
    return dict(adequacy=adequate,checks=checks,
                verdict="DIRECTIONAL_RESEARCH_LEAD_ONLY" if all(checks.values()) else "DO_NOT_ADVANCE")


def report(source,structural,horizons):
    gates=structural["data_gates"]
    meta=dict(schema=1,policy=POLICY,classifier_policy=tc.POLICY,data_gates=gates,
              months_requested=list(structure.MONTHS),observed_development_only=True,
              actual_trades=False,price_series_exported=False,automatic_promotion=False)
    if set(gates)!=set(structure.MONTHS):
        raise ValueError("Incomplete native gate inventory")
    if not all(g["pass_gate"] for g in gates.values()):
        return dict(**meta,status="DATA_INADEQUATE",monthly=None,pooled=None,bootstrap=None,decision=None)
    primary=horizons["horizons"]["30"]["monthly"]
    studies={m:study(source.minutes[m],primary[m]) for m in structure.MONTHS}
    monthly={m:summarize(rows) for m,rows in studies.items()}
    pooled=summarize([r for rows in studies.values() for r in rows])
    boot=bootstrap(studies)
    verdict=decision(monthly,pooled,boot,horizons["status"]=="FEASIBLE_FOR_DIRECTIONAL_STUDY_ONLY")
    return dict(**meta,status=verdict["verdict"],inventory_parity=True,monthly=monthly,
                pooled=pooled,bootstrap=boot,decision=verdict)


def markdown(result):
    lines=["","## MVP-02E-08B-02 — conditional tight-channel direction","",
           f"Status: **{result['status']}**.",
           "30-minute native bid/ask responses normalized by the prior 12-bar range, not trades."]
    if result["pooled"] is None:
        return lines+["All metrics suppressed because strict native gate failed."]
    def fmt(x):
        return "N/A" if x is None else f"{x:.5f}"
    lines+=["","| Month/state | Oriented | Continuation | Reversal | Double spread |",
            "| --- | ---: | ---: | ---: | ---: |"]
    for month,states in [*result["monthly"].items(),("pooled",result["pooled"])]:
        for state,v in states.items():
            lines.append(f"| {month}/{state} | {v['oriented']} | {fmt(v['mean_continuation'])} | {fmt(v['mean_reversal'])} | {fmt(v['mean_continuation_stress'])} |")
    return lines+["","OTHER is a directional reference, not a range classification. No automatic advancement."]
