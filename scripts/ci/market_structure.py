"""06B-02: descriptive market structure using audited native bid/ask history.

No strategy selection, generated ticks, raw price export or order calls.
"""
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from itertools import groupby
import math
import random
from statistics import fmean, median

MONTHS=("2026-08","2026-09","2026-10","2026-11")
STATES=("range","transition","trend")
VOLATILITY=("contracting","stable","expanding")
POLICY=dict(timeframe_seconds=900,efficiency_bars=20,range_max=.25,trend_min=.45,
            volatility_bars=20,contracting_below=.75,expanding_above=1.25,
            scale_bars=14,horizon_bars=8,minimum_oriented_per_state_month=30,
            bootstrap_replicates=10000,bootstrap_seed=20261214,max_undefined=.05)


@dataclass(frozen=True)
class Minute:
    t: int
    open: float
    high: float
    low: float
    close: float
    quote_msc: int
    bid: float
    ask: float


@dataclass(frozen=True)
class Bar:
    t: int
    open: float
    high: float
    low: float
    close: float


def expected_dates():
    current=date(2026,8,1)
    while current<date(2026,12,1):
        yield current.isoformat()
        current+=timedelta(days=1)


def native_day_ok(row):
    return (row["rate_error"] is None and row["tick_error"] is None
            and row["ticks"]==row["valid_ticks"]
            and row["bars"]==row["covered_minutes"]==row["ohlc_compared"]==row["ohlc_matching"]
            and not any(row[k] for k in ("invalid_bars","out_of_range_ticks","out_of_range_bars",
                        "unordered_ticks","unordered_bars","duplicate_bar_times","tick_only_minutes",
                        "ohlc_mismatched","ohlc_skipped_order")))


