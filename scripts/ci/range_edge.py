"""08C-02: fixed inward/outward native quote response at range edges."""
from collections import Counter
from decimal import Decimal
import math
from statistics import fmean, median

import market_structure as structure
import trading_range as tr
import channel_direction as cd

GROUPS=("RANGE_LOW","RANGE_HIGH","OTHER_LOW","OTHER_HIGH")
POLICY=dict(horizon_bars=6,minimum_monthly=30,minimum_side=30,minimum_positive_months=3,
            normalization="prior_21_bar_range",bootstrap_seed=cd.POLICY["bootstrap_seed"],
            replicates=cd.POLICY["replicates"],max_undefined_fraction=cd.POLICY["max_undefined_fraction"])


def geometry(window):
    """Reuse the exact prior range geometry, including for nonrange references."""
    lo=min(Decimal(str(b.low)) for b in window[:-1])
    hi=max(Decimal(str(b.high)) for b in window[:-1])
    close=Decimal(str(window[-1].close))
    if hi<=lo or not lo<=close<=hi:
        return None
    state=tr.zone(close,lo,hi)
    if state not in tr.EDGES:
        return None
    return state,float(hi-lo)


def response(side,width,a,z):
    if side not in (1,-1) or not math.isfinite(width) or width<=0:
        raise ValueError("Invalid edge orientation or scale")
    if not all(math.isfinite(x) for x in (a.bid,a.ask,z.bid,z.ask)) or not (0<a.bid<=a.ask and 0<z.bid<=z.ask):
        raise ValueError("Invalid audited quote")
    raw=side*(z.bid-a.bid)/width
    inward=(z.bid-a.ask if side==1 else a.bid-z.ask)/width
    outward=(a.bid-z.ask if side==1 else z.bid-a.ask)/width
    return dict(raw=raw,inward=inward,outward=outward,
                inward_stress=2*inward-raw,outward_stress=2*outward+raw)


def study(minutes,original):
    bars,quotes,partial=structure.complete_bars(minutes,300)
    states=tr.labels(bars)
    counts,eligible,retained=Counter(),Counter(),Counter()
    rows=[]
    endpoint=-1
    h=POLICY["horizon_bars"]
    for i,(bar,feature) in enumerate(zip(bars,states)):
        if feature is None:
            continue
        state=feature[0]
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
        if state=="RANGE_MID":
            continue
        edge=geometry(bars[i-21:i+1])
        if edge is None:
            if state in tr.EDGES:
                raise ValueError("Range edge geometry mismatch")
            continue
        zone,width=edge
        if state in tr.EDGES and (zone!=state or width!=feature[1]):
            raise ValueError("Frozen range boundary mismatch")
        group=zone if state in tr.EDGES else zone.replace("RANGE_","OTHER_")
        rows.append(dict(state=group,t=bar.t,value=response(1 if zone=="RANGE_LOW" else -1,width,a,z)))
    if (len(bars)!=original["complete_bars"] or partial!=original["partial_buckets"]
            or sum(counts.values())!=original["classified_bars"]
            or any(counts[k]!=original["states"][k]["n"] or eligible[k]!=original["states"][k]["eligible"]
                   or retained[k]!=original["states"][k]["retained"] for k in tr.STATES)):
        raise ValueError("Frozen range sample inventory mismatch")
    if sum(r["state"].startswith("RANGE_") for r in rows)!=original["edge_retained"]:
        raise ValueError("Incomplete edge responses")
    return dict(rows=rows,retained=dict(retained))


def summarize(studies):
    rows=[r for s in studies for r in s["rows"]]
    result={}
    for group in (*GROUPS,"RANGE","REFERENCE"):
        chosen=[r["value"] for r in rows if (r["state"]==group or
                 (group=="RANGE" and r["state"].startswith("RANGE_")) or
                 (group=="REFERENCE" and r["state"].startswith("OTHER_")))]
        n=len(chosen)
        out=dict(n=n)
        for key in ("raw","inward","outward","inward_stress","outward_stress"):
            v=[x[key] for x in chosen]
            out["mean_"+key]=fmean(v) if n else None
            if key in ("inward","outward"):
                out["median_"+key]=median(v) if n else None
                out["positive_share_"+key]=sum(x>0 for x in v)/n if n else None
        result[group]=out
    result["excluded"]=dict(range_mid=sum(s["retained"].get("RANGE_MID",0) for s in studies),
                          other_not_edge=sum(s["retained"].get("OTHER",0) for s in studies)-result["REFERENCE"]["n"])
    return result


