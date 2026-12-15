"""08B-01: descriptive causal state labels; no entries or future returns."""
import math
from collections import Counter
from decimal import Decimal
from statistics import median

import market_structure as structure

STATES = ("TIGHT_UP", "TIGHT_DOWN", "OTHER")
NARROW = STATES[:2]
POLICY = dict(seconds=300, lookback_bars=12, minimum_advances=8,
              max_nonadvancing_run=2, adverse_range_fraction="1/3",
              feasibility_horizon_bars=24, minimum_monthly_retained=30,
              minimum_path_fraction=.85, minimum_pooled_per_direction=30)


def classify(window):
    """Use only the supplied 12 closed bars; None means unavailable."""
    if len(window) != POLICY["lookback_bars"]:
        return None
    if any(b.t%300 or not all(math.isfinite(x) for x in (b.open,b.high,b.low,b.close))
           or not (0 < b.low <= b.open <= b.high and b.low <= b.close <= b.high)
           for b in window):
        return None
    if any(b.t-a.t != 300 for a,b in zip(window,window[1:])):
        return None
    side = (window[-1].close > window[0].close) - (window[-1].close < window[0].close)
    if not side:
        return "OTHER"
    # Decimal conversion prevents binary rounding of exact price-grid boundaries.
    high = [Decimal(str(b.high)) for b in window]
    low = [Decimal(str(b.low)) for b in window]
    width = max(high)-min(low)
    if width <= 0:
        return "OTHER"
    advances = run = longest = 0
    peak = high[0] if side == 1 else low[0]
    adverse = Decimal(0)
    for i in range(1,len(window)):
        if side*(window[i].close-window[i-1].close)>0:
            advances += 1
            run = 0
        else:
            run += 1
            longest = max(longest,run)
        if side == 1:
            adverse = max(adverse,peak-low[i])
            peak = max(peak,high[i])
        else:
            adverse = max(adverse,high[i]-peak)
            peak = min(peak,low[i])
    if (advances < POLICY["minimum_advances"] or longest > POLICY["max_nonadvancing_run"]
            or 3*adverse > width):
        return "OTHER"
    return "TIGHT_UP" if side == 1 else "TIGHT_DOWN"


def labels(bars):
    n = POLICY["lookback_bars"]
    return [classify(bars[i-n+1:i+1]) if i>=n-1 else None
            for i in range(len(bars))]


def study(minutes):
    bars, quotes, partial = structure.complete_bars(minutes,300)
    return inventory(bars,quotes,partial,labels(bars),POLICY["feasibility_horizon_bars"])


def inventory(bars,quotes,partial,states,h):
    if h not in (3,6,12,24) or len(bars)!=len(states):
        raise ValueError("Invalid channel inventory inputs")
    counts, eligible, retained = Counter(), Counter(), Counter()
    transitions = {state:Counter() for state in STATES}
    runs = {state:[] for state in STATES}
    previous = None
    run = 0
    last_endpoint = -1
    for i,(bar,state) in enumerate(zip(bars,states)):
        adjacent = i>0 and bar.t-bars[i-1].t==300
        if previous is not None and state is not None and adjacent:
            transitions[previous][state] += 1
        if previous is not None and state==previous and adjacent:
            run += 1
        else:
            if previous is not None:
                runs[previous].append(run)
            run = 1 if state is not None else 0
        previous = state
        if state is None:
            continue
        counts[state] += 1
        # The following checks are ONLY a future sample inventory, not inputs to labels.
        if i+h>=len(bars) or bars[i+h].t-bar.t!=h*300:
            continue
        start, end = bar.t+300,bar.t+300+h*300
        a,z = quotes.get(start),quotes.get(end)
        if (a is None or z is None or
                not 0<=a.quote_msc-start*1000<60000 or
                not 0<=z.quote_msc-end*1000<60000):
            continue
        eligible[state] += 1
        if a.quote_msc>=last_endpoint:
            retained[state] += 1
            last_endpoint = z.quote_msc
    if previous is not None:
        runs[previous].append(run)
    return dict(complete_bars=len(bars),partial_buckets=partial,counts=counts,
                eligible=eligible,retained=retained,transitions=transitions,runs=runs)