def native_minutes(rates,ticks):
    """Only call after strict day quality and same-feed M1 parity pass."""
    import numpy as np
    if not len(rates):
        return []
    rt=rates["time"].astype(np.int64)
    ts=ticks["time_msc"].astype(np.int64)
    tm,first=np.unique((ts//60000)*60,return_index=True)
    if not np.array_equal(rt,tm):
        raise ValueError("Native minute/quote identity mismatch after audit")
    return [Minute(int(rt[i]),*(float(rates[k][i]) for k in ("open","high","low","close")),
                   int(ts[j]),float(ticks["bid"][j]),float(ticks["ask"][j]))
            for i,j in enumerate(first)]


def complete_bars(minutes, seconds=900):
    if seconds not in (300,900):
        raise ValueError("Unsupported chart interval")
    if any(b.t<=a.t for a,b in zip(minutes,minutes[1:])):
        raise ValueError("Nonchronological minute inventory")
    quotes={m.t:m for m in minutes}
    bars=[]
    partial=0
    for start,group in groupby(minutes,key=lambda m:(m.t//seconds)*seconds):
        rows=list(group)
        if [m.t for m in rows]!=list(range(start,start+seconds,60)):
            partial+=1
            continue
        bars.append(Bar(start,rows[0].open,max(m.high for m in rows),
                        min(m.low for m in rows),rows[-1].close))
    return bars,quotes,partial


def efficiency(closes):
    path=sum(abs(b-a) for a,b in zip(closes,closes[1:]))
    return min(1.,abs(closes[-1]-closes[0])/path) if path else 0.


def classify(er):
    if er<=POLICY["range_max"]:
        return "range"
    return "trend" if er>=POLICY["trend_min"] else "transition"


def volatility(ratio):
    if ratio<POLICY["contracting_below"]:
        return "contracting"
    return "expanding" if ratio>POLICY["expanding_above"] else "stable"


def features(bars):
    """Only current and past bars are consumed at every index."""
    result=[]
    trs=[]
    start=0
    for i,b in enumerate(bars):
        if i==0 or b.t-bars[i-1].t!=900:
            start=i
            trs.append(None)
        else:
            c=bars[i-1].close
            trs.append(max(b.high-b.low,abs(b.high-c),abs(b.low-c)))
        if i-start<20:
            result.append(None)
            continue
        closes=[x.close for x in bars[i-20:i+1]]
        er=efficiency(closes)
        delta=closes[-1]-closes[0]
        direction=int(delta>0)-int(delta<0)
        scale=fmean(trs[i-13:i+1])
        ratio=None
        if i-start>=40:
            old=fmean(trs[i-39:i-19])
            if old>0:
                ratio=fmean(trs[i-19:i+1])/old
        result.append(dict(state=classify(er),direction=direction,efficiency=er,
                           scale=scale,volatility_ratio=ratio,
                           volatility=volatility(ratio) if ratio is not None else None))
    return result


def quote_response(bars,quotes,i,f):
    if f["scale"]<=0 or i+8>=len(bars):
        return None
    b=bars[i]
    future=bars[i+1:i+9]
    if any(x.t!=b.t+900*k for k,x in enumerate(future,1)):
        return None
    entry_time=b.t+900
    exit_time=entry_time+7200
    a,z=quotes.get(entry_time),quotes.get(exit_time)
    if a is None or z is None:
        return None
    ad=a.quote_msc-entry_time*1000
    zd=z.quote_msc-exit_time*1000
    if not (0<=ad<60000 and 0<=zd<60000):
        raise ValueError("Invalid boundary quote delay")
    scale=f["scale"]
    delta=(z.bid-a.bid)/scale
    result=dict(t=b.t,entry=a.quote_msc,end=z.quote_msc,state=f["state"],
                direction=f["direction"],absolute_atr=abs(delta),
                future_efficiency=efficiency([b.close]+[x.close for x in future]),
                entry_delay_ms=ad,exit_delay_ms=zd,raw=None,continuation=None,
                reversal=None,continuation_stress=None,reversal_stress=None)
    side=f["direction"]
    if side:
        raw=side*delta
        buy=(z.bid-a.ask)/scale
        sell=(a.bid-z.ask)/scale
        cont,rev=(buy,sell) if side==1 else (sell,buy)
        result.update(raw=raw,continuation=cont,reversal=rev,
                      continuation_stress=2*cont-raw,reversal_stress=2*rev+raw)
    return result


def nonoverlap(rows):
    retained=[]
    for row in rows:
        if not retained or row["entry"]>=retained[-1]["end"]:
            retained.append(row)
    return retained


def mean(values):
    return fmean(values) if values else None


def state_stats(rows):
    counts=Counter(r["state"] for r in rows)
    transitions={s:Counter() for s in STATES}
    lengths={s:[] for s in STATES}
    previous=None
    run=0
    for row in rows:
        adjacent=bool(previous and previous["month"]==row["month"] and row["t"]-previous["t"]==900)
        if adjacent:
            transitions[previous["state"]][row["state"]]+=1
        if adjacent and previous["state"]==row["state"]:
            run+=1
        else:
            if previous:
                lengths[previous["state"]].append(run)
            run=1
        previous=row
    if previous:
        lengths[previous["state"]].append(run)
    total=len(rows)
    states={}
    for s in STATES:
        cohort=[r for r in rows if r["state"]==s]
        n=counts[s]
        outgoing=sum(transitions[s].values())
        v=Counter(r["volatility"] or "unavailable" for r in cohort)
        states[s]=dict(n=n,share=n/total if total else None,
                       mean_er=mean([r["efficiency"] for r in cohort]),
                       direction_counts={k:sum(r["direction"]==d for r in cohort)
                                         for k,d in (("up",1),("down",-1),("flat",0))},
                       volatility_counts={k:v[k] for k in (*VOLATILITY,"unavailable")},
                       runs=len(lengths[s]),median_run_bars=median(lengths[s]) if lengths[s] else None,
                       mean_run_bars=mean(lengths[s]),
                       transitions={k:transitions[s][k] for k in STATES},
                       transition_probabilities={k:transitions[s][k]/outgoing if outgoing else None for k in STATES})
    v=Counter(r["volatility"] or "unavailable" for r in rows)
    return dict(classified_bars=total,states=states,
                volatility_counts={k:v[k] for k in (*VOLATILITY,"unavailable")})


def outcome_stats(rows):
    result={}
    for s in STATES:
        cohort=[r for r in rows if r["state"]==s]
        oriented=[r for r in cohort if r["raw"] is not None]
        item=dict(n=len(cohort),oriented_n=len(oriented),
                  mean_absolute_atr=mean([r["absolute_atr"] for r in cohort]),
                  mean_future_efficiency=mean([r["future_efficiency"] for r in cohort]))
        for k in ("raw","continuation","reversal","continuation_stress","reversal_stress"):
            item["mean_"+k]=mean([r[k] for r in oriented])
        for k in ("continuation","reversal"):
            values=[r[k] for r in oriented]
            item["median_"+k]=median(values) if values else None
            item["positive_share_"+k]=sum(x>0 for x in values)/len(values) if values else None
        for k in ("entry_delay_ms","exit_delay_ms"):
            values=[r[k] for r in cohort]
            item["mean_"+k]=mean(values)
            item["max_"+k]=max(values,default=None)
        result[s]=item
    return result


def month_study(month,minutes):
    bars,quotes,partial=complete_bars(minutes)
    records,eligible=[],[]
    for i,f in enumerate(features(bars)):
        if f is None:
            continue
        records.append(dict(month=month,t=bars[i].t,**f))
        row=quote_response(bars,quotes,i,f)
        if row is not None:
            eligible.append(dict(month=month,**row))
    retained=nonoverlap(eligible)
    return dict(native_minutes=len(minutes),complete_bars=len(bars),partial_buckets=partial,
                records=records,eligible=eligible,retained=retained)


def summarize_studies(studies):
    states=[r for s in studies for r in s["records"]]
    eligible=[r for s in studies for r in s["eligible"]]
    retained=[r for s in studies for r in s["retained"]]
    summary=state_stats(states)
    summary.update(native_minutes=sum(s["native_minutes"] for s in studies),
                   complete_bars=sum(s["complete_bars"] for s in studies),
                   partial_buckets=sum(s["partial_buckets"] for s in studies),
                   eligible_outcomes=len(eligible),retained_outcomes=len(retained),
                   eligible_by_state={s:sum(r["state"]==s for r in eligible) for s in STATES},
                   outcomes=outcome_stats(retained))
    return summary


def monday(day):
    return day-timedelta(days=day.weekday())


def percentile(values,p):
    k=(len(values)-1)*p
    i=int(k)
    return values[i]+(values[min(i+1,len(values)-1)]-values[i])*(k-i)


def bootstrap_contrast(studies):
    """Common weekly resampling for both state means, stratified by month."""
    clusters=[]
    for month,study in studies.items():
        days=[date.fromisoformat(d) for d in expected_dates() if d.startswith(month)]
        weeks={monday(d):[0.,0,0.,0] for d in days}
        for row in study["retained"]:
            if row["raw"] is None or row["state"] not in ("trend","range"):
                continue
            day=datetime.fromtimestamp(row["t"],timezone.utc).date()
            cluster=weeks[monday(day)]
            k=0 if row["state"]=="trend" else 2
            cluster[k]+=row["raw"]
            cluster[k+1]+=1
        clusters.append(list(weeks.values()))
    rng=random.Random(POLICY["bootstrap_seed"])
    samples=[]
    for _ in range(POLICY["bootstrap_replicates"]):
        ts,tn,rs,rn=0.,0,0.,0
        for weeks in clusters:
            for _ in weeks:
                a,b,c,d=rng.choice(weeks)
                ts+=a
                tn+=b
                rs+=c
                rn+=d
        if tn and rn:
            samples.append(ts/tn-rs/rn)
    undefined=POLICY["bootstrap_replicates"]-len(samples)
    samples.sort()
    defined=bool(samples and undefined/POLICY["bootstrap_replicates"]<=POLICY["max_undefined"])
    return dict(replicates=POLICY["bootstrap_replicates"],undefined=undefined,
                lower=percentile(samples,.025) if defined else None,
                upper=percentile(samples,.975) if defined else None)


class Collector:
    def __init__(self):
        self.seen=set()
        self.bad_days=[]
        self.minutes={m:[] for m in MONTHS}

    def add_day(self,day,rates,ticks,row):
        key=day.isoformat()
        month=key[:7]
        if month not in MONTHS:
            return
        if key in self.seen:
            raise ValueError("Duplicate structure audit day")
        self.seen.add(key)
        if not native_day_ok(row):
            self.bad_days.append(key)
            return
        if row["bars"]:
            self.minutes[month].extend(native_minutes(rates,ticks))

    def finalize(self,monthly_audit):
        if self.seen!=set(expected_dates()):
            raise ValueError("Incomplete structure date inventory")
        gates={}
        for month in MONTHS:
            m=monthly_audit[month]
            bad=[d for d in self.bad_days if d.startswith(month)]
            strict=bool(m["quality_screen"] and m["bars"]>0 and m["bars"]==m["covered_minutes"]
                        and m["bars"]==m["ohlc_compared"]==m["ohlc_matching"]
                        and m["ticks"]==m["valid_ticks"] and not m["tick_only_minutes"]
                        and not bad and len(self.minutes[month])==m["bars"])
            gates[month]=dict(pass_gate=strict,bad_days=bad,native_m1=m["bars"],native_ticks=m["valid_ticks"],
                              original_quality_screen=m["quality_screen"])
        result=dict(schema=1,policy=POLICY,months_requested=list(MONTHS),days_requested=len(self.seen),
                    data_gates=gates,observed_development_only=True,price_series_exported=False,
                    holdout_approved=False,automatic_promotion=False)
        if not all(g["pass_gate"] for g in gates.values()):
            return dict(**result,status="DATA_INADEQUATE",monthly=None,pooled=None,bootstrap=None)
        studies={m:month_study(m,self.minutes[m]) for m in MONTHS}
        monthly={m:summarize_studies([s]) for m,s in studies.items()}
        pooled=summarize_studies(list(studies.values()))
        sample=all(m["outcomes"][s]["oriented_n"]>=POLICY["minimum_oriented_per_state_month"]
                   for m in monthly.values() for s in ("trend","range"))
        bootstrap=bootstrap_contrast(studies) if sample else None
        return dict(**result,status="DESCRIPTIVE_COMPLETE",monthly=monthly,pooled=pooled,
                    descriptive_sample_screen=sample,bootstrap=bootstrap)


def markdown(result):
    lines=["","## MVP-02E-06B-02 — native market structure","",f"Status: **{result['status']}**.",
           "Four observed development months; no trading or independent validation."]
    if result["pooled"] is None:
        lines+=["","Strict native data gate did not pass; structure statistics suppressed."]
        return lines
    def fmt(x):
        return "N/A" if x is None else f"{x:.4f}"
    lines+=["","| Month/state | Classified bars | Share % | Retained | Continuation ATR | Reversal ATR |",
            "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for month,m in [*result["monthly"].items(),("pooled",result["pooled"])]:
        for s in STATES:
            q=m["states"][s]
            o=m["outcomes"][s]
            share=None if q["share"] is None else 100*q["share"]
            lines.append(f"| {month}/{s} | {q['n']} | {fmt(share)} | {o['n']} | {fmt(o['mean_continuation'])} | {fmt(o['mean_reversal'])} |")
    lines+=["",f"Descriptive sample screen: {result['descriptive_sample_screen']}.",
            "Full transition, volatility, stress and uncertainty summaries are in market-structure.json.",
            "Quote responses are not trades or account returns; no automatic strategy promotion."]
    return lines