def bootstrap(studies):
    # Map to the existing shared calendar-week bootstrap implementation.
    return cd.bootstrap({m:[dict(state="TIGHT_UP" if r["state"].startswith("RANGE_") else "OTHER",
                                 t=r["t"],value={"continuation":r["value"]["inward"]})
                            for r in s["rows"]] for m,s in studies.items()})


def decision(monthly,pooled,boot,feasible):
    adequate=dict(original_feasibility=feasible,
                  monthly_range=all(v["RANGE"]["n"]>=POLICY["minimum_monthly"] for v in monthly.values()),
                  monthly_reference=all(v["REFERENCE"]["n"]>=POLICY["minimum_monthly"] for v in monthly.values()),
                  pooled_sides=all(pooled[k]["n"]>=POLICY["minimum_side"] for k in GROUPS),
                  bootstrap=all(v["defined"] for v in boot.values()))
    if not all(adequate.values()):
        return dict(adequacy=adequate,checks=None,verdict="INCONCLUSIVE")
    key="mean_inward"
    ran,ref=pooled["RANGE"],pooled["REFERENCE"]
    checks=dict(pooled_positive=ran[key]>0,pooled_better_reference=ran[key]>ref[key],
                pooled_better_outward=ran[key]>ran["mean_outward"],
                positive_sides=all(pooled[k][key]>0 for k in tr.EDGES),
                positive_stress_sides=all(pooled[k]["mean_inward_stress"]>0 for k in tr.EDGES),
                positive_months=sum(v["RANGE"][key]>0 for v in monthly.values())>=POLICY["minimum_positive_months"],
                better_months=sum(v["RANGE"][key]>v["REFERENCE"][key] for v in monthly.values())>=POLICY["minimum_positive_months"],
                lower_bounds=all(v["lower"]>0 for v in boot.values()))
    return dict(adequacy=adequate,checks=checks,
                verdict="EDGE_RESEARCH_LEAD_ONLY" if all(checks.values()) else "DO_NOT_ADVANCE")


def report(source,structural,original):
    gates=structural["data_gates"]
    meta=dict(schema=1,policy=POLICY,classifier_policy=tr.POLICY,data_gates=gates,
              months_requested=list(structure.MONTHS),observed_development_only=True,
              actual_trades=False,price_series_exported=False,automatic_promotion=False)
    if set(gates)!=set(structure.MONTHS):
        raise ValueError("Incomplete native gates")
    if not all(g["pass_gate"] for g in gates.values()):
        return dict(**meta,status="DATA_INADEQUATE",monthly=None,pooled=None,bootstrap=None,decision=None)
    studies={m:study(source.minutes[m],original["monthly"][m]) for m in structure.MONTHS}
    monthly={m:summarize([v]) for m,v in studies.items()}
    pooled=summarize(list(studies.values()))
    boot=bootstrap(studies)
    verdict=decision(monthly,pooled,boot,original["status"]=="FEASIBLE_FOR_EDGE_STUDY_ONLY")
    return dict(**meta,status=verdict["verdict"],inventory_parity=True,monthly=monthly,
                pooled=pooled,bootstrap=boot,decision=verdict)


def markdown(result):
    lines=["","## MVP-02E-08C-02 — range edge response","",f"Status: **{result['status']}**.",
           "30-minute native bid/ask responses normalized by preceding range width, not actual trades."]
    if result["pooled"] is None:
        return lines+["All metrics suppressed because strict native gate failed."]
    def fmt(x):
        return "N/A" if x is None else f"{x:.5f}"
    lines+=["","| Month/group | Samples | Inward | Outward | Inward double spread |",
            "| --- | ---: | ---: | ---: | ---: |"]
    for m,groups in [*result["monthly"].items(),("pooled",result["pooled"])]:
        for k in (*GROUPS,"RANGE","REFERENCE"):
            v=groups[k]
            lines.append(f"| {m}/{k} | {v['n']} | {fmt(v['mean_inward'])} | {fmt(v['mean_outward'])} | {fmt(v['mean_inward_stress'])} |")
    return lines+["","Reference uses nonrange edge geometry; no matching beyond fixed geometry and horizon. No automatic advancement."]