def summarize(studies):
    total = sum(s["complete_bars"] for s in studies)
    classified = sum(sum(s["counts"].values()) for s in studies)
    output = {}
    for state in STATES:
        n = sum(s["counts"][state] for s in studies)
        eligible = sum(s["eligible"][state] for s in studies)
        retained = sum(s["retained"][state] for s in studies)
        transitions = {k:sum(s["transitions"][state][k] for s in studies) for k in STATES}
        outgoing = sum(transitions.values())
        lengths = [x for s in studies for x in s["runs"][state]]
        output[state] = dict(n=n,share=n/classified if classified else None,
                            eligible=eligible,retained=retained,
                            path_fraction=eligible/n if n else None,
                            transitions=transitions,
                            same_state_next_bar=transitions[state]/outgoing if outgoing else None,
                            observed_runs=len(lengths),
                            median_run_bars=median(lengths) if lengths else None,
                            max_run_bars=max(lengths,default=None))
    narrow_n = sum(output[k]["n"] for k in NARROW)
    narrow_eligible = sum(output[k]["eligible"] for k in NARROW)
    return dict(complete_bars=total,partial_buckets=sum(s["partial_buckets"] for s in studies),
                classified_bars=classified,unavailable_bars=total-classified,
                states=output,narrow_n=narrow_n,
                narrow_path_fraction=narrow_eligible/narrow_n if narrow_n else None,
                narrow_retained=sum(output[k]["retained"] for k in NARROW))


def report(source, structural):
    gates = structural["data_gates"]
    meta = dict(schema=1,policy=POLICY,months_requested=list(structure.MONTHS),data_gates=gates,
                observed_development_only=True,ground_truth_available=False,
                returns_calculated=False,actual_trades=False,price_series_exported=False,
                automatic_promotion=False)
    if set(gates)!=set(structure.MONTHS):
        raise ValueError("Incomplete tight-channel gate inventory")
    if not all(g["pass_gate"] for g in gates.values()):
        return dict(**meta,status="DATA_INADEQUATE",monthly=None,pooled=None,checks=None)
    studies = {m:study(source.minutes[m]) for m in structure.MONTHS}
    monthly = {m:summarize([s]) for m,s in studies.items()}
    pooled = summarize(list(studies.values()))
    checks = dict(monthly_retained=all(v["narrow_retained"]>=POLICY["minimum_monthly_retained"]
                                     for v in monthly.values()),
                  monthly_availability=all((v["narrow_path_fraction"] or 0)>=POLICY["minimum_path_fraction"]
                                           for v in monthly.values()),
                  pooled_directions=all(pooled["states"][k]["retained"]>=POLICY["minimum_pooled_per_direction"]
                                        for k in NARROW))
    return dict(**meta,status="FEASIBLE_FOR_DIRECTIONAL_STUDY_ONLY" if all(checks.values()) else "INCONCLUSIVE",
                monthly=monthly,pooled=pooled,checks=checks)


def markdown(result):
    lines=["","## MVP-02E-08B-01 — tight-channel state prototype","",f"Status: **{result['status']}**.",
           "Descriptive Brooks-inspired proxy; no ground truth, trades or returns."]
    if result["pooled"] is None:
        return lines+["All metrics suppressed because strict native gate failed."]
    def fmt(x):
        return "N/A" if x is None else f"{100*x:.2f}%"
    lines+=["","| Month/state | Classified | Share | Median run bars | Same-state next | Feasible retained |",
             "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for m,v in [*result["monthly"].items(),("pooled",result["pooled"])]:
        for state,s in v["states"].items():
            lines.append(f"| {m}/{state} | {s['n']} | {fmt(s['share'])} | {s['median_run_bars']} | {fmt(s['same_state_next_bar'])} | {s['retained']} |")
    return lines+["","No entry rule, accuracy or predictive-power claim; OTHER is not a range label."]


HORIZON_POLICY = dict(primary_minutes=30, diagnostic_minutes=[15,60,120],
                      horizons_minutes=[15,30,60,120],
                      minimum_monthly_retained=POLICY["minimum_monthly_retained"],
                      minimum_path_fraction=POLICY["minimum_path_fraction"],
                      minimum_pooled_per_direction=POLICY["minimum_pooled_per_direction"])


def survival(bars, states, h):
    """Same rolling label at every future close, conditional on observable follow-up."""
    out = {k:dict(started=0,observable=0,survived=0,censored=0) for k in NARROW}
    for i,state in enumerate(states):
        if state not in NARROW:
            continue
        q = out[state]
        q["started"] += 1
        if (i+h>=len(bars) or bars[i+h].t-bars[i].t!=h*300
                or any(x is None for x in states[i+1:i+h+1])):
            q["censored"] += 1
            continue
        q["observable"] += 1
        q["survived"] += int(all(x==state for x in states[i+1:i+h+1]))
    return out


def summarize_survival(items):
    result = {}
    for k in NARROW:
        q = {field:sum(item[k][field] for item in items)
             for field in ("started","observable","survived","censored")}
        q["survival_fraction"] = q["survived"]/q["observable"] if q["observable"] else None
        result[k] = q
    return result


def horizon_checks(monthly, pooled):
    return dict(monthly_retained=all(v["narrow_retained"]>=HORIZON_POLICY["minimum_monthly_retained"]
                                     for v in monthly.values()),
                monthly_availability=all((v["narrow_path_fraction"] or 0)>=HORIZON_POLICY["minimum_path_fraction"]
                                         for v in monthly.values()),
                pooled_directions=all(pooled["states"][k]["retained"]>=HORIZON_POLICY["minimum_pooled_per_direction"]
                                      for k in NARROW))


def horizon_report(source, structural, original):
    gates = structural["data_gates"]
    meta = dict(schema=1,policy=HORIZON_POLICY,months_requested=list(structure.MONTHS),
                classifier_policy=POLICY,data_gates=gates,observed_development_only=True,
                returns_calculated=False,actual_trades=False,price_series_exported=False,
                automatic_promotion=False)
    if set(gates)!=set(structure.MONTHS):
        raise ValueError("Incomplete horizon data gate")
    if not all(g["pass_gate"] for g in gates.values()):
        return dict(**meta,status="DATA_INADEQUATE",horizons=None,primary_checks=None,original_parity=None)
    prepared = {}
    for m in structure.MONTHS:
        bars,quotes,partial = structure.complete_bars(source.minutes[m],300)
        prepared[m] = (bars,quotes,partial,labels(bars))
    horizons = {}
    for minutes in HORIZON_POLICY["horizons_minutes"]:
        h = minutes//5
        samples = {m:inventory(*p,h) for m,p in prepared.items()}
        survival_rows = {m:survival(p[0],p[3],h) for m,p in prepared.items()}
        monthly = {m:summarize([v]) for m,v in samples.items()}
        pooled = summarize(list(samples.values()))
        # State counts must remain identical at every horizon.
        if any(monthly[m]["classified_bars"]!=original["monthly"][m]["classified_bars"]
               or any(monthly[m]["states"][k]["n"]!=original["monthly"][m]["states"][k]["n"]
                      for k in STATES) for m in structure.MONTHS):
            raise ValueError("Horizon changed state occupancy")
        horizons[str(minutes)] = dict(monthly=monthly,pooled=pooled,
                 survival_monthly={m:summarize_survival([v]) for m,v in survival_rows.items()},
                 survival_pooled=summarize_survival(list(survival_rows.values())))
    original_parity = (horizons["120"]["monthly"]==original["monthly"] and
                       horizons["120"]["pooled"]==original["pooled"])
    if not original_parity:
        raise ValueError("Original 120-minute inventory regression")
    primary = horizons[str(HORIZON_POLICY["primary_minutes"])]
    checks = horizon_checks(primary["monthly"],primary["pooled"])
    return dict(**meta,status="FEASIBLE_FOR_DIRECTIONAL_STUDY_ONLY" if all(checks.values()) else "INCONCLUSIVE",
                horizons=horizons,primary_checks=checks,original_parity=original_parity)


def horizon_markdown(result):
    lines=["","## MVP-02E-08B-01B — tight-channel horizon feasibility","",
           f"Status: **{result['status']}**. Primary 30 minutes; others descriptive only.",
           "No returns calculated or holding period selected."]
    if result["horizons"] is None:
        return lines+["All metrics suppressed because strict native gate failed."]
    lines+=["","| Horizon (minutes) | Aug | Sep | Oct | Nov | Pooled up/down |",
            "| --- | ---: | ---: | ---: | ---: | --- |"]
    for k,v in result["horizons"].items():
        cells=[str(v["monthly"][m]["narrow_retained"]) for m in structure.MONTHS]
        states=v["pooled"]["states"]
        lines.append("| "+" | ".join([k,*cells,f"{states['TIGHT_UP']['retained']}/{states['TIGHT_DOWN']['retained']}"])+" |")
    return lines+["","Original 120-minute report reproduced exactly. Counts across horizons are not independent."]
